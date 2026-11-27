"""SK007: an ``Error recovery`` table whose fixes are not just "try again"."""

import re
from collections.abc import Iterable

from skillctl.markdown import body_lines, heading_line, section
from skillctl.models import Finding, Workspace

LAZY_FIXES = frozenset({"try again", "retry", "try it again", "run again"})
SEPARATOR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$")


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


class RecoveryRule:
    rule_id = "SK007"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            path = skill.skill_md.path
            lines = body_lines(skill.skill_md)
            region = section(lines, "Error recovery")
            if region is None:
                yield Finding(path, 1, self.rule_id, "missing '## Error recovery'")
                continue
            rows = [ln for ln in region if ln.text.strip().startswith("|")]
            data = [r for r in rows[1:] if not SEPARATOR.match(r.text.strip())]
            if not data:
                yield Finding(
                    path,
                    heading_line(lines, "Error recovery"),
                    self.rule_id,
                    "'Error recovery' needs a '| Failure | Fix |' table with rows",
                )
                continue
            for row in data:
                cells = _cells(row.text)
                fix = cells[-1].lower().strip(" .!") if len(cells) > 1 else ""
                if not fix or fix in LAZY_FIXES:
                    yield Finding(
                        path,
                        row.number,
                        self.rule_id,
                        "fix must say what to change, not 'try again'",
                    )
