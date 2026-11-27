"""``skillctl new``: create a skill that passes lint out of the box."""

import re
from pathlib import Path

NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_NAME = 64

SKILL_TEMPLATE = """\
---
name: {name}
description: TODO describe what {name} does. Use when TODO describe the trigger.
---

## Steps

### 1. TODO first objective

TODO concrete command or action.

Verify: TODO observable check before the next step.

## Error recovery

| Failure | Fix |
|---|---|
| TODO common failure | TODO what to change to fix it |
"""

SPEC_TEMPLATE = """\
---
name: {name}
tier: domain
owner: your-github-handle
goal: TODO one sentence describing the outcome.
outputs:
  - TODO path/of/output
required_actions:
  - TODO action the skill must take
forbidden_actions:
  - TODO action the skill must never take
agents: [claude-code]
models: [claude-sonnet-5-5]
---

## Acceptance criteria

- TODO
"""


class ScaffoldError(Exception):
    """Raised for invalid input; the message is safe to show to the user."""


def _check_name(kind: str, value: str) -> None:
    if len(value) > MAX_NAME or not NAME_PATTERN.match(value):
        raise ScaffoldError(
            f"invalid {kind} name '{value}': use 1-{MAX_NAME} lowercase letters, "
            "digits and single hyphens"
        )


def create_skill(root: Path, plugin: str, skill: str) -> list[Path]:
    """Create ``plugins/<plugin>/skills/<skill>`` and return the new files."""
    _check_name("plugin", plugin)
    _check_name("skill", skill)
    plugins_dir = (root / "plugins").resolve()
    if not plugins_dir.is_dir():
        raise ScaffoldError(f"'{root}' has no 'plugins' folder")
    plugin_dir = (plugins_dir / plugin).resolve()
    if not plugin_dir.is_relative_to(plugins_dir):
        raise ScaffoldError(f"plugin '{plugin}' resolves outside the repository")
    if not (plugin_dir / ".claude-plugin" / "plugin.json").is_file():
        raise ScaffoldError(f"plugin '{plugin}' not found under {plugins_dir}")
    skills_dir = (plugin_dir / "skills").resolve()
    if not skills_dir.is_relative_to(plugin_dir):
        raise ScaffoldError("'skills' folder resolves outside the plugin")
    target = skills_dir / skill
    if target.exists():
        raise ScaffoldError(f"skill '{skill}' already exists in plugin '{plugin}'")
    target.mkdir(parents=True)
    files = {
        target / "SKILL.md": SKILL_TEMPLATE.format(name=skill),
        target / "spec.md": SPEC_TEMPLATE.format(name=skill),
    }
    for path, content in files.items():
        with path.open("x", encoding="utf-8") as handle:
            handle.write(content)
    return list(files)
