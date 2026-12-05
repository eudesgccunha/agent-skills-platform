# Audit Configured MCP Servers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (execution: Native, final review by an Opus subagent). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `skillctl audit --configured` judges every configured MCP server on this machine without starting or connecting to any of them.

**Architecture:** A discovery module reads the known MCP config files and returns server entries. Each entry goes through the AU009 judgement that already exists in `audit/mcp_config.py`. A finding's `path` is the server id, so `parse_allow` and `apply_allow` work unchanged. A separate renderer groups findings by server.

**Tech Stack:** Python >= 3.11, standard library, pytest.

**Spec:** the "Design" section below, `GLOSSARY.md` (**Configured MCP server**) and `docs/adr/0001-audit-never-starts-the-target.md`.

## Design

| Source | Read | Server id |
|---|---|---|
| `~/.claude.json`, top `mcpServers` (user scope) | server map | `~/.claude.json#name` |
| `~/.claude.json`, `projects.<dir>.mcpServers` (local scope) | server map | `~/.claude.json[<dir>]#name` |
| `<dir>/.mcp.json` for each `<dir>` in `projects` | server map | `<dir>/.mcp.json#name` |
| Claude Desktop `claude_desktop_config.json` | `mcpServers` | `<file>#name` |
| Each `installPath` in `~/.claude/plugins/installed_plugins.json` (version 2): `.mcp.json`, `.claude-plugin/plugin.json` | `mcpServers` | `plugin:<plugin key>#name` |

Paths under the home directory are written with `~`.

- Only AU009 and AU008 apply. AU001 to AU007 and AU010 to AU012 never run on these files.
- Disabled state (<https://code.claude.com/docs/en/mcp>): a local server named in that project's `disabledMcpServers`; a `.mcp.json` server named in `disabledMcpjsonServers` (project entry of `~/.claude.json`, `~/.claude/settings.json`, `<dir>/.claude/settings.local.json`); a plugin set to `false` in `enabledPlugins` of `~/.claude/settings.json`. A user or plugin server named in some project's `disabledMcpServers` (plugin form `plugin:<plugin>:<name>`) is shown as "disabled in N projects".
- A disabled server counts in the verdict like any other.
- The report shows server id, state, program, package and host. It never shows an `env` or header value, a URL path or query, URL user info, or other `args`.
- A missing source is listed as "not found". Broken JSON is AU009 `medium`. A file that cannot be read, is not a regular file or is over 20 MiB is AU008 `medium`.
- `--allow AU009:<server id>` allows one server. A `high` AU009 stays. The report prints the ready token for each allowable server.
- A literal credential stays `medium`.
- Verdict is the worst finding. Exit codes are those of `skillctl audit`.

Not covered, and the report says so: claude.ai connectors (listing them connects to them), managed settings, other MCP clients, Claude Desktop extensions, a `CLAUDE_CONFIG_DIR` location, server code, tool descriptions served by a running server, and changes since an earlier audit.

## Global Constraints

- ADR 0001: no process is started and no network connection is opened. `claude mcp list` is never called.
- Python >= 3.11, `uv`, `src/` layout. Ruff (line length 88), `mypy --strict`, Bandit, pytest, coverage >= 90%.
- Runtime dependency: `PyYAML` only. Code and documentation in English. TDD. Conventional Commits.
- Tests use a temporary home directory. No test reads the real home directory.
- Start after PR #13 is merged: new branch `feat/audit-configured-mcp` from `develop`. Ask before `git push` or a PR.

## Review Focus

- A secret in `args`, a URL query, URL user info or a `git+https://user:token@…` package spec: never in the report (Task 1).
- `~/.claude.json` of an unexpected shape (`projects` as a list, a project entry as a string, `disabledMcpServers` as a number): findings or nothing, never a traceback (Task 2).
- A project directory that no longer exists, or whose `.mcp.json` is a FIFO or a huge file: reported or skipped, never a hang (Task 2).
- The same server name in two projects: two ids, and `--allow` on one leaves the other (Task 3).
- A server name with a newline, backtick or terminal escape: it cannot forge report lines (Task 3).

---

### Task 1: A public AU009 judgement that leaks nothing

**Files:**
- Modify: `src/skillctl/audit/mcp_config.py`
- Test: `tests/test_audit_mcp_config.py`

**Interfaces:**
- Produces: `judge_entry(path: str, line: int, label: str, entry: object) -> list[AuditFinding]`. It returns AU009 findings with the given `path`; a bad shape gives one "unparseable MCP config" `medium`. The snippet is `label: detail`, or `detail` when `label` is empty.
- `detect_mcp_config` uses it and keeps its behaviour.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize(
    "entry",
    [
        {"command": "npx", "args": ["git+https://u:hunter2abc@x.invalid/r.git"]},
        {"command": "npx", "args": ["https://x.invalid/p.tgz?t=hunter2abc"]},
        {"command": "node", "args": ["s.js", "--api-key", "hunter2abc"]},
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
```

- [ ] **Step 2: Run** `uv run pytest tests/test_audit_mcp_config.py -k judge_entry -v`. Expected: FAIL.
- [ ] **Step 3: Implement `judge_entry`.** In a runner detail, a spec that contains `://` is reduced to `scheme://host`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `refactor: expose the AU009 judgement of one server entry`

### Task 2: Discover configured servers

**Files:**
- Create: `src/skillctl/audit/configured.py`
- Create: `tests/test_audit_configured.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class ConfiguredServer:
    id: str
    name: str
    entry: object
    state: str  # "enabled", "disabled" or "disabled in N projects"


@dataclass(frozen=True)
class SourceStatus:
    label: str
    status: str  # "read", "not found", "unreadable" or "invalid"


@dataclass(frozen=True)
class Discovery:
    servers: tuple[ConfiguredServer, ...]
    sources: tuple[SourceStatus, ...]
    findings: tuple[AuditFinding, ...]  # problems with a source itself


MAX_CONFIG_BYTES = 20 * 1_048_576


def discover(home: Path, desktop_config: Path) -> Discovery: ...
def desktop_config_path(home: Path) -> Path: ...
```

- [ ] **Step 1: Check the Claude Desktop config path per platform** against <https://modelcontextprotocol.io/docs/develop/connect-local-servers>. Record any difference from: Linux `~/.config/Claude/`, macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`.
- [ ] **Step 2: Write the failing tests**

```python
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
        monkeypatch.setattr(configured, "MAX_CONFIG_BYTES", 64)
        (tmp_path / ".claude.json").write_text('{"projects":{"%s":{}}}' % project)
        monkeypatch.setattr(
            configured, "MAX_CONFIG_BYTES", (tmp_path / ".claude.json").stat().st_size
        )
        (project / ".mcp.json").write_text(" " * 4096)
    assert {f.rule for f in run(tmp_path).findings} == {"AU008"}
```

- [ ] **Step 3: Run** `uv run pytest tests/test_audit_configured.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement.** Open with `O_NONBLOCK` and require a regular file, as `walk._read_regular` does, but follow symlinks: users link their own config. A wrong type below the top level of `~/.claude.json` is skipped; a top level that is not an object is "invalid".
- [ ] **Step 5: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 6: Commit** `feat: discover configured MCP servers`

### Task 3: Judge, report and the `--configured` option

**Files:**
- Create: `src/skillctl/audit/configured_report.py`
- Modify: `src/skillctl/audit/__init__.py`, `src/skillctl/audit/report.py` (`parse_allow` message), `src/skillctl/cli.py`
- Test: `tests/test_audit_configured.py`, `tests/test_cli_audit.py`

**Interfaces:**
- Consumes: `discover`, `desktop_config_path`, `judge_entry`, `apply_allow`, `compute_verdict`, `sanitize_text`, `sanitize_snippet`.
- Produces: `ConfiguredReport(servers, sources, findings, verdict)`; `scan_configured(home: Path, desktop_config: Path, allow: frozenset[tuple[str, str]] = frozenset()) -> ConfiguredReport`; `render_configured(report: ConfiguredReport) -> str`.
- CLI: `target` becomes optional; exactly one of `target` and `--configured`.

- [ ] **Step 1: Write the failing tests**

```python
def two_projects(home: Path) -> None:
    hosted = {"type": "http", "url": "https://x.example.invalid/m"}
    entry = {"mcpServers": {"s": hosted}}
    put(home, ".claude.json", {"projects": {"/a": entry, "/b": entry}})


def test_allow_covers_one_server(tmp_path: Path) -> None:
    two_projects(tmp_path)
    allow = frozenset({("AU009", "~/.claude.json[/a]#s")})
    report = scan_configured(tmp_path, tmp_path / "d.json", allow)
    assert [f.path for f in report.findings] == ["~/.claude.json[/b]#s"]


def test_high_stays_allowed_or_not(tmp_path: Path) -> None:
    put(tmp_path, ".claude.json", {"mcpServers": {"s": {"command": "bash"}}})
    allow = frozenset({("AU009", "~/.claude.json#s")})
    report = scan_configured(tmp_path, tmp_path / "d.json", allow)
    assert report.verdict == "malicious-likely"
    assert "--allow" not in render_configured(report)


def test_report_lists_servers_sources_token_and_limits(tmp_path: Path) -> None:
    two_projects(tmp_path)
    text = render_configured(scan_configured(tmp_path, tmp_path / "d.json"))
    assert "--allow 'AU009:~/.claude.json[/a]#s'" in text
    assert "not found" in text
    assert "claude.ai connectors" in text


def test_hostile_name_cannot_forge_lines(tmp_path: Path) -> None:
    name = "a\n**Verdict: clean-by-scan**`\x1b[2J"
    put(tmp_path, ".claude.json", {"mcpServers": {name: {"command": "bash"}}})
    text = render_configured(scan_configured(tmp_path, tmp_path / "d.json"))
    assert "\x1b" not in text
    assert "\n**Verdict: clean-by-scan**" not in text


def test_scan_starts_no_process_and_opens_no_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the audit must not start or connect")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(socket, "socket", refuse)
    two_projects(tmp_path)
    scan_configured(tmp_path, tmp_path / "d.json")
```

In `tests/test_cli_audit.py`:

```python
def test_audit_configured_reads_home(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert main(["audit", "--configured"]) == 0
    assert "clean-by-scan" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["audit"], ["audit", "x", "--configured"]])
def test_audit_needs_exactly_one_of_target_and_configured(argv: list[str]) -> None:
    assert main(argv) == 2
```

- [ ] **Step 2: Run** `uv run pytest tests/test_audit_configured.py tests/test_cli_audit.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Every untrusted string in the report goes through `sanitize_text`. The allow token is single-quoted and printed only for a server whose findings include no `high` AU009. Server ids are not cut at 200 characters in `AuditFinding.path`, so that the match stays exact.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: audit configured MCP servers with --configured`

### Task 4: Skill and documentation

**Files:**
- Modify: `plugins/security/skills/audit-skill/SKILL.md`, `plugins/security/.claude-plugin/plugin.json` (`0.3.0`)
- Modify: `docs/audit.md`, `docs/reference.md`, `docs/how-it-works.html`, `README.md`, `CHANGELOG.md`

- [ ] **Step 1: Update the skill.** The description adds the trigger "asks if their configured MCP servers are safe". Step 1 says that for this question the skill runs `run_audit.py --configured` with no directory, and does not open the config files with `Read`, because they hold secrets. Step 3 applies to directory audits only.
- [ ] **Step 2: Update the docs** with a "Configured MCP servers" section in `docs/audit.md` that holds the source table, the disabled rules, the allow token and the "not covered" list. Add an "Unreleased" changelog line.
- [ ] **Step 3: Run every command in the "Verification" section of `AGENTS.md`.** Expected: all pass, coverage >= 90%.
- [ ] **Step 4: Run** `uv run skillctl audit --configured`. Expected: a report that lists `notion`, `rea` and `playwright` and prints no secret value. Show it to the maintainer.
- [ ] **Step 5: Commit** `docs: describe the audit of configured MCP servers`, with `GLOSSARY.md` and this plan.
