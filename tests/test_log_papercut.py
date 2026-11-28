import json
import stat
from pathlib import Path

import pytest
import support

script = support.load_script()


@pytest.mark.parametrize(
    "raw",
    [
        "Authorization: Bearer abc123def456",
        "authorization: Basic dXNlcjpwYXNz",
        "curl -H 'Authorization: token ghp_abcdefghijklmnopqrstuvwxyz0123456789'",
        "password=hunter2",
        "PASSWORD: hunter2",
        "api_key = sk-test-1234567890abcdefghij",
        "--token supersecretvalue",
        "export SECRET_KEY=abc123",
        "key sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
        "aws AKIAABCDEFGHIJKLMNOP end",
        "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
        "xoxb-123456789012-abcdefghijkl",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----",
    ],
)
def test_mask_hides_secrets(raw: str) -> None:
    masked = script.mask(raw)
    for secret in (
        "hunter2",
        "abc123def456",
        "dXNlcjpwYXNz",
        "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "sk-test-1234567890abcdefghij",
        "supersecretvalue",
        "abc123",
        "sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
        "AKIAABCDEFGHIJKLMNOP",
        "eyJzdWIiOiIxMjM0NTY3ODkwIn0",
        "xoxb-123456789012-abcdefghijkl",
        "MIIEow",
    ):
        assert secret not in masked
    assert "***" in masked


def test_mask_keeps_harmless_text() -> None:
    text = "kubeconform failed on manifests/app.yaml line 12"
    assert script.mask(text) == text


def test_clip_limits_to_500_characters() -> None:
    assert len(script.clip("x" * 900)) == 500
    assert script.clip("short") == "short"


def test_build_record_has_every_field() -> None:
    record = script.build_record(
        script.parse_args(
            ["--kind", "tool", "--ref", "cmd:kubeconform", "--text", "boom"]
        )
    )
    assert set(record) == {
        "schema_version",
        "id",
        "created_at",
        "kind",
        "ref",
        "signature",
        "blocked",
        "agent",
        "text",
        "trying",
        "ran",
        "expected",
        "happened",
        "did_instead",
        "fix",
    }
    assert record["schema_version"] == 1
    assert record["kind"] == "tool"
    assert record["blocked"] is False
    assert record["agent"] == "claude-code"


def test_build_record_normalises_unknown_kind_and_derives_signature() -> None:
    record = script.build_record(
        script.parse_args(
            ["--kind", "weird", "--happened", "Error 404 at /tmp/abc123/x.yaml"]
        )
    )
    assert record["kind"] == "other"
    assert record["signature"] == "error # at /tmp/#/x.yaml"


def test_build_record_masks_and_clips_every_text_field() -> None:
    record = script.build_record(
        script.parse_args(
            [
                "--ran",
                "curl -H 'Authorization: Bearer abc123def456'",
                "--text",
                "y" * 900,
            ]
        )
    )
    assert "abc123def456" not in record["ran"]
    assert len(record["text"]) == 500


def test_blocked_flag() -> None:
    record = script.build_record(script.parse_args(["--blocked"]))
    assert record["blocked"] is True


def test_ids_are_unique() -> None:
    ids = {script.build_record(script.parse_args([]))["id"] for _ in range(20)}
    assert len(ids) == 20


def test_main_writes_private_inbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "papercuts"
    monkeypatch.setenv("PAPERCUTS_HOME", str(home))
    assert script.main(["--ref", "skill:a", "--text", "one"]) == 0
    assert script.main(["--ref", "skill:a", "--text", "two"]) == 0
    inbox = home / "inbox.jsonl"
    lines = inbox.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["text"] for line in lines] == ["one", "two"]
    assert stat.S_IMODE(home.stat().st_mode) == 0o700
    assert stat.S_IMODE(inbox.stat().st_mode) == 0o600


def test_main_tightens_existing_loose_permissions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "papercuts"
    home.mkdir(mode=0o755)
    (home / "inbox.jsonl").write_text("", encoding="utf-8")
    (home / "inbox.jsonl").chmod(0o644)
    monkeypatch.setenv("PAPERCUTS_HOME", str(home))
    script.main(["--text", "x"])
    assert stat.S_IMODE(home.stat().st_mode) == 0o700
    assert stat.S_IMODE((home / "inbox.jsonl").stat().st_mode) == 0o600


def test_default_home_is_under_user_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PAPERCUTS_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    script.main(["--text", "x"])
    assert (tmp_path / ".agent-papercuts" / "inbox.jsonl").is_file()


def test_main_never_fails_when_home_is_unwritable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("PAPERCUTS_HOME", str(blocker / "sub"))
    assert script.main(["--text", "x"]) == 0
    assert "papercut" in capsys.readouterr().err.lower()


def test_main_never_fails_on_bad_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert script.main(["--no-such-flag"]) == 0
    assert capsys.readouterr().err != ""


def test_script_uses_only_standard_library() -> None:
    import ast
    import sys

    tree = ast.parse(support.SCRIPT_PATH.read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert roots <= set(sys.stdlib_module_names)
