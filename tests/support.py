"""Helpers to build throwaway skill repositories in tests."""

import json
from pathlib import Path

VALID_SKILL_MD = """\
---
name: demo
description: Generates demo output. Use when the user asks for a demo.
---

## Steps

### 1. Create the file

Run `touch out.txt`.

Verify: `out.txt` exists.

### 2. Check the file

Run `cat out.txt`.

Verify: the command exits with code 0.

## Error recovery

| Failure | Fix |
|---|---|
| File missing | Run step 1 again with a writable path |
"""

VALID_SPEC_MD = """\
---
name: demo
tier: domain
owner: someone
goal: Generate demo output.
outputs:
  - out.txt
required_actions:
  - Check the file exists
forbidden_actions:
  - Delete user files
agents: [claude-code]
models: [claude-sonnet-5-5]
---

## Acceptance criteria

- The file exists.
"""


def write_skill(
    root: Path,
    plugin: str = "demo-plugin",
    skill: str = "demo",
    *,
    skill_md: str = VALID_SKILL_MD,
    spec_md: str | None = VALID_SPEC_MD,
    manifest: bool = True,
) -> Path:
    """Create ``plugins/<plugin>/skills/<skill>`` and return the skill folder."""
    plugin_dir = root / "plugins" / plugin
    skill_dir = plugin_dir / "skills" / skill
    skill_dir.mkdir(parents=True)
    if manifest:
        write_plugin_manifest(plugin_dir, plugin)
    (skill_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")
    if spec_md is not None:
        (skill_dir / "spec.md").write_text(spec_md, encoding="utf-8")
    return skill_dir


def write_plugin_manifest(plugin_dir: Path, name: str) -> None:
    manifest_dir = plugin_dir / ".claude-plugin"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    (manifest_dir / "plugin.json").write_text(
        json.dumps({"name": name, "version": "0.1.0"}), encoding="utf-8"
    )


def write_marketplace(root: Path, entries: list[dict[str, str]]) -> None:
    manifest_dir = root / ".claude-plugin"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    (manifest_dir / "marketplace.json").write_text(
        json.dumps({"name": "market", "plugins": entries}), encoding="utf-8"
    )
