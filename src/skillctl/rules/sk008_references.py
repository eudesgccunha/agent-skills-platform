"""SK008: referenced files exist and stay inside the skill folder."""

import re
from collections.abc import Iterable
from pathlib import Path

from skillctl.markdown import body_lines
from skillctl.models import Finding, Workspace

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
CODE_PATH = re.compile(r"`((?:references|scripts|assets)/[^`\s]+)`")
SKILL_DIR_VAR = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/([^\s`)\"']+)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _clean(target: str) -> str | None:
    if target.startswith("#") or SCHEME.match(target):
        return None
    cleaned = re.split(r"[#?]", target, maxsplit=1)[0].rstrip(".,;:")
    return cleaned or None


class ReferencesRule:
    rule_id = "SK008"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            base = skill.directory.resolve()
            seen: set[tuple[int, str]] = set()
            for line in body_lines(skill.skill_md):
                targets = SKILL_DIR_VAR.findall(line.text)
                if not line.in_code:
                    targets += LINK.findall(line.text) + CODE_PATH.findall(line.text)
                for raw in targets:
                    target = _clean(raw)
                    if target is None or (line.number, target) in seen:
                        continue
                    seen.add((line.number, target))
                    message = self._problem(base, target)
                    if message:
                        yield Finding(
                            skill.skill_md.path, line.number, self.rule_id, message
                        )

    @staticmethod
    def _problem(base: Path, target: str) -> str | None:
        resolved = (base / target).resolve()
        if not resolved.is_relative_to(base):
            return f"'{target}' points outside the skill folder"
        if not resolved.exists():
            return f"'{target}' does not exist"
        return None
