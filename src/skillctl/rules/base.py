"""The ``Rule`` protocol every lint rule implements."""

from collections.abc import Iterable
from typing import Protocol

from skillctl.models import Finding, Workspace


class Rule(Protocol):
    rule_id: str

    def check(self, workspace: Workspace) -> Iterable[Finding]: ...
