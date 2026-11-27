from pathlib import Path

import pytest
import support

from skillctl.linter import lint_path
from skillctl.models import Finding


def run(root: Path, rule: str) -> list[Finding]:
    return [f for f in lint_path(root) if f.rule == rule]


def spec_with_tier(tier: str) -> str:
    return support.VALID_SPEC_MD.replace("tier: domain", f"tier: {tier}")


def long_description_skill(length: int) -> str:
    return support.VALID_SKILL_MD.replace(
        "Generates demo output. Use when the user asks for a demo.", "a" * length
    )


def test_sk011_fails_on_unknown_tier(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier("platform"))
    [finding] = run(tmp_path, "SK011")
    assert "platform" in finding.message
    assert finding.path.name == "spec.md"


@pytest.mark.parametrize("tier", ["domain", "core", "always-on"])
def test_sk011_passes_for_each_valid_tier(tmp_path: Path, tier: str) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier(tier))
    assert run(tmp_path, "SK011") == []


def test_sk011_fails_when_always_on_description_exceeds_limit(tmp_path: Path) -> None:
    support.write_skill(
        tmp_path,
        skill_md=long_description_skill(301),
        spec_md=spec_with_tier("always-on"),
    )
    [finding] = run(tmp_path, "SK011")
    assert finding.path.name == "SKILL.md"
    assert "301" in finding.message


def test_sk011_accepts_always_on_description_at_limit(tmp_path: Path) -> None:
    support.write_skill(
        tmp_path,
        skill_md=long_description_skill(300),
        spec_md=spec_with_tier("always-on"),
    )
    assert run(tmp_path, "SK011") == []


def test_sk011_allows_long_description_in_other_tiers(tmp_path: Path) -> None:
    support.write_skill(tmp_path, skill_md=long_description_skill(900))
    assert run(tmp_path, "SK011") == []


def test_sk011_stays_quiet_when_spec_is_invalid(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md="no frontmatter\n")
    assert run(tmp_path, "SK011") == []
    support.write_skill(tmp_path, skill="other", spec_md=None)
    assert run(tmp_path, "SK011") == []


def test_sk011_stays_quiet_when_tier_is_not_a_string(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=support.VALID_SPEC_MD.replace("domain", "3"))
    assert run(tmp_path, "SK011") == []


def test_sk012_fails_when_core_skill_has_no_eval_record(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier("core"))
    support.write_marketplace(tmp_path, [])
    [finding] = run(tmp_path, "SK012")
    assert "docs/evals/demo.md" in finding.message


def test_sk012_fails_for_always_on_without_record(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier("always-on"))
    support.write_marketplace(tmp_path, [])
    assert run(tmp_path, "SK012")


def test_sk012_passes_with_eval_record(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier("core"))
    support.write_marketplace(tmp_path, [])
    record = tmp_path / "docs" / "evals" / "demo.md"
    record.parent.mkdir(parents=True)
    record.write_text("# Evals\n", encoding="utf-8")
    assert run(tmp_path, "SK012") == []


def test_sk012_skips_domain_tier(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    support.write_marketplace(tmp_path, [])
    assert run(tmp_path, "SK012") == []


def test_sk012_skips_without_marketplace(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier("core"))
    assert run(tmp_path, "SK012") == []


def test_sk012_finds_marketplace_above_lint_path(tmp_path: Path) -> None:
    support.write_skill(tmp_path, spec_md=spec_with_tier("core"))
    support.write_marketplace(tmp_path, [])
    assert run(tmp_path / "plugins", "SK012")
