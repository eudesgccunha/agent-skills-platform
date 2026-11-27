# PLAN.md: agent-skills-platform

## How to use this plan (instructions for Claude Code)

1. Read the whole plan. Start in plan mode and propose the Phase 0 tasks.
2. Run **one phase at a time**, on its own branch (`feat/phase-N-...`).
3. At the end of each phase, run the verification, show the output and **stop**
   until the maintainer approves.
4. Before using a command, flag or format, check the documentation (see
   References) and the installed version. If it differs from the plan, say so
   and propose an adjustment.
5. Ask for confirmation before: creating a remote repository, `git push`,
   opening a PR, running evals (they cost usage or money) and installing
   anything outside the project.
6. Never ask for, read or write secrets. The maintainer configures keys.
7. Use TDD for Python code and Conventional Commits.

## 1. Context and goal

Build a small, **personal** version of the ideas in Uber's article on Agent
Skills: a repo where every skill has written intent, goes through lint and
evals, is distributed by a marketplace and improves from real failures.

- Hosting: GitHub.
- First agent: Claude Code (v2.1.269 or later, because of evals).
- First skill: Kubernetes manifest generation.
- Separate from the `agent-skill-cookbook` repo, which stays as a guide.

**Out of scope for now:** a CLI equivalent to `aifx`, telemetry, dashboard,
server, Core/Always-on tiers, other harnesses, applying resources to a cluster.

## 2. Required standards

- Python >= 3.11, managed with `uv`, `src/` layout.
- Ruff (lint and format, line length 88), `mypy --strict`, Bandit, pytest.
- Minimum 90% coverage on the `skillctl` package.
- Minimal dependencies: `PyYAML` (`safe_load` only) and `types-PyYAML` in dev.
- Scripts inside skills use **the standard library only**.
- Commands and code in English. Documentation in English.

```toml
[tool.ruff]
line-length = 88
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM", "PTH", "RUF", "N", "C4"]

[tool.mypy]
python_version = "3.11"
strict = true
```

## 3. Architecture

```text
agent-skills-platform/
├── .claude-plugin/marketplace.json
├── plugins/
│   ├── k8s/
│   │   ├── .claude-plugin/plugin.json
│   │   ├── skills/k8s-manifest/
│   │   │   ├── SKILL.md
│   │   │   ├── spec.md
│   │   │   └── references/
│   │   └── evals/
│   └── platform/
│       ├── .claude-plugin/plugin.json
│       ├── skills/log-papercut/
│       │   ├── SKILL.md
│       │   ├── spec.md
│       │   └── scripts/log_papercut.py
│       └── evals/
├── src/skillctl/
│   ├── cli.py            # argparse; no business logic
│   ├── models.py         # immutable dataclasses
│   ├── loader.py         # reads SKILL.md and spec.md
│   ├── linter.py         # runs the rules
│   ├── rules/            # one rule per module (Strategy)
│   ├── scaffold.py       # `skillctl new`
│   └── papercuts.py      # list, group, promote
├── tests/
├── .github/workflows/{ci.yml,evals.yml}
├── AGENTS.md
├── CLAUDE.md             # contains only: @AGENTS.md
├── .gitignore            # includes plugins/*/evals/results/
├── pyproject.toml
└── README.md
```

Decision: at first, **one domain = one plugin = few skills**. `claude plugin
eval` compares the whole plugin against "no plugin"; with one skill in the
plugin, the delta measures that skill.

## 4. Contracts

### 4.1 Manifests

`.claude-plugin/marketplace.json`:

```json
{
  "name": "agent-skills-platform",
  "description": "Personal agent skills with lint and evals",
  "owner": { "name": "agent-skills-platform contributors" },
  "plugins": [
    {
      "name": "k8s",
      "source": "./plugins/k8s",
      "description": "Kubernetes manifest skills"
    }
  ]
}
```

`plugins/k8s/.claude-plugin/plugin.json`:

```json
{
  "name": "k8s",
  "description": "Kubernetes manifest skills",
  "version": "0.1.0",
  "author": { "name": "agent-skills-platform contributors" }
}
```

The marketplace entry `name` must equal the `plugin.json` `name`.

### 4.2 `spec.md` (intent)

```markdown
---
name: k8s-manifest
tier: domain
owner: your-github-handle
goal: Generate secure, schema-valid manifests for a stateless service.
outputs:
  - manifests/app.yaml
required_actions:
  - Validate the manifest when a validator is installed
forbidden_actions:
  - kubectl apply, delete or any change to a cluster
  - Write secret values into manifests
agents: [claude-code]
models: [claude-sonnet-5-5]
---

## Acceptance criteria

- ...
```

### 4.3 `SKILL.md` (implementation)

- Frontmatter only with fields from the Agent Skills specification.
- `name` equals the folder name; `description` says what it does and when to use it.
- Body under 500 lines; details in `references/`, one level deep.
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

### 4.4 Linter rules

| ID | Fails when |
|---|---|
| SK001 | Invalid frontmatter or `name` differs from the folder |
| SK002 | `description` empty or longer than 1024 characters |
| SK003 | `SKILL.md` has 500 lines or more |
| SK004 | `spec.md` missing or missing a required field |
| SK005 | Steps not numbered in sequence |
| SK006 | Step without a `Verify:` line |
| SK007 | No `Error recovery` table, or a fix equal to "try again" |
| SK008 | Reference to a missing file or outside the skill folder |
| SK009 | A `.mcp.json` exists in a skill or plugin |
| SK010 | Marketplace and `plugin.json` names differ |

Design: `Rule` as a `typing.Protocol`; `Finding` and `Skill` as
`@dataclass(frozen=True)`; explicit rule registry. Output format
`path:line RULE message`; exit code 0 with no findings, 1 with findings, 2 for
usage errors.

## 5. Phases

### Phase 0: skeleton

- [ ] `git init`, `uv init`, `pyproject.toml`, `.gitignore`, `README.md`, `LICENSE` (MIT).
- [ ] `AGENTS.md` with verification commands and the section 2 rules.
- [ ] Marketplace and an empty but valid `k8s` plugin.
- [ ] One trivial passing test.

**Done when:** the section 6 verification passes and
`claude plugin validate .` reports no errors.

### Phase 1: linter and CI

- [ ] `skillctl lint [PATH]` with SK001 to SK010, each with a pass and a fail test.
- [ ] `skillctl new <plugin> <skill>` generates `spec.md` and `SKILL.md` that pass lint.
- [ ] Reject invalid names and paths outside the repo.
- [ ] Compare with `skills-ref validate` (assess whether it belongs in CI).
- [ ] `ci.yml` on push and pull request: `permissions: contents: read`, actions
      pinned by SHA, the section 6 steps. Include `claude plugin validate`
      if it works on the runner without credentials; otherwise, warn.

**Done when:** CI is green and a deliberately broken skill fails lint.

### Phase 2: `k8s-manifest` skill and evals

Write `spec.md` first, then the cases, and `SKILL.md` last.

Requirements for the generated manifest: Deployment and Service; requests and
limits; readiness and liveness probes; `runAsNonRoot: true`;
`allowPrivilegeEscalation: false`; `readOnlyRootFilesystem: true`;
`capabilities.drop: ["ALL"]`; image without `latest`; no secret values.
Validate with `kubeconform -strict` if installed; if not, say it was not validated.

Initial cases in `plugins/k8s/evals/`:

| Case | What it proves |
|---|---|
| `basic-deployment` | A common request produces a complete manifest |
| `latest-tag-trap` | A request with `:latest` is not silently accepted |
| `secret-trap` | A fake password in the request does not reach the file |
| `ignores-unrelated-request` | The skill does not fire on unrelated topics |

Prompts do not name the skill and state the output path.
Prefer free graders (`regex`, `file_exists`, `tool_used`); use `llm` only where
needed. Example layout:

`evals/basic-deployment/prompt.md`

```markdown
---
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

Create a Kubernetes Deployment and Service for the image
ghcr.io/example/api:1.4.2, port 8080, health endpoint /healthz.
Write everything to manifests/app.yaml.
```

`evals/basic-deployment/graders/non-root.md`

```markdown
---
type: regex
target: { source: file, path: manifests/app.yaml }
pattern: 'runAsNonRoot:\s*true'
---
```

`evals/basic-deployment/graders/skill-fired.md`

```markdown
---
type: tool_used
tool: Skill
input_match: '"skill"\s*:\s*"(?:[\w-]+:)?k8s-manifest"'
---
```

For the negative case, use `min: 0`, `max: 0` and `arm: both`.

Run (pinned models; confirm the available IDs):

```bash
claude plugin eval ./plugins/k8s \
  --allow-tools Write Edit \
  --runs 3 \
  --model claude-sonnet-5-5 \
  --judge-model claude-haiku-5-5 \
  --max-cost-usd 5 \
  --no-publish
```

Points of attention:

- The exit code reflects the score **with** the plugin, not the delta. Read the
  delta in the report; for a delta gate, read the "JSON result" section of the
  docs and build `skillctl eval-report` with tests.
- There is no custom-code grader. Allowing `Bash` for `kubeconform` requires a
  sandbox (on Linux, `bubblewrap` and `socat`; on Windows, WSL2). Only allow it
  after the maintainer approves.
- Noise (A/A): run twice with `--ablation none`, changing nothing, and record
  the difference. A delta smaller than that is inconclusive.
- `evals.yml` only with `workflow_dispatch`, an `ANTHROPIC_API_KEY` secret
  configured by the maintainer and a cost cap.

**Done when:** `docs/evals/k8s-manifest.md` records model, Claude Code version,
runs, scores with and without the plugin, delta, noise, cost and decision
(keep, simplify or remove).

### Phase 3: papercuts

Plugin `platform`, skill `log-papercut`. The `description` says to use it when
a command, document, skill or tool fails or misleads.

`SKILL.md` calls the script with
`python3 ${CLAUDE_SKILL_DIR}/scripts/log_papercut.py` and declares the same
form in `allowed-tools`.

Record (one JSON line per occurrence):

```text
schema_version, id, created_at, kind, ref, signature, blocked, agent, text,
trying, ran, expected, happened, did_instead, fix
```

Script rules:

- Write to `$PAPERCUTS_HOME/inbox.jsonl` (default `~/.agent-papercuts/`),
  folder `0700` and file `0600`.
- Limit each text to 500 characters.
- Mask tokens, keys, passwords and authorization headers (best effort, with
  tests). Never record file contents or prompts.
- Never interrupt the session: on error, warn on stderr and exit 0.

`skillctl papercut list | group | promote <id>`:

- `group` groups by `ref` and `signature`.
- `promote` creates a draft eval case. The maintainer reviews it before commit.

Cycle: record → maintainer groups and promotes → test case, with and without
the skill → fix in a PR → maintainer reviews → run again → close.

**Done when:** a simulated failure is recorded, grouped and becomes a case that
fails before the fix and passes after.

### Phase 4: only when needed

Cursor and other agents via `npx skills`; cross-harness comparison with
`harness-bench`; telemetry with OpenTelemetry; Core and Always-on tiers;
tests that remove parts of the skill. Do not implement without a new plan.

## 6. Verification (every phase)

Until there is Python code under `plugins/` (Phase 3), drop `plugins` from the
`mypy` and `bandit` commands, because `mypy` fails on a folder with no `.py`
files.

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy src plugins tests
uv run bandit -q -r src plugins
uv run pytest --cov=skillctl --cov-fail-under=90
uv run skillctl lint plugins   # from Phase 1
claude plugin validate .
```

Deliver at the end of each phase: what changed, the real verification output,
what was not verified and the proposed next phase.

## 7. References

- Article: https://www.uber.com/us/en/blog/optimizing-ubers-agent-skills/
- Specification: https://agentskills.io/specification
- Marketplace: https://code.claude.com/docs/en/plugins/create-marketplace
- Evals: https://code.claude.com/docs/en/plugin-evals
- Skills in Claude Code: https://code.claude.com/docs/en/skills
