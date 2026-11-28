"""Static audit of third-party skill directories. Never runs the target."""

from pathlib import Path

from skillctl.audit.detectors import DETECTORS, escalate
from skillctl.audit.models import AuditError, AuditFinding, AuditReport
from skillctl.audit.report import apply_allow, compute_verdict, sanitize_snippet
from skillctl.audit.walk import walk_target

__all__ = ["AuditError", "AuditFinding", "AuditReport", "scan_directory"]


def scan_directory(
    target: Path, allow: frozenset[tuple[str, str]] = frozenset()
) -> AuditReport:
    """Scan `target` statically. Config files inside the target are not trusted."""
    if not target.is_dir():
        raise AuditError(f"{target} is not a directory")
    files, limits = walk_target(target)
    found: list[AuditFinding] = list(limits)
    for source in files:
        for detector in DETECTORS:
            found.extend(detector(source))
    cleaned = tuple(
        AuditFinding(
            f.rule, f.severity, f.path, f.line, sanitize_snippet(f.snippet), f.message
        )
        for f in apply_allow(escalate(found), allow)
    )
    return AuditReport(str(target), cleaned, len(files), compute_verdict(cleaned))
