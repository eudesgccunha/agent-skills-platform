"""Static audit of third-party skill directories. Never runs the target."""

from pathlib import Path

from skillctl.audit.detectors import DETECTORS, escalate
from skillctl.audit.mcp_config import credential_literals, detect_mcp_config
from skillctl.audit.mcp_source import detect_tool_poisoning
from skillctl.audit.models import AuditError, AuditFinding, AuditReport
from skillctl.audit.payloads import detect_install_scripts, detect_windows_payloads
from skillctl.audit.report import apply_allow, compute_verdict, sanitize_snippet
from skillctl.audit.walk import walk_target

MCP_DETECTORS = (
    detect_mcp_config,
    detect_tool_poisoning,
    detect_install_scripts,
    detect_windows_payloads,
)

__all__ = ["AuditError", "AuditFinding", "AuditReport", "scan_directory"]


def _mask(snippet: str, secrets: tuple[str, ...]) -> str:
    for secret in sorted(secrets, key=len, reverse=True):
        snippet = snippet.replace(secret, "<masked>")
    return snippet


def scan_directory(
    target: Path, allow: frozenset[tuple[str, str]] = frozenset()
) -> AuditReport:
    """Scan `target` statically. Config files inside the target are not trusted."""
    if not target.is_dir():
        raise AuditError(f"{target} is not a directory")
    files, limits = walk_target(target)
    found: list[AuditFinding] = list(limits)
    secrets: dict[str, tuple[str, ...]] = {}
    for source in files:
        secrets[source.path] = credential_literals(source)
        for detector in (*DETECTORS, *MCP_DETECTORS):
            found.extend(detector(source))
    cleaned = tuple(
        AuditFinding(
            f.rule,
            f.severity,
            f.path,
            f.line,
            sanitize_snippet(_mask(f.snippet, secrets.get(f.path, ()))),
            f.message,
        )
        for f in apply_allow(escalate(found), allow)
    )
    return AuditReport(str(target), cleaned, len(files), compute_verdict(cleaned))
