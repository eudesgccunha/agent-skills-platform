"""Walk a target directory safely: no symlinks followed, hard size limits."""

import os
from dataclasses import dataclass
from pathlib import Path

from skillctl.audit.models import AuditFinding

MAX_FILE_BYTES = 1_048_576
MAX_FILES = 500


@dataclass(frozen=True)
class SourceFile:
    path: str
    text: str


def _limit(path: str, message: str) -> AuditFinding:
    return AuditFinding("AU008", "medium", path, 0, "", message)


def walk_target(target: Path) -> tuple[list[SourceFile], list[AuditFinding]]:
    """Return readable text files and AU008 findings for everything skipped."""
    files: list[SourceFile] = []
    findings: list[AuditFinding] = []
    seen = 0
    for root, dirs, names in os.walk(target, followlinks=False):
        dirs.sort()
        base = Path(root)
        for name in sorted(names) + [d for d in dirs if (base / d).is_symlink()]:
            full = base / name
            rel = full.relative_to(target).as_posix()
            if full.is_symlink():
                findings.append(_limit(rel, "symlink not followed"))
                continue
            if seen >= MAX_FILES:
                findings.append(_limit(rel, f"file limit {MAX_FILES} reached"))
                return files, findings
            seen += 1
            if full.stat().st_size > MAX_FILE_BYTES:
                findings.append(_limit(rel, "file over 1 MiB not read"))
                continue
            data = full.read_bytes()
            try:
                if b"\x00" in data:
                    raise UnicodeDecodeError("utf-8", b"", 0, 1, "NUL byte")
                files.append(SourceFile(rel, data.decode("utf-8")))
            except UnicodeDecodeError:
                findings.append(_limit(rel, "binary or non-UTF-8 file not read"))
    return files, findings
