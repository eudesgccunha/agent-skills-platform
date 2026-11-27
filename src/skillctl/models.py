"""Immutable data models shared by the loader, the rules and the CLI."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    """One rule violation at a specific file and line."""

    path: Path
    line: int
    rule: str
    message: str


@dataclass(frozen=True)
class Frontmatter:
    """Result of parsing the YAML frontmatter of a Markdown file."""

    data: Mapping[str, object] | None
    error: str | None
    end_line: int


@dataclass(frozen=True)
class Document:
    """A Markdown file with its parsed frontmatter."""

    path: Path
    text: str
    frontmatter: Frontmatter


@dataclass(frozen=True)
class Skill:
    """A skill folder: ``SKILL.md`` plus an optional ``spec.md``."""

    directory: Path
    skill_md: Document
    spec_md: Document | None


@dataclass(frozen=True)
class Plugin:
    """A plugin folder with its parsed ``plugin.json``."""

    directory: Path
    manifest_path: Path
    manifest: Mapping[str, object] | None
    error: str | None


@dataclass(frozen=True)
class Marketplace:
    """A parsed ``marketplace.json`` and the repository root it lives in."""

    root: Path
    path: Path
    data: Mapping[str, object]


@dataclass(frozen=True)
class Workspace:
    """Everything the rules need to inspect."""

    root: Path
    skills: tuple[Skill, ...]
    plugins: tuple[Plugin, ...]
    marketplace: Marketplace | None
