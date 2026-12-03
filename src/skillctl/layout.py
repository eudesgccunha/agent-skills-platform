"""Find plugins and skills by name, and never leave their folders."""

import re
from pathlib import Path

NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_NAME = 64


class LayoutError(Exception):
    """Raised for invalid input; the message is safe to show to the user."""


def is_name(value: str) -> bool:
    return len(value) <= MAX_NAME and NAME_PATTERN.match(value) is not None


def check_name(kind: str, value: str) -> None:
    if not is_name(value):
        raise LayoutError(
            f"invalid {kind} name '{value}': use 1-{MAX_NAME} lowercase letters, "
            "digits and single hyphens"
        )


def inside(parent: Path, child: str, what: str, of: str) -> Path:
    """Resolve ``parent/child`` and refuse a result outside ``parent``."""
    path = (parent / child).resolve()
    if not path.is_relative_to(parent):
        raise LayoutError(f"{what} resolves outside the {of}")
    return path


def find_plugin(root: Path, plugin: str) -> Path:
    """Return ``plugins/<plugin>``, which must hold a plugin manifest."""
    check_name("plugin", plugin)
    plugins_dir = (root / "plugins").resolve()
    plugin_dir = inside(plugins_dir, plugin, f"plugin '{plugin}'", "repository")
    if not (plugin_dir / ".claude-plugin" / "plugin.json").is_file():
        raise LayoutError(f"plugin '{plugin}' not found under {plugins_dir}")
    return plugin_dir


def find_skills_dir(plugin_dir: Path) -> Path:
    return inside(plugin_dir, "skills", "'skills' folder", "plugin")


def find_skill(root: Path, plugin: str, skill: str) -> Path:
    """Return the plugin directory that holds ``skill``."""
    check_name("skill", skill)
    plugin_dir = find_plugin(root, plugin)
    skill_dir = inside(find_skills_dir(plugin_dir), skill, f"skill '{skill}'", "plugin")
    if not (skill_dir / "SKILL.md").is_file():
        raise LayoutError(f"skill '{skill}' not found in {plugin_dir}")
    return plugin_dir
