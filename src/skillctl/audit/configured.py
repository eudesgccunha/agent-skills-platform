"""Find the configured MCP servers of this machine. Reads files only.

These files are the user's own and hold secrets: only the MCP keys are looked
at, and nothing here starts a process or opens a connection (ADR 0001).
"""

import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from skillctl.audit.mcp_config import reference_finding, split_declared, unparseable
from skillctl.audit.models import AuditFinding

MAX_CONFIG_BYTES = 20 * 1_048_576


@dataclass(frozen=True)
class ConfiguredServer:
    id: str
    name: str
    entry: object
    state: str  # "enabled", "disabled" or "disabled in N projects"


@dataclass(frozen=True)
class SourceStatus:
    label: str
    status: str  # "read", "not found", "unreadable" or "invalid"


@dataclass(frozen=True)
class Discovery:
    servers: tuple[ConfiguredServer, ...]
    sources: tuple[SourceStatus, ...]
    findings: tuple[AuditFinding, ...]  # problems with a source itself


def desktop_config_path(home: Path) -> Path:
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    else:
        base = home / ".config"
    return base / "Claude" / "claude_desktop_config.json"


def _read(path: Path) -> bytes:
    """Read a regular file of bounded size. Links are the user's: follow them."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_CONFIG_BYTES:
        raise OSError("file too large")
    return data


def _mapping(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _names(value: object) -> frozenset[str]:
    if not isinstance(value, list):
        return frozenset()
    return frozenset(item for item in value if isinstance(item, str))


def _disabled_in(name: str, projects: dict[str, object]) -> str:
    count = sum(
        name in _names(_mapping(entry).get("disabledMcpServers"))
        for entry in projects.values()
    )
    return f"disabled in {count} projects" if count else "enabled"


class _Scan:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.servers: dict[str, ConfiguredServer] = {}
        self.sources: list[SourceStatus] = []
        self.findings: list[AuditFinding] = []

    def label(self, path: Path) -> str:
        if path.is_relative_to(self.home):
            return f"~/{path.relative_to(self.home).as_posix()}"
        return str(path)

    def load(self, path: Path, *, listed: bool = True) -> dict[str, object] | None:
        """The JSON object in `path`. `listed` reports an absent file too."""
        label = self.label(path)
        try:
            raw = _read(path)
        except (FileNotFoundError, NotADirectoryError):
            if listed:
                self.sources.append(SourceStatus(label, "not found"))
            return None
        except (OSError, ValueError):
            self.sources.append(SourceStatus(label, "unreadable"))
            self.findings.append(
                AuditFinding("AU008", "medium", label, 0, "", "config not read")
            )
            return None
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            self.sources.append(SourceStatus(label, "invalid"))
            self.findings.append(unparseable(label, 0))
            return None
        self.sources.append(SourceStatus(label, "read"))
        return data

    def settings(self, path: Path) -> dict[str, object]:
        """Settings only change the state shown, so problems are not findings."""
        try:
            return _mapping(json.loads(_read(path).decode("utf-8-sig")))
        except (OSError, ValueError, RecursionError):
            return {}

    def add(self, server_id: str, name: str, entry: object, state: str) -> None:
        """Keep ids unique, so that one `--allow` covers one declaration."""
        unique, number = server_id, 1
        while unique in self.servers:
            if self.servers[unique].entry == entry:
                return
            number += 1
            unique = f"{server_id}#{number}"
        self.servers[unique] = ConfiguredServer(unique, name, entry, state)

    def server_map(self, label: str, declared: object) -> dict[str, object]:
        if declared is None or isinstance(declared, dict):
            return _mapping(declared)
        self.findings.append(unparseable(label, 0))
        return {}


def _claude_code(scan: _Scan) -> dict[str, object]:
    """User, local and project scope. Returns the project entries."""
    path = scan.home / ".claude.json"
    data = scan.load(path) or {}
    label = scan.label(path)
    projects = _mapping(data.get("projects"))
    for name, entry in scan.server_map(label, data.get("mcpServers")).items():
        scan.add(f"{label}#{name}", name, entry, _disabled_in(name, projects))
    user = scan.settings(scan.home / ".claude" / "settings.json")
    for directory, raw in projects.items():
        project = _mapping(raw)
        folder = Path(directory)
        if not folder.is_absolute():
            continue
        scope = f"{label}[{scan.label(folder)}]"
        off = _names(project.get("disabledMcpServers"))
        for name, entry in scan.server_map(scope, project.get("mcpServers")).items():
            state = "disabled" if name in off else "enabled"
            scan.add(f"{scope}#{name}", name, entry, state)
        _project_file(scan, folder, project, user)
    return projects


def _project_file(
    scan: _Scan,
    folder: Path,
    project: dict[str, object],
    user: dict[str, object],
) -> None:
    path = folder / ".mcp.json"
    # Most projects have none: an absent file is not worth a line each.
    data = scan.load(path, listed=False)
    if data is None:
        return
    label = scan.label(path)
    local = scan.settings(folder / ".claude" / "settings.local.json")
    rejected = frozenset[str]().union(
        *(_names(s.get("disabledMcpjsonServers")) for s in (project, user, local))
    )
    declared = data.get("mcpServers", False)
    for name, entry in scan.server_map(label, declared).items():
        state = "disabled" if name in rejected else "enabled"
        scan.add(f"{label}#{name}", name, entry, state)


def _desktop(scan: _Scan, path: Path) -> None:
    data = scan.load(path) or {}
    label = scan.label(path)
    for name, entry in scan.server_map(label, data.get("mcpServers")).items():
        scan.add(f"{label}#{name}", name, entry, "enabled")


def _installs(registry: dict[str, object]) -> tuple[dict[str, list[str]], bool]:
    """Install paths per plugin, and whether any part had an unknown shape."""
    plugins = registry.get("plugins")
    if registry.get("version") != 2 or not isinstance(plugins, dict):
        return {}, True
    found: dict[str, list[str]] = {}
    odd = False
    for key, installs in plugins.items():
        if not isinstance(installs, list):
            odd = True
            continue
        for install in installs:
            root = _mapping(install).get("installPath")
            if not isinstance(root, str) or not Path(root).is_absolute():
                odd = True
            elif root not in found.setdefault(key, []):
                found[key].append(root)
    return found, odd


def _plugins(scan: _Scan, projects: dict[str, object]) -> None:
    path = scan.home / ".claude" / "plugins" / "installed_plugins.json"
    registry = scan.load(path)
    if registry is None:
        return
    found, odd = _installs(registry)
    # A server we cannot locate must not read as a clean machine.
    if odd:
        scan.findings.append(unparseable(scan.label(path), 0))
    enabled = _mapping(
        scan.settings(scan.home / ".claude" / "settings.json").get("enabledPlugins")
    )
    for key, roots in found.items():
        for root in roots:
            owner = f"plugin:{key}"
            if len(roots) > 1:
                owner += f"[{scan.label(Path(root))}]"
            off = enabled.get(key) is False
            _plugin(scan, key, owner, Path(root), off, projects)


def _plugin(
    scan: _Scan,
    key: str,
    owner: str,
    root: Path,
    off: bool,
    projects: dict[str, object],
) -> None:
    for path, required in (
        (root / ".mcp.json", True),
        (root / ".claude-plugin" / "plugin.json", False),
    ):
        data = scan.load(path, listed=False)
        if data is None or ("mcpServers" not in data and not required):
            continue
        try:
            servers, references = split_declared(data.get("mcpServers"))
        except ValueError:
            scan.findings.append(unparseable(owner, 0))
            continue
        scan.findings.extend(reference_finding(owner, r) for r in references)
        for name, entry in servers:
            full = f"plugin:{key.partition('@')[0]}:{name}"
            state = "disabled" if off else _disabled_in(full, projects)
            scan.add(f"{owner}#{name}", name, entry, state)


def discover(home: Path, desktop_config: Path) -> Discovery:
    scan = _Scan(home)
    projects = _claude_code(scan)
    _desktop(scan, desktop_config)
    _plugins(scan, projects)
    return Discovery(
        tuple(scan.servers.values()), tuple(scan.sources), tuple(scan.findings)
    )
