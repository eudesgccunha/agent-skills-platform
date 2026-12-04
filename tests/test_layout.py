"""One rule for finding plugins and skills by name."""

from pathlib import Path

import pytest
import support

from skillctl.ablation import AblationError, EvalScore, run_ablation
from skillctl.cli import main
from skillctl.layout import LayoutError, find_skill, is_name


def repo_with_skill(root: Path) -> Path:
    plugin = root / "plugins" / "k8s"
    skill = plugin / "skills" / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(support.VALID_SKILL_MD, encoding="utf-8")
    (plugin / ".claude-plugin").mkdir()
    (plugin / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    return plugin


def move_out_and_link(path: Path, outside: Path) -> None:
    outside.parent.mkdir(parents=True, exist_ok=True)
    path.rename(outside)
    path.symlink_to(outside, target_is_directory=True)


def test_find_skill_returns_the_plugin(tmp_path: Path) -> None:
    plugin = repo_with_skill(tmp_path)
    assert find_skill(tmp_path, "k8s", "demo") == plugin.resolve()


@pytest.mark.parametrize("part", ["", "skills", "skills/demo"])
def test_a_symlink_that_escapes_is_refused(tmp_path: Path, part: str) -> None:
    repo = tmp_path / "repo"
    plugin = repo_with_skill(repo)
    move_out_and_link(plugin / part if part else plugin, tmp_path / "out" / "moved")
    with pytest.raises(LayoutError, match="resolves outside"):
        find_skill(repo, "k8s", "demo")


@pytest.mark.parametrize(
    "argv",
    [["new", "k8s", "other"], ["ablate", "k8s", "demo"]],
)
def test_a_plugin_without_manifest_is_not_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    plugin = repo_with_skill(tmp_path)
    (plugin / ".claude-plugin" / "plugin.json").unlink()
    assert main([*argv, "--root", str(tmp_path)]) == 2
    assert "plugin 'k8s' not found" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("value", "valid"),
    [("a" * 64, True), ("a" * 65, False), ("a-b", True), ("a--b", False)],
)
def test_name_rule(value: str, valid: bool) -> None:
    assert is_name(value) is valid


@pytest.mark.parametrize("part", ["skills/demo", "skills/demo/SKILL.md"])
def test_ablation_never_writes_through_a_link_into_the_original(
    tmp_path: Path, part: str
) -> None:
    plugin = repo_with_skill(tmp_path)
    link = plugin / part
    kept = plugin / "kept" / link.name
    kept.parent.mkdir()
    link.rename(kept)
    link.symlink_to(kept.resolve(), target_is_directory=kept.is_dir())
    original = (plugin / "skills" / "demo" / "SKILL.md").read_text(encoding="utf-8")
    with pytest.raises(AblationError, match="symbolic link"):
        run_ablation(plugin, "demo", 1, 5, lambda *args: EvalScore(1.0, 0.0))
    assert (plugin / "skills" / "demo" / "SKILL.md").read_text("utf-8") == original
