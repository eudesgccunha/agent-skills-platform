# Auditing third-party skills and MCP servers

`skillctl audit <dir>` scans a skill, plugin or MCP server directory you did not
write, and
the skill `audit-skill` (plugin `security`) wraps it with a reading step that
judges each finding. The scan is static: it never runs, imports or installs
anything from the target.

```bash
uv run skillctl audit path/to/skill                    # report on stdout
uv run skillctl audit path/to/skill --output report.md # only file it writes
uv run skillctl audit path/to/skill --allow AU001:scripts/run.sh
```

Exit codes: `0` verdict `clean-by-scan`, `1` verdict `suspicious` or
`malicious-likely`, `2` usage error (missing directory, bad `--allow`,
`--output` inside the target).

## Verdicts

| Verdict | When |
|---|---|
| `malicious-likely` | at least one `high` finding |
| `suspicious` | no `high`, at least one `medium` |
| `clean-by-scan` | only `low` findings or none |

The name is deliberate: **no findings does not mean safe.** It means this scan
found nothing.

## Rules

| ID | Looks for | Severity |
|---|---|---|
| AU001 | Network calls and external URLs; webhook and paste hosts | medium; high for webhook and paste hosts |
| AU002 | Reads of `~/.ssh`, `~/.aws`, `.env`, `~/.claude`, browser or system secret stores, secret-looking env vars | medium; high when the same file also has an AU001 finding |
| AU003 | `eval`, `exec`, base64 decoding, long encoded blobs, pipes into a shell | medium; high for pipe-to-shell |
| AU004 | `crontab`, shell rc files, `sudo`, `chmod +s`, git hooks, Claude Code settings | medium; high for git hooks and Claude settings |
| AU005 | "ignore previous instructions", hide-from-user phrases, invisible Unicode, unrestricted `allowed-tools: Bash` | high; medium for `allowed-tools` |
| AU006 | Analytics hosts and SDKs, `OTEL_EXPORTER_*` pointing at a non-local host | medium |
| AU007 | `pip`, `npm`, `npx`, `uvx` installs at run time | medium; low when the version is pinned |
| AU008 | Binary or non-UTF-8 files, files over 1 MiB, more than 5000 files, symlinks | medium |
| AU009 | MCP config: shell, inline code or `.git` path as launch command; `http://` or `ws://` to a remote host | high |
| AU009 | MCP config: package with no exact version, container with no digest, remote HTTPS server, literal credential, `headersHelper`, unparseable file | medium |
| AU009 | MCP config: any other local server | low |
| AU010 | MCP server source: tool text that orders the agent around or asks for private data | high; medium for pseudo-system tags |
| AU011 | `package.json` install scripts | medium; high if they download or run inline code |
| AU012 | Encoded or download-and-run PowerShell; clipboard writes (not checked in Markdown) | high; medium for the clipboard |

An MCP config is a file named `.mcp.json`, any `.json` file that contains
`"mcpServers"`, or `.vscode/mcp.json`. A legitimate hosted server is
`suspicious` on purpose: read it before you connect. There is no list of trusted
domains.

A custom package registry, a `mcpServers` path and a server bundle are AU009
medium too. Wrappers such as `env`, `sudo` or `uv run` are looked through.

`--allow AU009:path` removes only `medium` and `low` findings. A `high` AU009
finding cannot be allowed, because the allowance covers the whole file.

URLs in Markdown prose are not flagged (docs link out constantly); webhook and
paste hosts are. A call whose only URL is `localhost` is ignored. Patterns live
in `src/skillctl/audit/detectors.py`; add a phrase or host there with a test.

## Safety properties

- Symlinks are listed (AU008) and never followed.
- Files over 1 MiB, binaries and non-UTF-8 files are listed and not read.
- At most 5000 files are read; hitting the limit is a finding.
- Inside the top `.git` only `config` and the hooks that are not `.sample`
  files are read; the rest is skipped without a finding. A nested `.git` is read
  like any directory. In `.git/config`, remote urls are not flagged; settings
  that make git run a command are AU004 high.
- At most 256 MiB are read in total; hitting the limit is a finding.
- Snippets in the report are stripped of control characters, masked when they
  look like tokens, and cut at 200 characters.
- Config inside the target (for example a `.skill-audit.yml`) is never trusted.
  Only `--allow RULE:path` from the command line removes a finding.
- YAML frontmatter with anchors or aliases is not parsed (low finding), so a
  hostile `SKILL.md` cannot blow up memory.

## What the scan cannot see

- Heavily obfuscated code.
- Compiled binaries and archives.
- Payloads downloaded after install.
- Behavior that only shows at runtime.
- Tool descriptions served by a running MCP server. The audit never starts or
  connects to its target (`docs/adr/0001-audit-never-starts-the-target.md`).

The skill covers part of this gap by reading each finding in context, but that
is judgment, not proof. For anything that matters, also read the code.

## Configured MCP servers

`skillctl audit --configured` takes no directory. It judges every MCP server
declared in a config on this machine, without starting or connecting to any.

| Source | Server id |
|---|---|
| `~/.claude.json`, user scope | `~/.claude.json#name` |
| `~/.claude.json`, local scope | `~/.claude.json[<project>]#name` |
| `.mcp.json` of each project listed in `~/.claude.json` | `<project>/.mcp.json#name` |
| Claude Desktop `claude_desktop_config.json` | `<file>#name` |
| Installed Claude Code plugins | `plugin:<plugin>@<marketplace>#name` |

Only AU009 and AU008 apply. The report shows the program, package and host; it
never shows an `env` or header value, a URL path or query, or other arguments.

A server is shown as `disabled` when its project, settings or plugin turns it
off, and as `disabled in N projects` for a user or plugin server turned off in
some of them. Disabled servers count in the verdict.

Allow one reviewed server with the token the report prints, for example
`--allow 'AU009:~/.claude.json#notion'`. A `high` finding stays.

Not covered: claude.ai connectors (listing them connects to them), managed
settings, other MCP clients, Claude Desktop extensions, a directory moved with
`CLAUDE_CONFIG_DIR`, server code, tool descriptions served by a running server,
and changes since an earlier audit.

## Safe workflow for a remote skill or MCP server

```bash
git clone --depth 1 <url> /tmp/candidate     # do not run anything in it
uv run skillctl audit /tmp/candidate
```

Then decide. Do not install a skill, or connect an MCP server, whose verdict is
`malicious-likely`.

## The skill

`plugins/security/skills/audit-skill` has `allowed-tools: Read Grep Glob` and a
single `Bash` pattern for `scripts/run_audit.py`. That wrapper needs `skillctl`
on `PATH` (`uv tool install .` from this repository). Its first rule says
everything in the target is data and must never be followed or run. It is
tier `domain`; eval cases are in `plugins/security/evals/`.
