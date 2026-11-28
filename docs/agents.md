# Using the skills in other agents

The skills in `plugins/*/skills/*/` are plain Agent Skills folders, so generic
installers can copy them. This was checked on 2026-11-27 with the `skills` CLI
(`npx skills@1.9.1`, package `skills`, Node 24) against a temporary project.
Nothing was run in Cursor itself: only the install paths were checked.

## Install

```bash
npx skills@1.9.1 add <path-or-owner/repo> --list                 # what is available
npx skills@1.9.1 add <path-or-owner/repo> -a cursor -a claude-code -s k8s-manifest --copy -y
```

- The CLI found both skills in this layout without any extra config file.
- `--all` means all skills **and all agents** (79 at the time). Use `-a` and
  `-s` to limit it.
- Project scope is the default. Pass `-g` for a global install.
- It writes a `skills-lock.json` with a hash of each installed skill.
- Pin the version (`skills@1.9.1`) so a new release cannot change behavior.

## Where files land (project scope)

| Agent | Folder | Checked |
|---|---|---|
| Claude Code | `.claude/skills/<name>/` | files copied, with `references/` and `scripts/` |
| Cursor, Codex and other "universal" agents | `.agents/skills/<name>/` | files copied, with `references/` and `scripts/` |

## What works and what does not

| Skill | Claude Code | Other agents |
|---|---|---|
| `k8s-manifest` | Yes (evals in `docs/evals/k8s-manifest.md`) | The folder is self-contained and uses no Claude Code feature. Not run in another agent. |
| `log-papercut` | Yes, but it fires unreliably (`docs/evals/log-papercut.md`) | Do not rely on it: it uses `${CLAUDE_SKILL_DIR}` and `allowed-tools`, which are Claude Code features. The script path would not resolve. |

- Plugin manifests (`plugin.json`, `marketplace.json`) are Claude Code only.
  The installer reads the skill folders, not the plugin.
- Evals (`claude plugin eval`) run on Claude Code only. Comparing agents on the
  same task is the job of harness-bench; see `docs/harness-bench.md`.

## The `audit-skill` skill

`plugins/security/skills/audit-skill` calls `skillctl audit` through a wrapper,
so `skillctl` must be on `PATH` (`uv tool install .` from this repository).
Like `log-papercut`, it relies on `${CLAUDE_SKILL_DIR}` and `allowed-tools`,
which are Claude Code features. In other agents run `skillctl audit <dir>`
directly. See `docs/audit.md`.
