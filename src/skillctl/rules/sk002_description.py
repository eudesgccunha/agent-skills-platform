"""SK002: ``description`` is present and at most 1024 characters."""

from collections.abc import Iterable

from skillctl.models import Finding, Workspace
from skillctl.rules.sk001_frontmatter import key_line

MAX_DESCRIPTION = 1024


class DescriptionRule:
    rule_id = "SK002"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            doc = skill.skill_md
            if doc.frontmatter.data is None:
                continue
            description = doc.frontmatter.data.get("description")
            line = key_line(doc.text, "description")
            if not isinstance(description, str) or not description.strip():
                message = "'description' is required and must be a non-empty string"
            elif len(description) > MAX_DESCRIPTION:
                message = (
                    f"'description' has {len(description)} characters "
                    f"(maximum {MAX_DESCRIPTION})"
                )
            else:
                continue
            yield Finding(doc.path, line, self.rule_id, message)
