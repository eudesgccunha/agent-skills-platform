"""SK003: ``SKILL.md`` has fewer than 500 lines."""

from collections.abc import Iterable

from skillctl.models import Finding, Workspace

MAX_LINES = 500


class LengthRule:
    rule_id = "SK003"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            count = len(skill.skill_md.text.splitlines())
            if count >= MAX_LINES:
                yield Finding(
                    skill.skill_md.path,
                    MAX_LINES,
                    self.rule_id,
                    f"SKILL.md has {count} lines (limit is {MAX_LINES - 1}); "
                    "move detail to references/",
                )
