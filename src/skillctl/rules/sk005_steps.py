"""SK005 and SK006: numbered steps, each closed by a ``Verify:`` line."""

from collections.abc import Iterable

from skillctl.anatomy import read_anatomy
from skillctl.markdown import Line
from skillctl.models import Finding, Workspace


class StepsRule:
    rule_id = "SK005"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            path = skill.skill_md.path
            steps = read_anatomy(skill.skill_md).steps
            if steps is None:
                yield Finding(path, 1, self.rule_id, "missing '## Steps' section")
                continue
            if not steps.steps:
                yield Finding(
                    path, steps.line, self.rule_id, "'## Steps' has no '### N.' steps"
                )
            for problem in steps.problems:
                yield Finding(path, problem.line, self.rule_id, problem.message)


class VerifyRule:
    rule_id = "SK006"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for skill in workspace.skills:
            steps = read_anatomy(skill.skill_md).steps
            if steps is None:
                continue
            for step in steps.steps:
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
