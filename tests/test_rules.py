import json
from pathlib import Path

import pytest
import support

from skillctl.linter import lint_path
from skillctl.models import Finding


def run(root: Path, rule: str) -> list[Finding]:
    return [f for f in lint_path(root) if f.rule == rule]


def skill_with(tmp_path: Path, skill_md: str, **kwargs: object) -> Path:
    support.write_skill(tmp_path, skill_md=skill_md, **kwargs)  # type: ignore[arg-type]
    return tmp_path


def test_valid_skill_has_no_findings(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    assert lint_path(tmp_path) == []


# SK001
@pytest.mark.parametrize(
    "skill_md",
    [
        "no frontmatter\n",
        "---\nname: demo\ndescription: x\n",
        "---\nname: [unclosed\n---\n",
        "---\n- a\n- b\n---\n",
        "---\ndescription: x\n---\n",
        "---\nname: other\ndescription: x\n---\n",
        "---\nname: Demo\ndescription: x\n---\n",
        "---\nname: demo\ndescription: x\nowner: me\n---\n",
        "---\nname: 3\ndescription: x\n---\n",
    ],
)
def test_sk001_fails_on_bad_frontmatter(tmp_path: Path, skill_md: str) -> None:
    root = skill_with(tmp_path, skill_md)
    assert run(root, "SK001")


def test_sk001_passes_on_valid_frontmatter(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    assert run(tmp_path, "SK001") == []


def test_sk001_accepts_spec_optional_fields(tmp_path: Path) -> None:
    md = (
        "---\nname: demo\ndescription: x\nlicense: MIT\ncompatibility: any\n"
        "metadata:\n  a: b\nallowed-tools: Read\n---\n"
    )
    assert run(skill_with(tmp_path, md), "SK001") == []


# SK002
@pytest.mark.parametrize(
    "front",
    [
        "name: demo\n",
        "name: demo\ndescription: ''\n",
        "name: demo\ndescription: 5\n",
        "name: demo\ndescription: " + "a" * 1025 + "\n",
    ],
)
def test_sk002_fails_on_bad_description(tmp_path: Path, front: str) -> None:
    root = skill_with(tmp_path, f"---\n{front}---\n")
    assert run(root, "SK002")


def test_sk002_passes_at_limit(tmp_path: Path) -> None:
    md = "---\nname: demo\ndescription: " + "a" * 1024 + "\n---\n"
    assert run(skill_with(tmp_path, md), "SK002") == []


# SK003
def test_sk003_fails_at_500_lines(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "filler\n" * 500
    assert run(skill_with(tmp_path, md), "SK003")


def test_sk003_passes_below_500_lines(tmp_path: Path) -> None:
    lines = support.VALID_SKILL_MD.count("\n")
    md = support.VALID_SKILL_MD + "filler\n" * (499 - lines)
    assert md.count("\n") == 499
    assert run(skill_with(tmp_path, md), "SK003") == []


# SK004
def test_sk004_fails_when_spec_missing(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=None)
    assert run(tmp_path, "SK004")


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "tier",
        "owner",
        "goal",
        "outputs",
        "required_actions",
        "forbidden_actions",
        "agents",
        "models",
    ],
)
def test_sk004_fails_when_field_missing(tmp_path: Path, field: str) -> None:
    lines = support.VALID_SPEC_MD.splitlines(keepends=True)
    kept: list[str] = []
    skipping = False
    for line in lines:
        if line.startswith(f"{field}:"):
            skipping = True
            continue
        if skipping and line.startswith(("  ", "\t")):
            continue
        skipping = False
        kept.append(line)
    support.write_skill(tmp_path, spec_md="".join(kept))
    assert any(field in f.message for f in run(tmp_path, "SK004"))


def test_sk004_fails_when_spec_name_differs(tmp_path: Path) -> None:
    spec = support.VALID_SPEC_MD.replace("name: demo", "name: other", 1)
    support.write_skill(tmp_path, spec_md=spec)
    assert run(tmp_path, "SK004")


def test_sk004_fails_on_bad_spec_frontmatter(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md="no frontmatter\n")
    assert run(tmp_path, "SK004")


def test_sk004_fails_on_wrong_types(tmp_path: Path) -> None:
    spec = support.VALID_SPEC_MD.replace("agents: [claude-code]", "agents: claude")
    support.write_skill(tmp_path, spec_md=spec)
    assert run(tmp_path, "SK004")


# SK005
def test_sk005_fails_without_steps_section(tmp_path: Path) -> None:
    md = "---\nname: demo\ndescription: x\n---\n\n## Other\n"
    assert run(skill_with(tmp_path, md), "SK005")


def test_sk005_fails_on_gap(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace("### 2.", "### 3.")
    assert run(skill_with(tmp_path, md), "SK005")


def test_sk005_fails_on_unnumbered_step(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace("### 2. Check", "### Check")
    assert run(skill_with(tmp_path, md), "SK005")


def test_sk005_fails_when_steps_have_no_headings(tmp_path: Path) -> None:
    md = "---\nname: demo\ndescription: x\n---\n\n## Steps\n\nDo things.\n"
    assert run(skill_with(tmp_path, md), "SK005")


def test_sk005_ignores_headings_in_code_fences(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace(
        "Run `cat out.txt`.", "```\n### not a step\n```"
    )
    assert run(skill_with(tmp_path, md), "SK005") == []


# SK006
def test_sk006_fails_on_step_without_verify(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace("Verify: the command exits with code 0.\n", "")
    assert run(skill_with(tmp_path, md), "SK006")


def test_sk006_fails_on_empty_verify(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace("Verify: `out.txt` exists.", "Verify:")
    assert run(skill_with(tmp_path, md), "SK006")


def test_sk006_ignores_verify_in_code_fence(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace(
        "Verify: the command exits with code 0.", "```\nVerify: fake\n```"
    )
    assert run(skill_with(tmp_path, md), "SK006")


def test_sk006_passes_when_all_steps_verify(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    assert run(tmp_path, "SK006") == []


# SK007
def test_sk007_fails_without_error_recovery(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.split("## Error recovery")[0]
    assert run(skill_with(tmp_path, md), "SK007")


def test_sk007_fails_without_table_rows(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.split("## Error recovery")[0]
    md += "## Error recovery\n\nNothing here.\n"
    assert run(skill_with(tmp_path, md), "SK007")


@pytest.mark.parametrize("fix", ["Try again", "try again.", "Retry"])
def test_sk007_fails_on_try_again(tmp_path: Path, fix: str) -> None:
    md = support.VALID_SKILL_MD.replace("Run step 1 again with a writable path", fix)
    assert run(skill_with(tmp_path, md), "SK007")


# SK008
def test_sk008_fails_on_missing_link_target(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\nSee [guide](references/guide.md).\n"
    assert run(skill_with(tmp_path, md), "SK008")


def test_sk008_passes_on_existing_link_target(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\nSee [guide](references/guide.md#top).\n"
    root = skill_with(tmp_path, md)
    ref = root / "plugins/demo-plugin/skills/demo/references"
    ref.mkdir()
    (ref / "guide.md").write_text("hi\n", encoding="utf-8")
    assert run(root, "SK008") == []


def test_sk008_fails_on_path_outside_skill(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\nSee [x](../../README.md).\n"
    root = skill_with(tmp_path, md)
    (root / "plugins/demo-plugin/README.md").write_text("x", encoding="utf-8")
    assert any("outside" in f.message for f in run(root, "SK008"))


def test_sk008_fails_on_absolute_path(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\nSee [x](/etc/passwd).\n"
    assert any("outside" in f.message for f in run(skill_with(tmp_path, md), "SK008"))


def test_sk008_checks_inline_code_paths(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\nRead `references/missing.md` first.\n"
    assert run(skill_with(tmp_path, md), "SK008")


def test_sk008_checks_skill_dir_variable_in_code(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD.replace(
        "Run `cat out.txt`.",
        "```bash\npython3 ${CLAUDE_SKILL_DIR}/scripts/run.py\n```",
    )
    assert run(skill_with(tmp_path, md), "SK008")


def test_sk008_ignores_urls_and_anchors(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\n[a](https://x.io) [b](#top) [c](mailto:a@b.c)\n"
    assert run(skill_with(tmp_path, md), "SK008") == []


def test_sk008_ignores_links_in_code_fences(tmp_path: Path) -> None:
    md = support.VALID_SKILL_MD + "\n```\n[x](missing.md)\n```\n"
    assert run(skill_with(tmp_path, md), "SK008") == []


# SK009
def test_sk009_fails_on_mcp_json_in_skill(tmp_path: Path) -> None:
    root = skill_with(tmp_path, support.VALID_SKILL_MD)
    (root / "plugins/demo-plugin/skills/demo/.mcp.json").write_text("{}")
    assert run(root, "SK009")


def test_sk009_fails_on_mcp_json_in_plugin(tmp_path: Path) -> None:
    root = skill_with(tmp_path, support.VALID_SKILL_MD)
    (root / "plugins/demo-plugin/.mcp.json").write_text("{}")
    assert run(root, "SK009")


def test_sk009_fails_on_mcp_json_in_skill_less_plugin(tmp_path: Path) -> None:
    support.write_plugin_manifest(tmp_path / "plugins" / "empty", "empty")
    (tmp_path / "plugins/empty/.mcp.json").write_text("{}")
    assert run(tmp_path, "SK009")


# SK010
def test_sk010_passes_when_names_match(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    support.write_marketplace(
        tmp_path, [{"name": "demo-plugin", "source": "./plugins/demo-plugin"}]
    )
    assert run(tmp_path, "SK010") == []


def test_sk010_fails_when_names_differ(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    support.write_marketplace(
        tmp_path, [{"name": "other", "source": "./plugins/demo-plugin"}]
    )
    assert run(tmp_path, "SK010")


def test_sk010_finds_marketplace_above_lint_path(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    support.write_marketplace(
        tmp_path, [{"name": "other", "source": "./plugins/demo-plugin"}]
    )
    assert run(tmp_path / "plugins", "SK010")


def test_sk010_fails_on_invalid_plugin_json(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    manifest = tmp_path / "plugins/demo-plugin/.claude-plugin/plugin.json"
    manifest.write_text("{nope", encoding="utf-8")
    assert run(tmp_path, "SK010")


def test_sk010_fails_when_plugin_json_has_no_name(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    manifest = tmp_path / "plugins/demo-plugin/.claude-plugin/plugin.json"
    manifest.write_text(json.dumps({"version": "1"}), encoding="utf-8")
    assert run(tmp_path, "SK010")


def test_sk010_ignores_plugin_without_marketplace_entry(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    support.write_marketplace(tmp_path, [])
    assert run(tmp_path, "SK010") == []
