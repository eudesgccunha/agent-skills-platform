"""Helpers to build throwaway audit targets inside tests."""

from collections.abc import Mapping
from pathlib import Path


def write_target(root: Path, files: Mapping[str, str | bytes]) -> Path:
    """Create `root/target` with the given relative files and return it."""
    target = root / "target"
    target.mkdir()
    for name, content in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return target
