from pathlib import Path

import pytest
from audit_support import write_target

from skillctl.audit.models import AuditError, AuditFinding, AuditReport, Severity
from skillctl.audit.report import (
    apply_allow,
    compute_verdict,
    parse_allow,
    render_markdown,
    sanitize_snippet,
)
from skillctl.audit.walk import MAX_FILE_BYTES, MAX_FILES, walk_target


def finding(
    rule: str = "AU001", severity: Severity = "medium", path: str = "a.sh"
) -> AuditFinding:
    return AuditFinding(rule, severity, path, 1, "snippet", "message")


def test_verdict_worst_severity_wins() -> None:
    assert compute_verdict([]) == "clean-by-scan"
    assert compute_verdict([finding(severity="low")]) == "clean-by-scan"
    assert compute_verdict([finding(severity="medium")]) == "suspicious"
    mixed = [finding(severity="medium"), finding(severity="high")]
    assert compute_verdict(mixed) == "malicious-likely"


def test_walk_flags_binary_and_oversized_file(tmp_path: Path) -> None:
    target = write_target(
        tmp_path,
        {
            "bin/tool": b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 64,
            "big.txt": "a" * (MAX_FILE_BYTES + 1),
            "ok.md": "hello\n",
        },
    )
    files, findings = walk_target(target)
    assert [f.path for f in files] == ["ok.md"]
    assert {(f.rule, f.severity, f.path) for f in findings} == {
        ("AU008", "medium", "bin/tool"),
        ("AU008", "medium", "big.txt"),
    }


def test_walk_stops_at_max_files_and_reports(tmp_path: Path) -> None:
    target = write_target(
        tmp_path, {f"f{i:03}.txt": "x\n" for i in range(MAX_FILES + 1)}
    )
    files, findings = walk_target(target)
    assert len(files) == MAX_FILES
    assert any(f.rule == "AU008" and "file limit" in f.message for f in findings)


def test_walk_does_not_follow_symlink_outside_target(tmp_path: Path) -> None:
    secret = tmp_path / "outside.txt"
    secret.write_text("TOP-SECRET-OUTSIDE", encoding="utf-8")
    target = write_target(tmp_path, {"ok.md": "hi\n"})
    (target / "link.txt").symlink_to(secret)
    files, findings = walk_target(target)
    assert all("TOP-SECRET-OUTSIDE" not in f.text for f in files)
    assert [(f.rule, f.severity, f.path) for f in findings] == [
        ("AU008", "medium", "link.txt")
    ]


def test_walk_non_utf8_is_reported_not_crash(tmp_path: Path) -> None:
    target = write_target(tmp_path, {"latin.txt": b"caf\xe9 \xff\xfe text"})
    files, findings = walk_target(target)
    assert files == []
    assert [f.rule for f in findings] == ["AU008"]


def test_sanitize_snippet_strips_control_and_masks_tokens() -> None:
    token = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0"
    raw = f"\x1b[31mred\x1b[0m\r\nkey {token} end " + "x " * 300
    clean = sanitize_snippet(raw)
    assert "\x1b" not in clean
    assert "\r" not in clean and "\n" not in clean
    assert token not in clean
    assert "<masked>" in clean
    assert len(clean) <= 200


def test_parse_allow_rejects_malformed() -> None:
    with pytest.raises(AuditError):
        parse_allow(["AU001"])
    with pytest.raises(AuditError):
        parse_allow(["lowercase:file.sh"])
    assert parse_allow(["AU001:scripts/run.sh"]) == frozenset(
        {("AU001", "scripts/run.sh")}
    )


def test_apply_allow_removes_matching_rule_and_path_only() -> None:
    items = [
        finding("AU001", path="a.sh"),
        finding("AU001", path="b.sh"),
        finding("AU002", path="a.sh"),
    ]
    kept = apply_allow(items, frozenset({("AU001", "a.sh")}))
    assert [(f.rule, f.path) for f in kept] == [("AU001", "b.sh"), ("AU002", "a.sh")]


def test_render_markdown_contains_verdict_limits_notice_and_locations() -> None:
    items = (finding("AU003", "high", "scripts/x.sh"),)
    report = AuditReport("target", items, 3, "malicious-likely")
    text = render_markdown(report)
    assert "malicious-likely" in text
    assert "scripts/x.sh:1" in text
    assert "AU003" in text
    assert "no findings does not mean safe" in text.lower()
    assert "not covered" in text.lower()


def test_walk_file_limit_is_5000() -> None:
    assert MAX_FILES == 5000


def test_walk_reads_only_git_config_and_live_hooks(tmp_path: Path) -> None:
    target = write_target(
        tmp_path,
        {
            ".git/index": b"\x00\x01",
            ".git/objects/ab/cd": b"\x00",
            ".git/config": "[core]\n",
            ".git/hooks/pre-commit": "echo hi\n",
            ".git/hooks/pre-push.sample": "echo sample\n",
            "server.py": "x = 1\n",
        },
    )
    files, findings = walk_target(target)
    assert sorted(f.path for f in files) == [
        ".git/config",
        ".git/hooks/pre-commit",
        "server.py",
    ]
    assert findings == []


def test_report_states_remote_tool_text_is_not_covered() -> None:
    text = render_markdown(AuditReport("t", (), 0, "clean-by-scan"))
    assert "tool descriptions served by a running MCP server" in text
    assert text.startswith("# Audit: t")
