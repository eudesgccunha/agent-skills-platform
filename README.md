# agent-skills-platform

A small, personal take on the ideas in Uber's article on Agent Skills: every
skill has written intent (`spec.md`), goes through lint and evals, ships through
a Claude Code marketplace and improves from real failures.

Status: Phase 3 (papercuts). See `PLAN.md` for the phases.

## Development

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

## Usage

```bash
uv run skillctl lint [PATH]            # check skills against SK001-SK010
uv run skillctl new <plugin> <skill>   # scaffold a skill that passes lint
uv run skillctl papercut list          # recorded failures
uv run skillctl papercut group         # grouped by ref and signature
uv run skillctl papercut promote <id> --plugin <name>   # draft eval case
```

`papercut promote` writes a draft eval case to `plugins/<name>/evals-drafts/`
for review. The `log-papercut` skill (plugin `platform`) records failures to
`$PAPERCUTS_HOME/inbox.jsonl` (default `~/.agent-papercuts/`).

`lint` prints `path:line RULE message` and exits 0 (clean), 1 (findings) or
2 (usage error).

## License

MIT.
