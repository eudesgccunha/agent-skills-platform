# Reference

Contracts and rules that used to live in the planning document.

## Layout

```text
agent-skills-platform/
├── .claude-plugin/marketplace.json
├── plugins/
│   ├── k8s/                      # plugin: k8s-manifest skill + evals/
│   ├── platform/                 # plugin: log-papercut skill + script + evals/
│   └── security/                 # plugin: audit-skill + wrapper + evals/
├── src/skillctl/                 # loader, linter, rules/, scaffold, papercuts,
│                                 # telemetry, anatomy, layout, ablation, audit/, cli
├── tests/
├── docs/
├── .github/workflows/{ci.yml,evals.yml}
├── AGENTS.md
├── CLAUDE.md                     # contains only: @AGENTS.md
└── pyproject.toml
```

One domain is one plugin with a few skills. `claude plugin eval` compares the
whole plugin with "no plugin", so with one skill per plugin the delta measures
that skill.

## Manifests

`.claude-plugin/marketplace.json` lists plugins; each plugin has
`.claude-plugin/plugin.json` with `name`, `description`, `version` and
`author`. The marketplace entry `name` must equal the `plugin.json` `name`
(rule SK010).

## `spec.md` (intent)

Frontmatter fields, all required:

| Field | Type |
|---|---|
| `name` | string, equal to the skill folder |
| `tier` | `domain`, `core` or `always-on` (see `tiers.md`) |
| `owner` | string |
| `goal` | string |
| `outputs`, `agents`, `models` | non-empty list of strings |
| `required_actions`, `forbidden_actions` | list of strings |

The body holds `## Acceptance criteria`.

## `SKILL.md` (implementation)

- Frontmatter only with Agent Skills fields: `name`, `description`, `license`,
  `compatibility`, `metadata`, `allowed-tools`.
- `name` equals the folder name; `description` says what the skill does and
  when to use it, at most 1024 characters.
- Body under 500 lines; detail goes in `references/`, one level deep.
- Structure:

```markdown
## Steps

### 1. <one objective>

<concrete command or action>

Verify: <observable check before the next step>

## Error recovery

| Failure | Fix |
|---|---|
| ... | ... |
```

A step heading is `###` with no indentation, one or more spaces or tabs, `N.`,
at least one space or tab, and a title. Steps are numbered 1, 2, 3 and so on.
Lint and ablation read Steps and Error recovery through the same module
(`skillctl.anatomy`). `skillctl ablate` refuses a skill with a step heading that
breaks SK005, also in a dry run (exit code 2). A skill without `## Steps`, or
with no step headings, is not refused: it gets no `no-step-N` variants.

`skillctl new`, `ablate` and `papercut promote` find a plugin the same way
(`skillctl.layout`): the name has 1 to 64 lowercase letters, digits and single
hyphens, the folder has `.claude-plugin/plugin.json`, and no link may lead
outside it. `ablate --run` also refuses a skill folder or `SKILL.md` that is a
symbolic link, because editing the copy could change the original.

A dry run and `--run` use the same plan. `--only` selects variants and rejects
unknown names in both. Above `--max-cost-usd`, a dry run prints a warning and
exits 0, and `--run` refuses. Without `full` in `--only`, `delta` is `n/a`.

## Lint rules

`skillctl lint [PATH]` prints `path:line RULE message` and exits 0 (clean),
1 (findings) or 2 (usage error).

| ID | Fails when |
|---|---|
| SK001 | Invalid frontmatter, unknown field, or `name` differs from the folder |
| SK002 | `description` empty or longer than 1024 characters |
| SK003 | `SKILL.md` has 500 lines or more |
| SK004 | `spec.md` missing or missing a required field |
| SK005 | Steps not numbered in sequence |
| SK006 | A step has no `Verify:` line |
| SK007 | No `Error recovery` table, or a fix equal to "try again" |
| SK008 | Reference to a missing file or outside the skill folder |
| SK009 | A `.mcp.json` exists in a skill or plugin |
| SK010 | Marketplace and `plugin.json` names differ |
| SK011 | Unknown `tier`, or an `always-on` description over 300 characters |
| SK012 | `core` or `always-on` skill without `docs/evals/<skill>.md` |

Design: `Rule` is a `typing.Protocol`; `Finding` and `Skill` are frozen
dataclasses; rules are registered explicitly in `rules/__init__.py`.

## Papercut record

One JSON line per occurrence in `$PAPERCUTS_HOME/inbox.jsonl`:

```text
schema_version, id, created_at, kind, ref, signature, blocked, agent, text,
trying, ran, expected, happened, did_instead, fix
```

The writer is `log_papercut.py` and the reader is `skillctl.papercuts`; a
contract test holds them together. A record without `schema_version` is version
1. A record with another version is still read, and `skillctl papercut` prints a
warning with the count.

See `papercuts.md` for the cycle and the safety rules.

## Evals

Cases live in `plugins/<name>/evals/<case>/` as `prompt.md` plus
`graders/*.md`. Prompts never name the skill. Prefer free graders (`regex`,
`file_exists`, `tool_used`). A `tool_used` grader on `Skill` is only an
indicator in with/without runs. Cases that need `Bash` run in a sandbox; see
`evals/sandbox.md`. Results and decisions are in `docs/evals/`.

```bash
claude plugin eval ./plugins/k8s --allow-tools Write Edit --runs 3 \
  --model claude-sonnet-5-5 --judge-model claude-haiku-5-5 \
  --max-cost-usd 5 --no-publish
```

The exit code reflects the score with the plugin, not the delta; read the delta
in the report. `evals.yml` runs the same manually (`workflow_dispatch`) and
needs the `ANTHROPIC_API_KEY` repository secret.

## Other documents

| File | Topic |
|---|---|
| `tiers.md` | Skill tiers and promotion checklist |
| `papercuts.md` | Failure capture cycle |
| `telemetry.md` | Local skill usage telemetry |
| `audit.md` | Scanning third-party skills, MCP servers and configured servers (rules AU001 to AU012) |
| `agents.md` | Installing in other agents with `npx skills` |
| `harness-bench.md` | Handoff to the harness-bench project |
| `skills-ref-comparison.md` | Why `skills-ref` is not in CI |
| `evals/` | Eval results and sandbox setup |
| `how-it-works.html` | Illustrated overview |
