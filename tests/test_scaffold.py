from pathlib import Path

import pytest
import support

from skillctl.linter import lint_path
from skillctl.scaffold import ScaffoldError, create_skill


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    support.write_skill(
        tmp_path,
        plugin="k8s",
        skill="existing",
        skill_md=support.VALID_SKILL_MD.replace("name: demo", "name: existing"),
        spec_md=support.VALID_SPEC_MD.replace("name: demo", "name: existing", 1),
    )
    return tmp_path


def test_creates_files_that_pass_lint(repo: Path) -> None:
    created = create_skill(repo, "k8s", "new-skill")
    assert {p.name for p in created} == {"SKILL.md", "spec.md"}
    assert lint_path(repo) == []


@pytest.mark.parametrize(
    "name", ["", "Upper", "under_score", "../x", "a/b", "-a", "a-", "a--b", "x" * 65]
)
def test_rejects_invalid_skill_names(repo: Path, name: str) -> None:
    with pytest.raises(ScaffoldError, match="invalid skill name"):
        create_skill(repo, "k8s", name)


@pytest.mark.parametrize("name", ["", "..", "a/b", "Up"])
def test_rejects_invalid_plugin_names(repo: Path, name: str) -> None:
    with pytest.raises(ScaffoldError, match="invalid plugin name"):
        create_skill(repo, name, "ok-skill")


def test_rejects_unknown_plugin(repo: Path) -> None:
    with pytest.raises(ScaffoldError, match="plugin 'nope' not found"):
        create_skill(repo, "nope", "ok-skill")


def test_rejects_existing_skill(repo: Path) -> None:
    with pytest.raises(ScaffoldError, match="already exists"):
        create_skill(repo, "k8s", "existing")


def test_rejects_root_without_plugins_dir(tmp_path: Path) -> None:
    with pytest.raises(ScaffoldError, match="plugins"):
        create_skill(tmp_path, "k8s", "ok-skill")


def test_rejects_plugin_symlink_escaping_repo(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside")
    (repo / "plugins" / "evil").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ScaffoldError, match="outside"):
        create_skill(repo, "evil", "ok-skill")


def test_rejects_skills_symlink_escaping_plugin(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside")
    plugin = repo / "plugins" / "k8s"
    support.write_plugin_manifest(plugin, "k8s")
    (plugin / "skills").rename(plugin / "skills-old")
    (plugin / "skills").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ScaffoldError, match="outside"):
        create_skill(repo, "k8s", "ok-skill")
    assert list(outside.iterdir()) == []
