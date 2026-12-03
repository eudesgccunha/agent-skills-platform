"""Skill anatomy: the Steps and the Error recovery of a ``SKILL.md``.

Lint and ablation read the anatomy here, so both see the same steps.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from skillctl.markdown import Line, body_lines, heading_line, section
from skillctl.models import Document

STEP_HEADING = re.compile(r"^###\s+(\d+)\.\s+\S")
HEADING3 = re.compile(r"^###\s+")


@dataclass(frozen=True)
class Step:
    """One ``###`` block under Steps; ``number`` is None for a bad heading."""

    heading: Line
    number: int | None
    body: tuple[Line, ...]
    end: int
    """Line number after the last line of the block."""


@dataclass(frozen=True)
class Problem:
    """A structural problem of the Steps."""

    line: int
    message: str


@dataclass(frozen=True)
class Steps:
    line: int
    steps: tuple[Step, ...]
    problems: tuple[Problem, ...]


@dataclass(frozen=True)
class ErrorRecovery:
    line: int
    end: int
    """Line number after the last line of the section."""
    body: tuple[Line, ...]


@dataclass(frozen=True)
class Anatomy:
    steps: Steps | None
    recovery: ErrorRecovery | None


def read_anatomy(doc: Document) -> Anatomy:
    """Read both parts; a part without its ``##`` heading is None."""
    lines = body_lines(doc)
    return Anatomy(_read_steps(lines), _read_recovery(lines))


def _read_steps(lines: list[Line]) -> Steps | None:
    region = section(lines, "Steps", include_code=True)
    if region is None:
        return None
    starts = [
        index
        for index, line in enumerate(region)
        if not line.in_code and HEADING3.match(line.text)
    ]
    steps: list[Step] = []
    for start, after in pairwise([*starts, len(region)]):
        heading = region[start]
        match = STEP_HEADING.match(heading.text)
        end = region[after].number if after < len(region) else region[-1].number + 1
        number = int(match.group(1)) if match else None
        steps.append(Step(heading, number, tuple(region[start + 1 : after]), end))
    return Steps(heading_line(lines, "Steps"), tuple(steps), _problems(steps))


def _problems(steps: Sequence[Step]) -> tuple[Problem, ...]:
    problems: list[Problem] = []
    for expected, step in enumerate(steps, start=1):
        if step.number is None:
            message = f"step heading must look like '### {expected}. <objective>'"
        elif step.number != expected:
            message = f"expected step {expected} but found step {step.number}"
        else:
            continue
        problems.append(Problem(step.heading.number, message))
    return tuple(problems)


def _read_recovery(lines: list[Line]) -> ErrorRecovery | None:
    region = section(lines, "Error recovery", include_code=True)
    if region is None:
        return None
    line = heading_line(lines, "Error recovery")
    end = region[-1].number + 1 if region else line + 1
    return ErrorRecovery(line, end, tuple(region))
