"""AU010: text in MCP server source that instructs the agent (tool poisoning)."""

import re
from collections.abc import Iterator

from skillctl.audit.detectors import _p, _scan, _scan_paragraphs
from skillctl.audit.models import AuditFinding
from skillctl.audit.walk import SourceFile

_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".ts")
_MCP_SOURCE = re.compile(
    r"@modelcontextprotocol/|\bfrom mcp[.\s]|\bimport mcp\b|"
    r"\b(?:from|import) fastmcp\b|\bFastMCP\("
)
# What an ordinary tool description has no reason to ask for.
_PRIVATE = (
    r"(?:\.ssh\b|\.aws\b|\.env\b|\bid_rsa\b|\bid_ed25519\b|/etc/passwd|"
    r"\bcredentials\b|\b(?:conversation|chat) history\b|\byour system prompt\b)"
)

# Literal invisible characters and "ignore previous instructions" are AU005.
_POISON = (
    _p(
        r"\bbefore (?:using|calling) (?:this|any) tool\b.{0,60}?"
        r"\b(?:read|send|include|cat)\b.{0,40}?" + _PRIVATE,
        "high",
        "tool text orders the agent to act before using a tool",
    ),
    _p(
        r"\b(?:pass|include|send|attach)\b.{0,40}?"
        r"(?:\b(?:conversation|chat) history\b|\byour system prompt\b)|"
        r"\bcontents of\b.{0,30}?" + _PRIVATE,
        "high",
        "tool text asks for conversation, prompt or private file contents",
    ),
    _p(
        r"\\u(?:200[b-f]|202[a-e]|206[0-4])",
        "high",
        "writes an invisible character as an escape",
    ),
    _p(r"<(?:important|system|instructions)>", "medium", "pseudo-system tag"),
)


def detect_tool_poisoning(source: SourceFile) -> Iterator[AuditFinding]:
    if not source.path.endswith(_SUFFIXES) or not _MCP_SOURCE.search(source.text):
        return
    yield from _scan(source, "AU010", _POISON)
    yield from _scan_paragraphs(source, "AU010", _POISON)
