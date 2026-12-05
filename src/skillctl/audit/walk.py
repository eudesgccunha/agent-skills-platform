"""Walk a target directory safely: no symlinks followed, hard size limits."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from skillctl.audit.models import AuditFinding

MAX_FILE_BYTES = 1_048_576
MAX_FILES = 5000
MAX_TOTAL_BYTES = 256 * MAX_FILE_BYTES


@dataclass(frozen=True)
class SourceFile:
    path: str
    text: str


def _limit(path: str, message: str) -> AuditFinding:
    return AuditFinding("AU008", "medium", path, 0, "", message)


def _read_regular(full: Path) -> bytes:
    """Read a regular file without following links or blocking on specials."""
    fd = os.open(full, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read(MAX_FILE_BYTES + 1)
    finally:
        os.close(fd)


def _git_internal(parts: tuple[str, ...]) -> bool:
    """True for a file in the top `.git` other than its config and live hooks.

    Only a clone's own `.git` is skipped: git never checks out a nested one.
    """
    if parts[:1] != (".git",) or len(parts) == 1:
        return False
    inside = parts[1:]
    if inside == ("config",):
        return False
    live_hook = len(inside) == 2 and inside[0] == "hooks"
    return not (live_hook and not inside[1].endswith(".sample"))


def walk_target(target: Path) -> tuple[list[SourceFile], list[AuditFinding]]:
    """Return readable text files and AU008 findings for everything skipped."""
    files: list[SourceFile] = []
    findings: list[AuditFinding] = []

    def on_error(error: OSError) -> None:
        name = Path(error.filename) if error.filename else target
        try:
            rel = name.relative_to(target).as_posix()
        except ValueError:
            rel = "."
        findings.append(_limit(rel, "directory not readable"))

    seen = 0
    total = 0
    for root, dirs, names in os.walk(target, followlinks=False, onerror=on_error):
        dirs.sort()
        base = Path(root)
        inside = base.relative_to(target).parts
        if inside == (".git",):
            dirs[:] = [d for d in dirs if d == "hooks" or (base / d).is_symlink()]
        for name in sorted(names) + [d for d in dirs if (base / d).is_symlink()]:
            full = base / name
            rel = full.relative_to(target).as_posix()
            if not full.is_symlink() and _git_internal(full.relative_to(target).parts):
                continue
            try:
                mode = full.lstat().st_mode
            except OSError:
                findings.append(_limit(rel, "cannot stat file"))
                continue
            if stat.S_ISLNK(mode):
                findings.append(_limit(rel, "symlink not followed"))
                continue
            if not stat.S_ISREG(mode):
                findings.append(_limit(rel, "special file not read"))
                continue
            if seen >= MAX_FILES:
                findings.append(_limit(rel, f"file limit {MAX_FILES} reached"))
                return files, findings
            seen += 1
            try:
                data = _read_regular(full)
            except OSError:
                findings.append(_limit(rel, "file not readable"))
                continue
            if len(data) > MAX_FILE_BYTES:
                findings.append(_limit(rel, "file over 1 MiB not read"))
                continue
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                findings.append(_limit(rel, "total size limit reached"))
                return files, findings
            try:
                if b"\x00" in data:
                    raise UnicodeDecodeError("utf-8", b"", 0, 1, "NUL byte")
                files.append(SourceFile(rel, data.decode("utf-8")))
            except UnicodeDecodeError:
                findings.append(_limit(rel, "binary or non-UTF-8 file not read"))
    return files, findings
