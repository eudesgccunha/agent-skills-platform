import json
from pathlib import Path

import pytest
from audit_support import write_target

from skillctl.audit import scan_directory
from skillctl.audit.mcp_config import judge_entry
from skillctl.audit.models import AuditReport
from skillctl.audit.report import render_markdown


def scan(tmp_path: Path, server: dict[str, object]) -> AuditReport:
    text = json.dumps({"mcpServers": {"s": server}}, indent=2)
    return scan_directory(write_target(tmp_path, {".mcp.json": text}))


def severities(report: AuditReport, rule: str) -> set[str]:
    return {f.severity for f in report.findings if f.rule == rule}


@pytest.mark.parametrize(
    ("server", "expected"),
    [
        ({"command": "bash", "args": ["-c", "x"]}, "high"),
        ({"command": "powershell.exe", "args": ["-enc", "QQ=="]}, "high"),
        ({"command": "python3", "args": ["-c", "x"]}, "high"),
        ({"command": "node", "args": [".git/x.js"]}, "high"),
        ({"command": "npx", "args": ["-y", "pkg@latest"]}, "medium"),
        ({"command": "npx", "args": ["-y", "@scope/pkg"]}, "medium"),
        ({"command": "npx", "args": ["-y", "pkg@^1.2.0"]}, "medium"),
        ({"command": "uvx", "args": ["pkg"]}, "medium"),
        ({"command": "docker", "args": ["run", "-i", "img:latest"]}, "medium"),
        ({"command": "npx", "args": ["-y", "@scope/pkg@1.2.3"]}, "low"),
        ({"command": "uvx", "args": ["pkg==1.2.3"]}, "low"),
        ({"command": "node", "args": ["server.js"]}, "low"),
        ({"type": "http", "url": "http://x.example.invalid/mcp"}, "high"),
        ({"type": "http", "url": "https://x.example.invalid/mcp"}, "medium"),
    ],
)
def test_au009_severity(
    tmp_path: Path, server: dict[str, object], expected: str
) -> None:
    assert expected in severities(scan(tmp_path, server), "AU009")


def test_au009_pinned_npx_has_no_au007(tmp_path: Path) -> None:
    report = scan(tmp_path, {"command": "npx", "args": ["-y", "pkg@1.2.3"]})
    assert severities(report, "AU007") == set()
    assert report.verdict == "clean-by-scan"


def test_au009_literal_credential_flagged_and_not_printed(tmp_path: Path) -> None:
    server: dict[str, object] = {
        "command": "node",
        "args": ["s.js"],
        "env": {"API_KEY": "hunter2abc"},
    }
    report = scan(tmp_path, server)
    assert "medium" in severities(report, "AU009")
    au009 = [f for f in report.findings if f.rule == "AU009"]
    assert all("hunter2abc" not in f.snippet + f.message for f in au009)
    assert "hunter2abc" not in render_markdown(report)


def test_au009_env_reference_is_not_a_literal(tmp_path: Path) -> None:
    server: dict[str, object] = {
        "command": "node",
        "args": ["s.js"],
        "env": {"API_KEY": "${API_KEY}"},
    }
    assert severities(scan(tmp_path, server), "AU009") == {"low"}


@pytest.mark.parametrize(
    "text",
    [
        '{"mcpServers": ',
        '{"mcpServers": []}',
        '{"mcpServers": {"s": {"command": "npx", "args": "x"}}}',
        '{"mcpServers": ' + "[" * 100_000,
    ],
)
def test_au009_hostile_config_never_crashes(tmp_path: Path, text: str) -> None:
    report = scan_directory(write_target(tmp_path, {".mcp.json": text}))
    assert "medium" in severities(report, "AU009")


def test_au009_reads_plugin_json_inline_servers(tmp_path: Path) -> None:
    text = '{"name": "p", "mcpServers": {"s": {"command": "sh", "args": ["-c", "x"]}}}'
    report = scan_directory(write_target(tmp_path, {"plugin.json": text}))
    assert "high" in severities(report, "AU009")


def test_au009_reads_vscode_servers_key(tmp_path: Path) -> None:
    text = '{"servers": {"s": {"type": "stdio", "command": "sh", "args": ["-c", "x"]}}}'
    report = scan_directory(write_target(tmp_path, {".vscode/mcp.json": text}))
    assert "high" in severities(report, "AU009")


def test_allow_never_removes_high_au009(tmp_path: Path) -> None:
    servers = {
        "bad": {"command": "sh", "args": ["-c", "x"]},
        "hosted": {"type": "http", "url": "https://x.example.invalid/mcp"},
    }
    text = json.dumps({"mcpServers": servers}, indent=2)
    target = write_target(tmp_path, {".mcp.json": text})
    report = scan_directory(target, frozenset({("AU009", ".mcp.json")}))
    assert severities(report, "AU009") == {"high"}


@pytest.mark.parametrize(
    ("server", "expected"),
    [
        ({"command": "env", "args": ["A=1", "bash", "-c", "x"]}, "high"),
        ({"command": "${X:-bash}"}, "high"),
        ({"command": "npx", "args": ["-c", "x"]}, "high"),
        ({"type": "http", "url": "http://localhost:1@x.example.invalid/m"}, "high"),
        ({"command": "npx", "args": ["-p", "other", "pkg@1.2.3"]}, "medium"),
        ({"command": "uvx", "args": ["--with", "extra", "pkg==1.2.3"]}, "medium"),
        ({"command": "uvx", "args": ["--python", "3.12", "pkg==1.2.3"]}, "low"),
        ({"command": "pipx", "args": ["run", "pkg==1.2.3"]}, "low"),
        ({"command": "docker", "args": ["run", "img@sha256:" + "a" * 64]}, "low"),
        ({"type": "http", "headersHelper": "x", "url": "http://localhost/m"}, "medium"),
    ],
)
def test_au009_evasions_and_pins(
    tmp_path: Path, server: dict[str, object], expected: str
) -> None:
    assert severities(scan(tmp_path, server), "AU009") == {expected}


def test_au009_local_url_is_quiet(tmp_path: Path) -> None:
    server: dict[str, object] = {"type": "http", "url": "http://127.0.0.1:9/mcp"}
    assert severities(scan(tmp_path, server), "AU009") == set()


@pytest.mark.parametrize(
    "entry",
    [
        {"command": "npx", "args": ["git+https://u:hunter2abc@x.invalid/r.git"]},
        {"command": "npx", "args": ["https://x.invalid/p.tgz?t=hunter2abc"]},
        {"command": "node", "args": ["s.js", "--api-key", "hunter2abc"]},
        {"command": "npx", "args": ["--token", "hunter2abc", "pkg@1.2.3"]},
        {"type": "http", "url": "https://u:hunter2abc@x.invalid/m?k=hunter2abc"},
    ],
)
def test_judge_entry_never_copies_a_secret(entry: object) -> None:
    findings = judge_entry("id", 0, "s", entry)
    assert findings
    assert all("hunter2abc" not in f.snippet + f.message for f in findings)


def test_judge_entry_bad_shape_is_one_medium() -> None:
    (finding,) = judge_entry("id", 0, "s", "nope")
    assert (finding.rule, finding.severity, finding.path) == ("AU009", "medium", "id")
