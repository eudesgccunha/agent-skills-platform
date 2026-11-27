"""SK004: ``spec.md`` exists and has every required field."""

from collections.abc import Iterable

from skillctl.models import Finding, Workspace
from skillctl.rules.sk001_frontmatter import key_line

STRING_FIELDS = ("name", "tier", "owner", "goal")
NON_EMPTY_LIST_FIELDS = ("outputs", "agents", "models")
LIST_FIELDS = ("required_actions", "forbidden_actions")


def _is_list_of_strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


class SpecRule:
    rule_id = "SK004"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            spec = skill.spec_md
            if spec is None:
                yield Finding(
                    skill.directory / "spec.md", 1, self.rule_id, "spec.md is missing"
                )
                continue
            if spec.frontmatter.data is None:
                yield Finding(
                    spec.path,
                    max(spec.frontmatter.end_line, 1),
                    self.rule_id,
                    spec.frontmatter.error or "invalid frontmatter",
                )
                continue
            data = spec.frontmatter.data
            for field in (*STRING_FIELDS, *NON_EMPTY_LIST_FIELDS, *LIST_FIELDS):
                value = data.get(field)
                problem = None
                if field in STRING_FIELDS:
                    if not isinstance(value, str) or not value.strip():
                        problem = f"'{field}' is required and must be a string"
                elif not _is_list_of_strings(value):
                    problem = f"'{field}' is required and must be a list of strings"
                elif field in NON_EMPTY_LIST_FIELDS and not value:
                    problem = f"'{field}' must not be empty"
                if problem:
                    yield Finding(
                        spec.path, key_line(spec.text, field), self.rule_id, problem
                    )
            name = data.get("name")
            if isinstance(name, str) and name and name != skill.directory.name:
                yield Finding(
                    spec.path,
                    key_line(spec.text, "name"),
                    self.rule_id,
                    f"'name' ({name}) must equal the skill folder "
                    f"({skill.directory.name})",
                )
