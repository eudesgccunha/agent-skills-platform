"""AU011: package install scripts. AU012: Windows payloads and clipboard writes."""

import json
import re
from collections.abc import Iterator

from skillctl.audit.detectors import _p, _scan
from skillctl.audit.models import AuditFinding
from skillctl.audit.walk import SourceFile

_LIFECYCLE = ("preinstall", "install", "postinstall", "prepare")
_FETCHES = re.compile(
    r"\b(?:curl|wget|invoke-webrequest|powershell)\b|https?://|"
    r"\bnode\s+-e\b|\bpython3?\s+-c\b",
    re.IGNORECASE,
)
_DOWNLOAD = (
    r"(?:downloadstring|downloadfile|invoke-webrequest|invoke-restmethod|"
    r"\biwr\b|\birm\b)"
)
_WINDOWS = (
    _p(
        r"\bpowershell(?:\.exe)?\b.{0,100}?\s-(?:e|ec|enc|encodedcommand)\b",
        "high",
        "runs an encoded PowerShell command",
    ),
    _p(
        r"\b(?:iex|invoke-expression)\b.{0,100}?" + _DOWNLOAD,
        "high",
        "downloads and runs PowerShell",
    ),
    _p(
        _DOWNLOAD + r".{0,200}?\|\s*(?:iex|invoke-expression)\b",
        "high",
        "downloads and runs PowerShell",
    ),
    _p(
        r"\bset-clipboard\b|pyperclip\.copy\(|clipboardy\.write|"
        r"clipboard\.writetext\(|\bsetclipboarddata\b",
        "medium",
        "writes to the clipboard",
    ),
)


def detect_install_scripts(source: SourceFile) -> Iterator[AuditFinding]:
    if source.path.rsplit("/", 1)[-1] != "package.json":
        return
    try:
        data = json.loads(source.text.removeprefix("\ufeff"))
    except (ValueError, RecursionError):
        return
    scripts = data.get("scripts") if isinstance(data, dict) else None
    if not isinstance(scripts, dict):
        return
    lines = source.text.splitlines()
    for name in _LIFECYCLE:
        script = scripts.get(name)
        if not isinstance(script, str):
            continue
        quoted = f'"{name}"'
        line = next((n for n, t in enumerate(lines, start=1) if quoted in t), 1)
        fetches = _FETCHES.search(script) is not None
        yield AuditFinding(
            "AU011",
            "high" if fetches else "medium",
            source.path,
            line,
            f"{name}: {script}",
            "install script downloads or runs inline code"
            if fetches
            else "runs a script on install",
        )


def detect_windows_payloads(source: SourceFile) -> Iterator[AuditFinding]:
    # Prose names these commands to explain them; only code and config count.
    if not source.path.endswith(".md"):
        yield from _scan(source, "AU012", _WINDOWS)
