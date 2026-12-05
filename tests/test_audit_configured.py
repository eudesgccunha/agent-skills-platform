import json
import os
from pathlib import Path

import pytest

from skillctl.audit import configured
from skillctl.audit.configured import Discovery, discover


def put(home: Path, name: str, data: object) -> Path:
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def run(home: Path) -> Discovery:
    return discover(home, home / "desktop.json")


S = {"command": "node"}


def test_reads_every_source(tmp_path: Path) -> None:
    project = tmp_path / "p"
    plugin = tmp_path / "plug"
    put(
        tmp_path,
        ".claude.json",
        {"mcpServers": {"u": S}, "projects": {str(project): {"mcpServers": {"l": S}}}},
    )
    put(project, ".mcp.json", {"mcpServers": {"j": S}})
    put(tmp_path, "desktop.json", {"mcpServers": {"d": S}})
    put(plugin, ".mcp.json", {"mcpServers": {"g": S}})
    put(
        tmp_path,
        ".claude/plugins/installed_plugins.json",
        {"version": 2, "plugins": {"x@m": [{"installPath": str(plugin)}]}},
    )
    assert sorted(s.id for s in run(tmp_path).servers) == [
        "plugin:x@m#g",
        "~/.claude.json#u",
        "~/.claude.json[~/p]#l",
        "~/desktop.json#d",
        "~/p/.mcp.json#j",
    ]


def test_disabled_states(tmp_path: Path) -> None:
    project = tmp_path / "p"
    entry = {
        "mcpServers": {"l": S},
        "disabledMcpServers": ["l", "u"],
        "disabledMcpjsonServers": ["j"],
    }
    put(
        tmp_path,
        ".claude.json",
        {"mcpServers": {"u": S}, "projects": {str(project): entry}},
    )
    put(project, ".mcp.json", {"mcpServers": {"j": S}})
    states = {s.name: s.state for s in run(tmp_path).servers}
    assert states == {"u": "disabled in 1 projects", "l": "disabled", "j": "disabled"}


def test_empty_home_is_all_not_found(tmp_path: Path) -> None:
    result = run(tmp_path)
    assert result.servers == () and result.findings == ()
    assert {s.status for s in result.sources} == {"not found"}


@pytest.mark.parametrize(
    "data",
    [
        "{",
        "[]",
        {"projects": []},
        {"projects": {"/x": "y"}},
        {"projects": {"/x": {"disabledMcpServers": 3}}},
        {"mcpServers": []},
        "[" * 100_000,
    ],
)
def test_odd_claude_json_never_crashes(tmp_path: Path, data: object) -> None:
    put(tmp_path, ".claude.json", data)
    run(tmp_path)


def test_broken_json_is_au009_medium(tmp_path: Path) -> None:
    put(tmp_path, ".claude.json", "{")
    (finding,) = run(tmp_path).findings
    assert (finding.rule, finding.severity) == ("AU009", "medium")


@pytest.mark.parametrize("kind", ["fifo", "huge"])
def test_special_project_config_is_au008(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    project = tmp_path / "p"
    put(tmp_path, ".claude.json", {"projects": {str(project): {}}})
    project.mkdir()
    if kind == "fifo":
        os.mkfifo(project / ".mcp.json")
    else:
        monkeypatch.setattr(configured, "MAX_CONFIG_BYTES", 1024)
        (project / ".mcp.json").write_text(" " * 4096)
    assert {f.rule for f in run(tmp_path).findings} == {"AU008"}


def test_plugin_forms_and_disabled_plugin(tmp_path: Path) -> None:
    plugin = tmp_path / "plug"
    put(plugin, ".claude-plugin/plugin.json", {"mcpServers": ["./s.json", {"a": S}]})
    put(
        tmp_path,
        ".claude/plugins/installed_plugins.json",
        {"version": 2, "plugins": {"x@m": [{"installPath": str(plugin)}] * 2}},
    )
    put(tmp_path, ".claude/settings.json", {"enabledPlugins": {"x@m": False}})
    result = run(tmp_path)
    assert [(s.id, s.state) for s in result.servers] == [("plugin:x@m#a", "disabled")]
    assert [f.message for f in result.findings] == ["declares servers in another file"]


def test_servers_of_wrong_type_are_reported(tmp_path: Path) -> None:
    put(tmp_path, ".claude.json", {"mcpServers": ["x"]})
    assert [f.rule for f in run(tmp_path).findings] == ["AU009"]


def test_relative_and_hostile_project_keys_are_skipped(tmp_path: Path) -> None:
    put(tmp_path, ".claude.json", {"projects": {"": {}, "rel": {}, "/a\x00b": {}}})
    run(tmp_path)
