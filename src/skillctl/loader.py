"""Reads skills, plugins and the marketplace from disk."""

import json
import os
from pathlib import Path

import yaml

from skillctl.models import (
    Document,
    Frontmatter,
    Marketplace,
    Plugin,
    Skill,
    Workspace,
)

# `evals` holds sample inputs for eval cases (some are deliberately broken or
# malicious skills); they are fixtures, not skills of this repository.
IGNORED_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__", "evals"})


def parse_frontmatter(text: str) -> Frontmatter:
    """Parse the leading ``---`` delimited YAML block of ``text``."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return Frontmatter(None, "frontmatter must start on line 1 with '---'", 0)
    for index in range(1, len(lines)):
        if lines[index].strip() != "---":
            continue
        end_line = index + 1
        try:
            data = yaml.safe_load("\n".join(lines[1:index]))
        except yaml.YAMLError as exc:
            reason = str(exc).splitlines()[0] if str(exc) else "unknown error"
            return Frontmatter(None, f"invalid YAML: {reason}", end_line)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            return Frontmatter(None, "frontmatter must be a YAML mapping", end_line)
        return Frontmatter({str(k): v for k, v in data.items()}, None, end_line)
    return Frontmatter(None, "frontmatter is not closed with '---'", 0)


def load_document(path: Path) -> Document:
    text = path.read_text(encoding="utf-8")
    return Document(path, text, parse_frontmatter(text))


def load_skill(directory: Path) -> Skill:
    spec_path = directory / "spec.md"
    spec = load_document(spec_path) if spec_path.is_file() else None
    return Skill(directory, load_document(directory / "SKILL.md"), spec)


def load_plugin(directory: Path) -> Plugin:
    manifest_path = directory / ".claude-plugin" / "plugin.json"
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return Plugin(directory, manifest_path, None, f"cannot read plugin.json: {exc}")
    if not isinstance(data, dict):
        return Plugin(directory, manifest_path, None, "plugin.json must be an object")
    return Plugin(directory, manifest_path, data, None)


def find_marketplace(start: Path) -> Marketplace | None:
    """Return the nearest marketplace at or above ``start``, if any."""
    base = start if start.is_dir() else start.parent
    for candidate in (base, *base.parents):
        path = candidate / ".claude-plugin" / "marketplace.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if isinstance(data, dict):
            return Marketplace(candidate, path, data)
        return None
    return None


def _walk(root: Path) -> tuple[list[Path], list[Path]]:
    """Return (skill folders, plugin folders) found under ``root``."""
    skills: list[Path] = []
    plugins: list[Path] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        here = Path(current)
        if "SKILL.md" in files:
            skills.append(here)
        if (here / ".claude-plugin" / "plugin.json").is_file():
            plugins.append(here)
    return skills, plugins


def load_workspace(target: Path) -> Workspace:
    """Load every skill and plugin under ``target`` (a folder)."""
    root = target.resolve()
    skill_dirs, plugin_dirs = _walk(root)
    return Workspace(
        root=root,
        skills=tuple(load_skill(d) for d in skill_dirs),
        plugins=tuple(load_plugin(d) for d in plugin_dirs),
        marketplace=find_marketplace(root),
    )
