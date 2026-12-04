"""What the script writes is what skillctl reads."""

import argparse
import dataclasses
import json
from pathlib import Path

import pytest
import support

from skillctl.cli import main
from skillctl.papercuts import SCHEMA_VERSION, load_papercuts, papercuts_home

SCRIPT = support.load_script()


def record() -> dict[str, object]:
    argv = ["--kind", "skill", "--ref", "skill:x", "--blocked", "--text", "t"]
    argv += ["--trying", "a", "--ran", "b", "--expected", "c"]
    argv += ["--happened", "d", "--did-instead", "e", "--fix", "f"]
    args: argparse.Namespace = SCRIPT.parse_args(argv)
    return dict(SCRIPT.build_record(args))


def test_round_trip_keeps_every_field(tmp_path: Path) -> None:
    written = record()
    SCRIPT.write_record(tmp_path, written)
    [read] = load_papercuts(tmp_path)
    assert dataclasses.asdict(read) == written
    assert SCRIPT.SCHEMA_VERSION == SCHEMA_VERSION


@pytest.mark.parametrize("configured", [None, "elsewhere"])
def test_writer_and_reader_agree_on_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, configured: str | None
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("PAPERCUTS_HOME", raising=False)
    if configured:
        monkeypatch.setenv("PAPERCUTS_HOME", str(tmp_path / configured))
    assert papercuts_home() == SCRIPT.papercuts_home()


def test_unknown_version_is_read_and_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    newer = record() | {"schema_version": SCHEMA_VERSION + 1}
    (tmp_path / "inbox.jsonl").write_text(json.dumps(newer) + "\n", "utf-8")
    assert main(["papercut", "list", "--home", str(tmp_path)]) == 0
    out, err = capsys.readouterr()
    assert str(newer["id"]) in out
    assert "1 record(s) with an unknown schema_version" in err


def test_record_without_a_version_is_version_one(tmp_path: Path) -> None:
    old = record()
    del old["schema_version"]
    (tmp_path / "inbox.jsonl").write_text(json.dumps(old) + "\n", "utf-8")
    assert load_papercuts(tmp_path)[0].schema_version == 1
