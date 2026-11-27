"""SK005 and SK006: numbered steps, each closed by a ``Verify:`` line."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from skillctl.markdown import Line, body_lines, heading_line, section
from skillctl.models import Finding, Skill, Workspace

NUMBERED = re.compile(r"^###\s+(\d+)\.\s+\S")
HEADING3 = re.compile(r"^###\s+")


@dataclass(frozen=True)
class Step:
    heading: Line
    number: int | None
    body: tuple[Line, ...]


def parse_steps(skill: Skill) -> tuple[int, list[Step]] | None:
    """Return (line of ``## Steps``, steps) or None without a Steps section."""
    lines = body_lines(skill.skill_md)
    region = section(lines, "Steps", include_code=True)
    if region is None:
        return None
    steps: list[Step] = []
    current: Line | None = None
    body: list[Line] = []
    for line in region:
        if not line.in_code and HEADING3.match(line.text):
            if current is not None:
                steps.append(_make(current, body))
            current, body = line, []
        elif current is not None:
            body.append(line)
    if current is not None:
        steps.append(_make(current, body))
    return heading_line(lines, "Steps"), steps


def _make(heading: Line, body: list[Line]) -> Step:
    match = NUMBERED.match(heading.text)
    return Step(heading, int(match.group(1)) if match else None, tuple(body))


class StepsRule:
    rule_id = "SK005"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            path = skill.skill_md.path
            parsed = parse_steps(skill)
            if parsed is None:
                yield Finding(path, 1, self.rule_id, "missing '## Steps' section")
                continue
            steps_line, steps = parsed
            if not steps:
                yield Finding(
                    path, steps_line, self.rule_id, "'## Steps' has no '### N.' steps"
                )
            for expected, step in enumerate(steps, start=1):
                if step.number is None:
                    yield Finding(
                        path,
                        step.heading.number,
                        self.rule_id,
                        f"step heading must look like '### {expected}. <objective>'",
                    )
                elif step.number != expected:
                    yield Finding(
                        path,
                        step.heading.number,
                        self.rule_id,
                        f"expected step {expected} but found step {step.number}",
                    )


class VerifyRule:
    rule_id = "SK006"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            parsed = parse_steps(skill)
            if parsed is None:
                continue
            for step in parsed[1]:
                if not any(_is_verify(line) for line in step.body):
                    yield Finding(
                        skill.skill_md.path,
                        step.heading.number,
                        self.rule_id,
                        "step has no 'Verify:' line",
                    )


def _is_verify(line: Line) -> bool:
    text = line.text.strip()
    return not line.in_code and text.startswith("Verify:") and bool(text[7:].strip())
