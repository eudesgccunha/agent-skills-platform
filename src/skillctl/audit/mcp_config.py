"""AU009: judge how an MCP config starts or reaches a server. Reads text only."""

import ipaddress
import json
import re
from collections.abc import Iterator
from urllib.parse import urlsplit

from skillctl.audit.models import AuditFinding, Severity
from skillctl.audit.walk import SourceFile

_Judgement = tuple[Severity, str, str]  # severity, message, detail

_SHELLS = frozenset(
    {"sh", "bash", "zsh", "dash", "fish", "ksh", "csh", "cmd", "powershell", "pwsh"}
)
_INLINE_FLAGS = {
    "python": ("-c",),
    "python3": ("-c",),
    "py": ("-c",),
    "node": ("-e", "--eval", "-p", "--print"),
    "bun": ("-e", "--eval"),
    "deno": ("eval",),
    "ruby": ("-e",),
    "perl": ("-e", "-E"),
    "npx": ("-c", "--call"),
}
_RUNNERS = frozenset({"npx", "uvx", "bunx", "pipx"})
_PACKAGE_OPTIONS = frozenset({"-p", "--package", "--from", "--spec"})
_EXTRA_OPTIONS = frozenset({"--with"})
_VALUE_OPTIONS = frozenset({"--python", "--index-url", "--registry"})
_EXACT = re.compile(
    r"(?:@[\w.-]+/)?[\w.-]+(?:\[[\w,.-]*\])?"
    r"(?:@v?\d+\.\d+\.\d+(?:[-+][\w.+-]*)?|==\d[\w.+!-]*)"
)
_DIGEST = re.compile(r"[^=]+@sha256:[0-9a-f]{64}")
_GIT_PATH = re.compile(r"(?:^|[/\\=\s])\.git[/\\]")
_DEFAULT = re.compile(r"\$\{\w+:-([^{}]*)\}")
_CREDENTIAL_KEY = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|AUTHORIZATION", re.IGNORECASE)
_PAIR = re.compile(r'"([^"\\]*)"\s*:\s*"((?:[^"\\\n]|\\.)*)"')
_MIN_SECRET = 4


def _is_vscode(path: str) -> bool:
    return f"/{path}".endswith("/.vscode/mcp.json")


def is_mcp_config(source: SourceFile) -> bool:
    if not source.path.endswith(".json"):
        return False
    name = source.path.rsplit("/", 1)[-1]
    return (
        name == ".mcp.json" or _is_vscode(source.path) or '"mcpServers"' in source.text
    )


def credential_literals(source: SourceFile) -> tuple[str, ...]:
    """Literal credential values of an MCP config, as written in the file."""
    if not is_mcp_config(source):
        return ()
    return tuple(
        value
        for key, value in _PAIR.findall(source.text)
        if _CREDENTIAL_KEY.search(key) and "${" not in value
        if len(value) >= _MIN_SECRET
    )


def _expand(text: str) -> str:
    """Judge `${VAR:-default}` by its default: that is what runs when unset."""
    return _DEFAULT.sub(r"\1", text)


def _program(command: str) -> str:
    name = re.split(r"[/\\]", command)[-1].lower()
    return re.sub(r"\.(?:exe|cmd|bat)$", "", name)


def _unwrap_env(command: str, args: list[str]) -> tuple[str, list[str]]:
    if _program(command) != "env":
        return command, args
    for index, arg in enumerate(args):
        if not arg.startswith("-") and "=" not in arg:
            return arg, args[index + 1 :]
    return command, args


def _packages(runner: str, args: list[str]) -> list[str]:
    """The package specs a runner would fetch."""
    named: list[str] = []
    extras: list[str] = []
    positional = ""
    rest = iter(args[1:] if runner == "pipx" and args[:1] == ["run"] else args)
    for arg in rest:
        option, has_value, value = arg.partition("=")
        if option in _PACKAGE_OPTIONS | _EXTRA_OPTIONS:
            target = named if option in _PACKAGE_OPTIONS else extras
            target.append(value if has_value else next(rest, ""))
        elif arg in _VALUE_OPTIONS:
            next(rest, "")
        elif not arg.startswith("-"):
            positional = arg
            break
    return (named or [positional]) + extras


def _is_unpinned_container(program: str, args: list[str]) -> bool:
    if program not in ("docker", "podman") or "run" not in args:
        return False
    return not any(_DIGEST.fullmatch(a) for a in args)


def _judge_command(command: str, args: list[str]) -> _Judgement:
    command, args = _unwrap_env(_expand(command), [_expand(a) for a in args])
    program = _program(command)
    if any(_GIT_PATH.search(part) for part in (command, *args)):
        return "high", "launch command points into .git", command
    if program in _SHELLS:
        return "high", "launches a shell", command
    if any(a in _INLINE_FLAGS.get(program, ()) for a in args):
        return "high", "launches inline code", command
    if program in _RUNNERS:
        packages = _packages(program, args)
        detail = " ".join([command, *packages])
        if all(_EXACT.fullmatch(p) for p in packages):
            return "low", "runs a pinned package on connect", detail
        return "medium", "runs a package with no exact version", detail
    if _is_unpinned_container(program, args):
        return "medium", "runs a container image with no digest", command
    return "low", "runs local code on connect", command


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


def _judge_url(url: str) -> Iterator[_Judgement]:
    try:
        parts = urlsplit(_expand(url))
        host = parts.hostname or ""
    except ValueError:
        yield "medium", "connects to a url that cannot be parsed", ""
        return
    if _is_local(host):
        return
    detail = f"{parts.scheme}://{host}"
    if parts.scheme in ("http", "ws"):
        yield "high", "connects to a remote server without encryption", detail
    else:
        yield "medium", "connects to a remote server", detail


class _BadConfigError(Exception):
    """The config does not have the documented shape."""


def _judge_server(entry: object) -> list[_Judgement]:
    if not isinstance(entry, dict):
        raise _BadConfigError
    found: list[_Judgement] = []
    command, url = entry.get("command"), entry.get("url")
    if command is not None:
        args = entry.get("args", [])
        if not isinstance(command, str) or not isinstance(args, list):
            raise _BadConfigError
        found.append(_judge_command(command, [str(a) for a in args]))
    if url is not None:
        if not isinstance(url, str):
            raise _BadConfigError
        found.extend(_judge_url(url))
    if command is None and url is None:
        raise _BadConfigError
    if "headersHelper" in entry:
        found.append(("medium", "runs a helper command to build headers", ""))
    for field in ("env", "headers"):
        values = entry.get(field, {})
        if not isinstance(values, dict):
            raise _BadConfigError
        for key, value in values.items():
            literal = isinstance(value, str) and value and "${" not in value
            if literal and _CREDENTIAL_KEY.search(str(key)):
                found.append(("medium", "holds a literal credential", f"{field}.{key}"))
    return found


def _servers(source: SourceFile) -> dict[str, object]:
    try:
        data = json.loads(source.text.removeprefix("\ufeff"))
    except (ValueError, RecursionError) as exc:
        raise _BadConfigError from exc
    key = "servers" if _is_vscode(source.path) else "mcpServers"
    servers = data.get(key) if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        raise _BadConfigError
    return servers


def _line_of(source: SourceFile, name: str) -> int:
    quoted = json.dumps(name)
    lines = source.text.splitlines()
    return next((n for n, line in enumerate(lines, start=1) if quoted in line), 1)


def _unparseable(source: SourceFile, line: int) -> AuditFinding:
    return AuditFinding(
        "AU009", "medium", source.path, line, "", "unparseable MCP config"
    )


def detect_mcp_config(source: SourceFile) -> Iterator[AuditFinding]:
    if not is_mcp_config(source):
        return
    try:
        servers = _servers(source)
    except _BadConfigError:
        yield _unparseable(source, 1)
        return
    for name, entry in servers.items():
        line = _line_of(source, name)
        try:
            judgements = _judge_server(entry)
        except _BadConfigError:
            yield _unparseable(source, line)
            continue
        for severity, message, detail in judgements:
            snippet = f"{name}: {detail}" if detail else name
            yield AuditFinding("AU009", severity, source.path, line, snippet, message)
