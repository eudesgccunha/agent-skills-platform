"""Regression tests from the final review of the configured MCP audit."""

import json
from pathlib import Path

import pytest

from skillctl.audit.configured_report import render_configured, scan_configured
from skillctl.audit.mcp_config import judge_entry


def put(home: Path, name: str, data: object) -> Path:
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize(
    "entry",
    [
        {
            "command": "uv",
            "args": ["run", "--index-url", "https://me:hunter2@p.invalid/s", "x"],
        },
        {"command": "uv", "args": ["run", "--zzz", "https://me:hunter2@p.invalid"]},
        {"command": "node server.js --token hunter2"},
        {"command": "timeout", "args": ["--foo", "hunter2", "node"]},
        {"command": "${BIN:-/opt/hunter2/node}"},
        {"command": "npx", "args": ["--auth", "hunter2", "pkg"]},
    ],
)
def test_no_argument_text_leaks(entry: object) -> None:
    findings = judge_entry("id", 0, "", entry)
    assert findings
    assert all("hunter2" not in f.snippet + f.message for f in findings)


def test_uv_run_with_index_url_judges_the_real_program() -> None:
    args = ["run", "--index-url", "https://x.invalid", "bash", "-c", "x"]
    findings = judge_entry("id", 0, "", {"command": "uv", "args": args})
    assert ("high", "uv bash") in {(f.severity, f.snippet) for f in findings}


def test_a_wrapped_shell_is_still_named() -> None:
    entry = {"command": "sudo", "args": ["bash", "-c", "x"]}
    (finding,) = judge_entry("id", 0, "", entry)
    assert finding.snippet == "sudo bash"


def registry(home: Path, data: object) -> None:
    put(home, ".claude/plugins/installed_plugins.json", data)


def test_two_installs_of_a_plugin_have_two_ids(tmp_path: Path) -> None:
    for name in ("a", "b"):
        server = {"type": "http", "url": f"https://{name}.invalid/m"}
        put(tmp_path / name, ".mcp.json", {"mcpServers": {"g": server}})
    installs = [{"installPath": str(tmp_path / n)} for n in ("a", "b")]
    registry(tmp_path, {"version": 2, "plugins": {"x@m": installs}})
    first = scan_configured(tmp_path, tmp_path / "d.json")
    ids = [s.id for s in first.servers]
    assert len(set(ids)) == 2
    allow = frozenset({("AU009", ids[0])})
    second = scan_configured(tmp_path, tmp_path / "d.json", allow)
    assert [f.path for f in second.findings] == [ids[1]]


def test_one_plugin_declaring_a_name_twice_has_two_ids(tmp_path: Path) -> None:
    root = tmp_path / "a"
    put(root, ".mcp.json", {"mcpServers": {"g": {"command": "node"}}})
    put(root, ".claude-plugin/plugin.json", {"mcpServers": {"g": {"command": "sh"}}})
    registry(tmp_path, {"version": 2, "plugins": {"x@m": [{"installPath": str(root)}]}})
    report = scan_configured(tmp_path, tmp_path / "d.json")
    assert len({s.id for s in report.servers}) == 2
    assert "Servers: 2." in render_configured(report)


@pytest.mark.parametrize(
    "data",
    [
        {"x@m": {"installPath": "/p"}},
        {"version": 1, "plugins": {"x@m": {"installPath": "/p"}}},
        {"version": 2, "plugins": []},
        {"version": 2, "plugins": {"x@m": {"installPath": "/p"}}},
        {"version": 2, "plugins": {"x@m": [{}]}},
    ],
)
def test_unknown_registry_shape_is_not_clean(tmp_path: Path, data: object) -> None:
    registry(tmp_path, data)
    report = scan_configured(tmp_path, tmp_path / "d.json")
    assert report.verdict == "suspicious"
