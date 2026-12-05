"""Verdict, allowlist, snippet sanitizing and Markdown rendering."""

import re
from collections.abc import Sequence

from skillctl.audit.models import AuditError, AuditFinding, AuditReport, Verdict

SNIPPET_MAX = 200
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_TOKEN = re.compile(r"(?<![A-Za-z0-9_\-+/=])[A-Za-z0-9_\-+/=]{24,}")
_ALLOW = re.compile(r"^(AU\d{3}):(.+)$")

NOT_COVERED = (
    "heavily obfuscated code",
    "compiled binaries and archives",
    "payloads downloaded after install",
    "behavior that only shows at runtime",
    "tool descriptions served by a running MCP server",
)


def compute_verdict(findings: Sequence[AuditFinding]) -> Verdict:
    severities = {f.severity for f in findings}
    if "high" in severities:
        return "malicious-likely"
    if "medium" in severities:
        return "suspicious"
    return "clean-by-scan"


def parse_allow(items: Sequence[str]) -> frozenset[tuple[str, str]]:
    allowed: set[tuple[str, str]] = set()
    for item in items:
        match = _ALLOW.match(item)
        if match is None:
            raise AuditError(
                f"bad --allow value {item!r}; use RULE:path, e.g. AU001:a.sh, "
                "or AU009:<server id>"
            )
        allowed.add((match.group(1), match.group(2)))
    return frozenset(allowed)


def apply_allow(
    findings: Sequence[AuditFinding], allow: frozenset[tuple[str, str]]
) -> tuple[AuditFinding, ...]:
    """Drop allowed findings. A high AU009 cannot be allowed: --allow covers a
    whole file, and would hide a hostile server added to it later."""
    return tuple(
        f
        for f in findings
        if (f.rule, f.path) not in allow or (f.rule, f.severity) == ("AU009", "high")
    )


def sanitize_text(text: str, limit: int = SNIPPET_MAX) -> str:
    """Make untrusted text safe to print inside a Markdown code span."""
    text = _CONTROL.sub(" ", text)
    text = " ".join(text.split())
    return text.replace("`", "'")[:limit]


def sanitize_snippet(line: str) -> str:
    return sanitize_text(_TOKEN.sub("<masked>", _CONTROL.sub(" ", line)))


def render_markdown(report: AuditReport) -> str:
    lines = [
        f"# Audit: {sanitize_text(report.target)}",
        "",
        f"**Verdict: {report.verdict}**",
        f"Files scanned: {report.files_scanned}. Findings: {len(report.findings)}.",
        "",
    ]
    for f in report.findings:
        path = sanitize_text(f.path)
        where = f"{path}:{f.line}" if f.line else path
        lines.append(f"- `{f.rule}` {f.severity} `{where}`: {f.message}")
        if f.snippet:
            lines.append(f"  - `{sanitize_snippet(f.snippet)}`")
    lines += [
        "",
        "## Limits",
        "",
        "No findings does not mean safe. This is a static, heuristic check.",
        "",
        "Not covered:",
        *[f"- {item}" for item in NOT_COVERED],
        "",
    ]
    return "\n".join(lines)
