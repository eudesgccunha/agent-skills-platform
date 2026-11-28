"""Data types shared by the audit modules."""

from dataclasses import dataclass
from typing import Literal

Severity = Literal["high", "medium", "low"]
Verdict = Literal["clean-by-scan", "suspicious", "malicious-likely"]


class AuditError(Exception):
    """A problem the user can fix: bad target, bad option."""


@dataclass(frozen=True)
class AuditFinding:
    rule: str
    severity: Severity
    path: str
    line: int
    snippet: str
    message: str


@dataclass(frozen=True)
class AuditReport:
    target: str
    findings: tuple[AuditFinding, ...]
    files_scanned: int
    verdict: Verdict
