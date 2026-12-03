"""Read the papercut inbox: list, group and promote to a draft eval case."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from skillctl.scaffold import MAX_NAME, NAME_PATTERN

INBOX_NAME = "inbox.jsonl"
DRAFTS_DIR = "evals-drafts"
# The version log_papercut.py writes; records without one are version 1.
SCHEMA_VERSION = 1


class PapercutError(Exception):
    """Raised for user-facing problems; the message is safe to print."""


@dataclass(frozen=True)
class Papercut:
    id: str
    created_at: str
    kind: str
    ref: str
    signature: str
    blocked: bool
    agent: str
    text: str
    trying: str
    ran: str
    expected: str
    happened: str
    did_instead: str
    fix: str
    schema_version: int = SCHEMA_VERSION


@dataclass(frozen=True)
class Group:
    ref: str
    signature: str
    count: int
    blocked: int
    ids: tuple[str, ...]
    first_seen: str
    last_seen: str


def _from_record(record: dict[str, object]) -> Papercut | None:
    def text(key: str) -> str:
        value = record.get(key, "")
        return value if isinstance(value, str) else ""

    if not text("id"):
        return None
    version = record.get("schema_version", 1)
    return Papercut(
        schema_version=version if type(version) is int else 0,
        id=text("id"),
        created_at=text("created_at"),
        kind=text("kind"),
        ref=text("ref"),
        signature=text("signature"),
        blocked=record.get("blocked") is True,
        agent=text("agent"),
        text=text("text"),
        trying=text("trying"),
        ran=text("ran"),
        expected=text("expected"),
        happened=text("happened"),
        did_instead=text("did_instead"),
        fix=text("fix"),
    )


def papercuts_home(option: Path | None = None) -> Path:
    """The inbox folder: ``option``, ``PAPERCUTS_HOME`` or the default.

    ``log_papercut.py`` repeats the last two: it uses the standard library only.
    """
    if option is not None:
        return option
    configured = os.environ.get("PAPERCUTS_HOME")
    return Path(configured) if configured else Path.home() / ".agent-papercuts"


def load_papercuts(home: Path) -> list[Papercut]:
    """Read every valid record; blank or malformed lines are skipped."""
    inbox = home / INBOX_NAME
    if not inbox.is_file():
        return []
    result: list[Papercut] = []
    for line in inbox.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        papercut = _from_record(record)
        if papercut is not None:
            result.append(papercut)
    return result


def group_papercuts(papercuts: list[Papercut]) -> list[Group]:
    """Group by (ref, signature); most frequent group first."""
    buckets: dict[tuple[str, str], list[Papercut]] = {}
    for item in papercuts:
        buckets.setdefault((item.ref, item.signature), []).append(item)
    groups = [
        Group(
            ref=ref,
            signature=signature,
            count=len(items),
            blocked=sum(1 for i in items if i.blocked),
            ids=tuple(i.id for i in items),
            first_seen=min(i.created_at for i in items),
            last_seen=max(i.created_at for i in items),
        )
        for (ref, signature), items in buckets.items()
    ]
    return sorted(groups, key=lambda g: (-g.count, g.ref, g.signature))


def find_papercut(papercuts: list[Papercut], prefix: str) -> Papercut:
    exact = [p for p in papercuts if p.id == prefix]
    matches = exact or [p for p in papercuts if p.id.startswith(prefix)]
    if not matches:
        raise PapercutError(f"no papercut with id '{prefix}'")
    if len(matches) > 1:
        raise PapercutError(f"id prefix '{prefix}' is ambiguous")
    return matches[0]


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-")
    return slug or "papercut"


def _valid(name: str) -> bool:
    return len(name) <= MAX_NAME and bool(NAME_PATTERN.match(name))


def promote(papercut: Papercut, root: Path, plugin: str, name: str | None) -> Path:
    """Write a draft eval case under ``plugins/<plugin>/evals-drafts/``.

    Drafts live outside ``evals/`` so an unfinished case never breaks a real
    eval run. The maintainer reviews and moves it by hand.
    """
    case = name or f"{_slug(papercut.signature)}-{papercut.id[:6]}"
    if not _valid(case):
        raise PapercutError(f"invalid case name '{case}'")
    if not _valid(plugin):
        raise PapercutError(f"invalid plugin name '{plugin}'")
    plugins_dir = (root / "plugins").resolve()
    plugin_dir = (plugins_dir / plugin).resolve()
    manifest = plugin_dir / ".claude-plugin" / "plugin.json"
    if not plugin_dir.is_relative_to(plugins_dir) or not manifest.is_file():
        raise PapercutError(f"plugin '{plugin}' not found under {plugins_dir}")
    drafts = (plugin_dir / DRAFTS_DIR).resolve()
    if not drafts.is_relative_to(plugin_dir):
        raise PapercutError(f"'{DRAFTS_DIR}' resolves outside the plugin")
    target = drafts / case
    if target.exists():
        raise PapercutError(f"draft '{case}' already exists")
    (target / "graders").mkdir(parents=True)
    files = {
        target / "prompt.md": _prompt(papercut),
        target / "graders" / "todo.md": _GRADER,
        target / "notes.md": _notes(papercut),
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
    return target


_GRADER = """\
---
type: regex
target: last_message
pattern: 'TODO-replace-with-expected-behavior'
---
"""


def _prompt(p: Papercut) -> str:
    return f"""\
---
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

<!-- DRAFT from papercut {p.id}. Rewrite as a user request that does not name
the skill and states the output path. Delete this comment. -->

{p.trying or "TODO describe the request that triggered the failure."}
"""


def _notes(p: Papercut) -> str:
    return f"""\
# Draft from papercut {p.id}

Review before moving this folder to `evals/`. Replace the placeholder grader,
run the case with and without the plugin, and confirm it fails before the fix.

- ref: {p.ref}
- kind: {p.kind}
- signature: {p.signature}
- blocked: {str(p.blocked).lower()}
- expected: {p.expected}
- happened: {p.happened}
- did instead: {p.did_instead}
- suggested fix: {p.fix}
"""
