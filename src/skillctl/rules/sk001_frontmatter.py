"""SK001: ``SKILL.md`` frontmatter is valid and ``name`` matches the folder."""

import re
from collections.abc import Iterable

from skillctl.models import Finding, Workspace

ALLOWED_KEYS = frozenset(
    {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
)
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def key_line(text: str, key: str) -> int:
    """First line number declaring ``key`` in the file, or 1."""
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith(f"{key}:"):
            return number
    return 1


class FrontmatterRule:
    rule_id = "SK001"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            doc = skill.skill_md
            front = doc.frontmatter
            if front.data is None:
                message = front.error or "invalid frontmatter"
                yield Finding(doc.path, max(front.end_line, 1), self.rule_id, message)
                continue
            for key in front.data:
                if key not in ALLOWED_KEYS:
                    yield Finding(
                        doc.path,
                        key_line(doc.text, key),
                        self.rule_id,
                        f"unknown frontmatter field '{key}'",
                    )
            name = front.data.get("name")
            line = key_line(doc.text, "name")
            problem = None
            if not isinstance(name, str) or not name:
                problem = "'name' is required and must be a string"
            elif len(name) > 64 or not NAME_PATTERN.match(name):
                problem = "'name' must be 1-64 lowercase letters, digits and hyphens"
            elif name != skill.directory.name:
                problem = (
                    f"'name' ({name}) must equal the folder name "
                    f"({skill.directory.name})"
                )
            if problem:
                yield Finding(doc.path, line, self.rule_id, problem)
