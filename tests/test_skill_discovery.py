"""Pin the layout that generic skill installers (npx skills) can discover."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
MAX_DEPTH = 3


def skill_files() -> list[Path]:
    return sorted((REPO / "plugins").glob("*/skills/*/SKILL.md"))


def test_repo_has_skills() -> None:
    assert {p.parent.name for p in skill_files()} >= {"k8s-manifest", "log-papercut"}


def test_every_skill_is_discoverable() -> None:
    for path in skill_files():
        skills_dir = path.parents[1]
        assert skills_dir.name == "skills"
        assert len(path.relative_to(skills_dir).parts) - 1 <= MAX_DEPTH
        front = yaml.safe_load(path.read_text(encoding="utf-8").split("---")[1])
        assert front["name"] == path.parent.name
        assert isinstance(front["description"], str) and front["description"]


def test_skills_stay_self_contained() -> None:
    """A copied skill folder must not need files outside itself."""
    for path in skill_files():
        text = path.read_text(encoding="utf-8")
        assert "../" not in text
