from pathlib import Path

import pytest
import support

from skillctl.anatomy import Anatomy, Problem, read_anatomy
from skillctl.loader import parse_frontmatter
from skillctl.models import Document


def read(text: str) -> Anatomy:
    return read_anatomy(Document(Path("SKILL.md"), text, parse_frontmatter(text)))


def with_first_heading(heading: str) -> str:
    return support.VALID_SKILL_MD.replace("### 1. Create the file", heading)


def test_steps_have_numbers_and_line_ranges() -> None:
    steps = read(support.VALID_SKILL_MD).steps
    assert steps is not None
    assert steps.line == 6
    assert [(s.number, s.heading.number, s.end) for s in steps.steps] == [
        (1, 8, 14),
        (2, 14, 20),
    ]
    assert steps.problems == ()


def test_error_recovery_has_line_range() -> None:
    recovery = read(support.VALID_SKILL_MD).recovery
    assert recovery is not None
    assert (recovery.line, recovery.end) == (20, 25)


def test_missing_sections_are_explicit() -> None:
    anatomy = read("---\nname: demo\ndescription: x\n---\n\nJust prose.\n")
    assert anatomy.steps is None
    assert anatomy.recovery is None


@pytest.mark.parametrize("heading", ["###  1. A", "###\t1.\tA"])
def test_extra_blanks_still_make_a_step(heading: str) -> None:
    steps = read(with_first_heading(heading)).steps
    assert steps is not None
    assert [s.number for s in steps.steps] == [1, 2]
    assert steps.problems == ()


@pytest.mark.parametrize("heading", ["### 1.", "### 1.A", "### Notes"])
def test_invalid_heading_delimits_a_block_and_is_a_problem(heading: str) -> None:
    steps = read(with_first_heading(heading)).steps
    assert steps is not None
    assert [s.number for s in steps.steps] == [None, 2]
    assert steps.problems == (
        Problem(8, "step heading must look like '### 1. <objective>'"),
    )


def test_out_of_sequence_number_is_a_problem() -> None:
    steps = read(with_first_heading("### 3. A")).steps
    assert steps is not None
    assert steps.problems == (Problem(8, "expected step 1 but found step 3"),)


def test_indented_heading_is_not_a_step() -> None:
    steps = read(with_first_heading("  ### 1. A")).steps
    assert steps is not None
    assert [s.number for s in steps.steps] == [2]
    assert steps.problems == (Problem(14, "expected step 1 but found step 2"),)


def test_heading_inside_code_fence_is_not_a_step() -> None:
    text = support.VALID_SKILL_MD.replace(
        "Run `cat out.txt`.", "```\n### 9. not a step\n```"
    )
    steps = read(text).steps
    assert steps is not None
    assert [s.number for s in steps.steps] == [1, 2]
