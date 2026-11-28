"""Small Markdown helpers: code-fence aware line scanning and sections."""

from dataclasses import dataclass

from skillctl.models import Document


@dataclass(frozen=True)
class Line:
    number: int
    text: str
    in_code: bool


def body_lines(doc: Document) -> list[Line]:
    """Lines after the frontmatter, flagged when inside a fenced code block."""
    lines = doc.text.splitlines()
    start = doc.frontmatter.end_line
    result: list[Line] = []
    fenced = False
    for number, text in enumerate(lines, start=1):
        if number <= start:
            continue
        if text.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            result.append(Line(number, text, True))
            continue
        result.append(Line(number, text, fenced))
    return result


def prose(lines: list[Line]) -> list[Line]:
    return [line for line in lines if not line.in_code]


def section(
    lines: list[Line], title: str, *, include_code: bool = False
) -> list[Line] | None:
    """Lines under ``## title``; None when the heading is missing.

    Headings inside code fences never count. Code lines are dropped unless
    ``include_code`` is set.
    """
    heading = f"## {title}".lower()
    found = False
    result: list[Line] = []
    for line in lines:
        text = line.text.strip().lower()
        if not line.in_code and text == heading:
            found = True
            continue
        if found and not line.in_code and text.startswith("## "):
            break
        if found and (include_code or not line.in_code):
            result.append(line)
    return result if found else None


def heading_line(lines: list[Line], title: str) -> int:
    """Line number of ``## title`` or 1 when absent."""
    heading = f"## {title}".lower()
    for line in prose(lines):
        if line.text.strip().lower() == heading:
            return line.number
    return 1
