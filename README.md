# agent-skills-platform

A small, personal take on the ideas in Uber's article on Agent Skills: every
skill has written intent (`spec.md`), goes through lint and evals, ships
through a Claude Code marketplace and improves from real failures.

## What is here

| Piece | What it does |
|---|---|
| `plugins/k8s` | Skill `k8s-manifest`: secure Deployment and Service manifests, with eval cases |
| `plugins/platform` | Skill `log-papercut`: records failures to a private local inbox |
| `skillctl lint` | Rules SK001 to SK012 for skills, specs, references, manifests and tiers |
| `skillctl new` | Scaffolds a skill that already passes lint |
| `skillctl papercut` | Lists, groups and promotes recorded failures to draft eval cases |
| `skillctl telemetry` | Local receiver and report for skill usage and cost |
| `skillctl audit` | Static scan of a third-party skill, plugin or MCP server for theft, exfiltration, hidden telemetry, prompt injection and hostile MCP config |
| `plugins/security` | Skill `audit-skill`: runs the scan and judges each finding |
| `skillctl ablate` | Measures what each part of a skill is worth by removing it |

Illustrated overview: `docs/how-it-works.html`. Contracts and rules:
`docs/reference.md`.

## Install the plugins

```text
/plugin marketplace add eudesgccunha/agent-skills-platform
/plugin install k8s@agent-skills-platform
/plugin install platform@agent-skills-platform
```

For other agents (Cursor, Codex, ...) see `docs/agents.md`. The `k8s-manifest`
skill is self-contained; `log-papercut` is Claude Code only.

## Develop

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy src plugins tests
uv run bandit -q -r src plugins
uv run pytest --cov=skillctl --cov-fail-under=90
uv run skillctl lint plugins
claude plugin validate .
```

## Use

```bash
uv run skillctl lint [PATH]            # exit 0 clean, 1 findings, 2 usage error
uv run skillctl new <plugin> <skill>
uv run skillctl papercut group
uv run skillctl papercut promote <id> --plugin <name>
uv run skillctl telemetry serve --port 14318 --out events.jsonl
uv run skillctl telemetry report --file events.jsonl
uv run skillctl audit path/to/third-party-dir    # static scan, never runs it
uv run skillctl audit --configured               # your configured MCP servers
uv run skillctl ablate k8s k8s-manifest          # dry run; --run spends money
```

## Results so far

With the plugin, `k8s-manifest` scores 1.00 on all six eval cases; without it
the cases score between 0.22 and 1.00 (mean delta +0.41). `log-papercut` does not
trigger reliably, so it stays at tier `domain`. Details: `docs/evals/`, `CONTRIBUTING.md`, `SECURITY.md`.

## Ablation

Removing parts of `k8s-manifest` one at a time showed that only the image-tag
check (step 2) moved the score beyond noise. Details and limits:
`docs/ablation/k8s-manifest.md`.

## Documentation

`docs/reference.md` (index at the end), `docs/tiers.md`, `docs/papercuts.md`,
`docs/telemetry.md`, `docs/audit.md`, `docs/agents.md`, `docs/harness-bench.md`,
`docs/evals/`, `CONTRIBUTING.md`, `SECURITY.md`.

## Contributing and security

See `CONTRIBUTING.md` and `SECURITY.md`. Evals and ablation runs cost money;
always pass `--max-cost-usd`.

## License

MIT.
