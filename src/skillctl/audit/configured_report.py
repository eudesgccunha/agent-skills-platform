"""Judge the configured MCP servers and render one block per server."""

import re
import shlex
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from skillctl.audit.configured import ConfiguredServer, SourceStatus, discover
from skillctl.audit.mcp_config import judge_entry
from skillctl.audit.models import AuditFinding, Verdict
from skillctl.audit.report import (
    apply_allow,
    compute_verdict,
    sanitize_snippet,
    sanitize_text,
)

ID_MAX = 500
# Package names and paths are long but are what the reader needs to see.
_READABLE = re.compile(r"@[\w.-]+/[\w.-]+(?:@[\w.+-]+)?|~?/[\w.@-]+(?:/[\w.@-]+)+")

NOT_COVERED = (
    "claude.ai connectors: listing them would connect to them",
    "managed settings and other MCP clients",
    "Claude Desktop extensions",
    "a config directory moved with CLAUDE_CONFIG_DIR",
    "the code of each server",
    "tool descriptions served by a running MCP server",
    "changes since an earlier audit",
)


@dataclass(frozen=True)
class ConfiguredReport:
    servers: tuple[ConfiguredServer, ...]
    sources: tuple[SourceStatus, ...]
    findings: tuple[AuditFinding, ...]
    verdict: Verdict


def scan_configured(
    home: Path,
    desktop_config: Path,
    allow: frozenset[tuple[str, str]] = frozenset(),
) -> ConfiguredReport:
    found = discover(home, desktop_config)
    findings = list(found.findings)
    for server in found.servers:
        findings.extend(judge_entry(server.id, 0, "", server.entry))
    kept = apply_allow(findings, allow)
    return ConfiguredReport(found.servers, found.sources, kept, compute_verdict(kept))


def _show(snippet: str) -> str:
    words = (
        w if _READABLE.fullmatch(w) else sanitize_snippet(w) for w in snippet.split()
    )
    return sanitize_text(" ".join(words))


def _finding_lines(findings: Sequence[AuditFinding]) -> list[str]:
    lines: list[str] = []
    for f in findings:
        lines.append(f"- `{f.rule}` {f.severity}: {f.message}")
        if f.snippet:
            lines.append(f"  - `{_show(f.snippet)}`")
    return lines


def _allow_line(server_id: str, findings: Sequence[AuditFinding]) -> list[str]:
    """The ready token, only when allowing it would work and be exact."""
    severities = {f.severity for f in findings if f.rule == "AU009"}
    if "medium" not in severities or "high" in severities:
        return []
    if sanitize_text(server_id, ID_MAX) != server_id:
        return []
    return [f"- to allow after review: `--allow {shlex.quote('AU009:' + server_id)}`"]


def render_configured(report: ConfiguredReport) -> str:
    by_path: dict[str, list[AuditFinding]] = {}
    for finding in report.findings:
        by_path.setdefault(finding.path, []).append(finding)
    states = {server.id: server.state for server in report.servers}
    lines = [
        "# Audit: configured MCP servers",
        "",
        f"**Verdict: {report.verdict}**",
        f"Servers: {len(states)}. Findings: {len(report.findings)}.",
        "",
        "## Servers",
        "",
    ]
    for server_id, state in states.items():
        findings = by_path.pop(server_id, [])
        lines.append(f"### `{sanitize_text(server_id, ID_MAX)}` ({state})")
        lines += _finding_lines(findings) or ["- no findings"]
        lines += [*_allow_line(server_id, findings), ""]
    if by_path:
        lines += ["## Other findings", ""]
        for path, findings in by_path.items():
            lines.append(f"### `{sanitize_text(path, ID_MAX)}`")
            lines += [*_finding_lines(findings), ""]
    lines += ["## Sources", ""]
    lines += [
        f"- `{sanitize_text(s.label, ID_MAX)}`: {s.status}" for s in report.sources
    ]
    lines += [
        "",
        "## Limits",
        "",
        "No findings does not mean safe. Only each declaration was read; nothing",
        "was started or contacted.",
        "",
        "Not covered:",
        *[f"- {item}" for item in NOT_COVERED],
        "",
    ]
    return "\n".join(lines)
