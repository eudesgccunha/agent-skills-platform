"""SK011 and SK012: skill tiers and the evidence higher tiers need."""

from collections.abc import Iterable

from skillctl.models import Finding, Skill, Workspace
from skillctl.rules.sk001_frontmatter import key_line

TIERS = ("domain", "core", "always-on")
EVIDENCE_TIERS = frozenset({"core", "always-on"})
# Not from the Uber article, which only says name plus description is about
# 100 tokens when always loaded: roughly 300 characters keeps it near that.
ALWAYS_ON_MAX_DESCRIPTION = 300


def _tier(skill: Skill) -> str | None:
    """The declared tier, or None when the spec cannot be trusted (see SK004)."""
    if skill.spec_md is None or skill.spec_md.frontmatter.data is None:
        return None
    tier = skill.spec_md.frontmatter.data.get("tier")
    return tier if isinstance(tier, str) and tier else None


class TierRule:
    rule_id = "SK011"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            tier = _tier(skill)
            if tier is None or skill.spec_md is None:
                continue
            if tier not in TIERS:
                yield Finding(
                    skill.spec_md.path,
                    key_line(skill.spec_md.text, "tier"),
                    self.rule_id,
                    f"'tier' ({tier}) must be one of: {', '.join(TIERS)}",
                )
            elif tier == "always-on":
                yield from self._check_description(skill)

    def _check_description(self, skill: Skill) -> Iterable[Finding]:
        front = skill.skill_md.frontmatter.data
        description = front.get("description") if front else None
        if (
            isinstance(description, str)
            and len(description) > ALWAYS_ON_MAX_DESCRIPTION
        ):
            yield Finding(
                skill.skill_md.path,
                key_line(skill.skill_md.text, "description"),
                self.rule_id,
                f"always-on 'description' has {len(description)} characters "
                f"(maximum {ALWAYS_ON_MAX_DESCRIPTION}): it is loaded every session",
            )


class TierEvidenceRule:
    rule_id = "SK012"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        market = workspace.marketplace
        if market is None:
            return
        for skill in workspace.skills:
            tier = _tier(skill)
            if tier not in EVIDENCE_TIERS or skill.spec_md is None:
                continue
            name = skill.directory.name
            record = market.root / "docs" / "evals" / f"{name}.md"
            if not record.is_file():
                yield Finding(
                    skill.spec_md.path,
                    key_line(skill.spec_md.text, "tier"),
                    self.rule_id,
                    f"tier '{tier}' needs an eval record at docs/evals/{name}.md",
                )
