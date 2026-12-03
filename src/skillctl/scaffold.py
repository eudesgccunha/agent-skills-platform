"""``skillctl new``: create a skill that passes lint out of the box."""

from pathlib import Path

from skillctl.layout import LayoutError, check_name, find_plugin, find_skills_dir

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


def create_skill(root: Path, plugin: str, skill: str) -> list[Path]:
    """Create ``plugins/<plugin>/skills/<skill>`` and return the new files."""
    try:
        check_name("plugin", plugin)
        check_name("skill", skill)
        if not (root / "plugins").is_dir():
            raise ScaffoldError(f"'{root}' has no 'plugins' folder")
        skills_dir = find_skills_dir(find_plugin(root, plugin))
    except LayoutError as exc:
        raise ScaffoldError(str(exc)) from exc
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
