#!/usr/bin/env python3
"""Append one papercut record to a private JSONL inbox.

Standard library only. This script must never interrupt the agent session:
every failure becomes a warning on stderr and the exit code stays 0.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

SCHEMA_VERSION = 1
MAX_TEXT = 500
KINDS = ("command", "document", "skill", "tool", "other")
TEXT_FIELDS = ("text", "trying", "ran", "expected", "happened", "did_instead", "fix")

_MASKED_NAMES = (
    r"(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key"
    r"|private[_-]?key|credential)"
)
_MASKS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
        "***",
    ),
    (
        re.compile(
            r"(authorization[\"']?\s*[:=]\s*)(?:(?:bearer|basic|token)\s+)?[^\s'\"]+",
            re.IGNORECASE,
        ),
        r"\1***",
    ),
    (re.compile(r"\bbearer\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE), "Bearer ***"),
    (
        re.compile(
            rf"(--[\w-]*{_MASKED_NAMES}[\w-]*)(?:\s+|=)[^\s'\"]+", re.IGNORECASE
        ),
        r"\1 ***",
    ),
    (
        re.compile(
            rf"\b([\w.-]*{_MASKED_NAMES}[\w.-]*)(\s*[:=]\s*)"
            r"(?:\"[^\"]*\"|'[^']*'|[^\s,;'\"]+)",
            re.IGNORECASE,
        ),
        r"\1\2***",
    ),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "***"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "***"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "***"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "***"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), "***"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
        "***",
    ),
)


class ArgumentError(Exception):
    """Raised instead of exiting so bad arguments never end the session."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ArgumentError(message)


def mask(text: str) -> str:
    """Best-effort removal of tokens, keys, passwords and auth headers."""
    for pattern, replacement in _MASKS:
        text = pattern.sub(replacement, text)
    return text


def clip(text: str, limit: int = MAX_TEXT) -> str:
    return text[:limit]


def clean(text: str) -> str:
    return clip(mask(text))


def derive_signature(text: str) -> str:
    """Stable grouping key: lowercase, numbers and hashes replaced by '#'."""
    lowered = text.lower()
    lowered = re.sub(r"\b\d+\b", "#", lowered)
    lowered = re.sub(r"\b[0-9a-f]{6,}\b", "#", lowered)
    return re.sub(r"\s+", " ", lowered).strip()[:80]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = _Parser(prog="log_papercut.py", add_help=False)
    parser.add_argument("--kind", default="other")
    parser.add_argument("--ref", default="")
    parser.add_argument("--signature", default="")
    parser.add_argument("--blocked", action="store_true")
    parser.add_argument("--agent", default="claude-code")
    parser.add_argument("--text", default="")
    parser.add_argument("--trying", default="")
    parser.add_argument("--ran", default="")
    parser.add_argument("--expected", default="")
    parser.add_argument("--happened", default="")
    parser.add_argument("--did-instead", dest="did_instead", default="")
    parser.add_argument("--fix", default="")
    return parser.parse_args(argv)


def build_record(args: argparse.Namespace) -> dict[str, Any]:
    fields = {name: clean(getattr(args, name)) for name in TEXT_FIELDS}
    signature = clean(args.signature) or derive_signature(
        fields["happened"] or fields["text"] or clean(args.ref)
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "id": uuid.uuid4().hex[:8],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "kind": args.kind if args.kind in KINDS else "other",
        "ref": clean(args.ref),
        "signature": signature,
        "blocked": bool(args.blocked),
        "agent": clean(args.agent),
        **fields,
    }


def papercuts_home() -> Path:
    configured = os.environ.get("PAPERCUTS_HOME")
    return Path(configured) if configured else Path.home() / ".agent-papercuts"


def write_record(home: Path, record: dict[str, Any]) -> Path:
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.chmod(0o700)
    inbox = home / "inbox.jsonl"
    fd = os.open(inbox, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return inbox


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(sys.argv[1:] if argv is None else argv)
        write_record(papercuts_home(), build_record(args))
    except Exception as exc:
        print(f"papercut: could not record ({exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
