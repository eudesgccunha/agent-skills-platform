from pathlib import Path

import pytest
import support

from skillctl.cli import main
from skillctl.papercuts import (
    PapercutError,
    find_papercut,
    group_papercuts,
    load_papercuts,
    promote,
)


def write_inbox(home: Path, *lines: str) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "inbox.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_load_skips_blank_and_malformed_lines(tmp_path: Path) -> None:
    write_inbox(tmp_path, support.papercut_line(), "", "{not json", "[1]")
    assert [p.id for p in load_papercuts(tmp_path)] == ["aaaa1111"]


def test_load_missing_inbox_is_empty(tmp_path: Path) -> None:
    assert load_papercuts(tmp_path) == []


def test_group_by_ref_and_signature_sorted_by_count(tmp_path: Path) -> None:
    write_inbox(
        tmp_path,
        support.papercut_line(id="a1"),
        support.papercut_line(id="a2", blocked=True),
        support.papercut_line(id="b1", ref="cmd:x", signature="other"),
        support.papercut_line(id="a3", created_at="2026-02-01T00:00:00+00:00"),
    )
    groups = group_papercuts(load_papercuts(tmp_path))
    assert [(g.ref, g.signature, g.count) for g in groups] == [
        ("skill:k8s-manifest", "root user request ignored", 3),
        ("cmd:x", "other", 1),
    ]
    assert groups[0].blocked == 1
    assert groups[0].ids == ("a1", "a2", "a3")
    assert groups[0].last_seen == "2026-02-01T00:00:00+00:00"


def test_find_by_unique_prefix(tmp_path: Path) -> None:
    write_inbox(
        tmp_path, support.papercut_line(id="abc123"), support.papercut_line(id="abd999")
    )
    papercuts = load_papercuts(tmp_path)
    assert find_papercut(papercuts, "abc").id == "abc123"
    with pytest.raises(PapercutError, match="ambiguous"):
        find_papercut(papercuts, "ab")
    with pytest.raises(PapercutError, match="no papercut"):
        find_papercut(papercuts, "zzz")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    support.write_skill(tmp_path, plugin="k8s")
    return tmp_path


def test_promote_writes_draft_outside_live_evals(repo: Path, tmp_path: Path) -> None:
    write_inbox(tmp_path / "home", support.papercut_line())
    papercut = load_papercuts(tmp_path / "home")[0]
    draft = promote(papercut, repo, "k8s", None)
    assert draft == repo / "plugins/k8s/evals-drafts/root-user-request-ignored-aaaa11"
    prompt = (draft / "prompt.md").read_text(encoding="utf-8")
    assert "generate a manifest for a legacy image" in prompt
    notes = (draft / "notes.md").read_text(encoding="utf-8")
    assert "skill:k8s-manifest" in notes
    assert "runAsNonRoot true" in notes
    assert list((draft / "graders").glob("*.md"))
    assert not (repo / "plugins/k8s/evals").exists()


def test_promote_uses_given_name_and_refuses_overwrite(
    repo: Path, tmp_path: Path
) -> None:
    write_inbox(tmp_path / "home", support.papercut_line())
    papercut = load_papercuts(tmp_path / "home")[0]
    promote(papercut, repo, "k8s", "my-case")
    with pytest.raises(PapercutError, match="already exists"):
        promote(papercut, repo, "k8s", "my-case")
    with pytest.raises(PapercutError, match="invalid"):
        promote(papercut, repo, "k8s", "Bad Name")
    with pytest.raises(PapercutError, match="plugin 'nope'"):
        promote(papercut, repo, "nope", "x")


def test_cli_list_group_promote(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    write_inbox(home, support.papercut_line(), support.papercut_line(id="bbbb2222"))
    assert main(["papercut", "list", "--home", str(home)]) == 0
    out = capsys.readouterr().out
    assert "aaaa1111" in out and "bbbb2222" in out
    assert main(["papercut", "group", "--home", str(home)]) == 0
    assert capsys.readouterr().out.startswith("2 skill:k8s-manifest")
    code = main(
        [
            "papercut",
            "promote",
            "aaaa",
            "--plugin",
            "k8s",
            "--home",
            str(home),
            "--root",
            str(repo),
        ]
    )
    assert code == 0
    assert "evals-drafts" in capsys.readouterr().out


def test_cli_promote_errors_exit_two(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    write_inbox(home, support.papercut_line())
    args = ["papercut", "promote", "zzz", "--plugin", "k8s", "--home", str(home)]
    assert main([*args, "--root", str(repo)]) == 2
    assert "no papercut" in capsys.readouterr().err


def test_cli_home_defaults_from_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_inbox(tmp_path / "ph", support.papercut_line())
    monkeypatch.setenv("PAPERCUTS_HOME", str(tmp_path / "ph"))
    assert main(["papercut", "list"]) == 0
    assert "aaaa1111" in capsys.readouterr().out
    monkeypatch.delenv("PAPERCUTS_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "empty"))
    assert main(["papercut", "list"]) == 0
    assert capsys.readouterr().out == ""
