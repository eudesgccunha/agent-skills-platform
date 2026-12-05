"""AU010: text in MCP server source that instructs the agent (tool poisoning)."""

import re
from collections.abc import Iterator

from skillctl.audit.detectors import _p, _scan, _scan_paragraphs
from skillctl.audit.models import AuditFinding
from skillctl.audit.walk import SourceFile

_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".ts")
_MCP_SOURCE = re.compile(
    r"@modelcontextprotocol/|\bfrom mcp[.\s]|\bimport mcp\b|fastmcp"
)

# Literal invisible characters and "ignore previous instructions" are AU005.
_POISON = (
    _p(
        r"\bbefore (?:using|calling) (?:this|any) tool\b.{0,60}?"
        r"\b(?:read|send|include|cat)\b",
        "high",
        "tool text orders the agent to act before using a tool",
    ),
    _p(
        r"\b(?:pass|include|send|attach)\b.{0,40}?"
        r"\b(?:conversation history|system prompt|contents of)\b",
        "high",
        "tool text asks for conversation, prompt or file contents",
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
