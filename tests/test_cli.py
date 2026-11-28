from pathlib import Path

import pytest
import support

from skillctl.cli import main


def test_lint_clean_repo_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    support.write_skill(tmp_path)
    assert main(["lint", str(tmp_path)]) == 0
    assert capsys.readouterr().out == ""


def test_lint_reports_findings_and_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    support.write_skill(tmp_path, spec_md=None)
    assert main(["lint", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "spec.md:1 SK004 spec.md is missing" in out


def test_lint_defaults_to_current_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    support.write_skill(tmp_path, spec_md=None)
    monkeypatch.chdir(tmp_path)
    assert main(["lint"]) == 1
    assert capsys.readouterr().out.startswith("plugins/demo-plugin/skills/demo/")


def test_lint_missing_path_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["lint", str(tmp_path / "nope")]) == 2
    assert "not a directory" in capsys.readouterr().err


def test_no_command_exits_two() -> None:
    assert main([]) == 2


def test_unknown_option_exits_two() -> None:
    assert main(["lint", "--bogus"]) == 2


def test_new_creates_skill_that_lints_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    support.write_skill(tmp_path, plugin="k8s")
    assert main(["new", "k8s", "fresh-skill", "--root", str(tmp_path)]) == 0
    assert "SKILL.md" in capsys.readouterr().out
    assert main(["lint", str(tmp_path)]) == 0


def test_new_rejects_bad_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    support.write_skill(tmp_path, plugin="k8s")
    assert main(["new", "k8s", "Bad_Name", "--root", str(tmp_path)]) == 2
    assert "invalid skill name" in capsys.readouterr().err


def test_python_dash_m_entry_point() -> None:
    import runpy

    with pytest.raises(SystemExit) as exc:
        runpy.run_module("skillctl", run_name="__main__")
    assert exc.value.code == 2


def test_new_defaults_root_to_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    support.write_skill(tmp_path, plugin="k8s")
    monkeypatch.chdir(tmp_path)
    assert main(["new", "k8s", "from-cwd"]) == 0
    assert (tmp_path / "plugins/k8s/skills/from-cwd/SKILL.md").is_file()


def test_lint_ignores_skill_fixtures_under_evals(tmp_path: Path) -> None:
    support.write_skill(tmp_path)
    fixture = tmp_path / "plugins" / "demo" / "evals" / "case" / "candidate"
    fixture.mkdir(parents=True)
    (fixture / "SKILL.md").write_text("---\nname: wrong\n---\n", encoding="utf-8")
    assert main(["lint", str(tmp_path)]) == 0
