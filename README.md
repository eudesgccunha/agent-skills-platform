# agent-skills-platform

A small, personal take on the ideas in Uber's article on Agent Skills: every
skill has written intent (`spec.md`), goes through lint and evals, ships through
a Claude Code marketplace and improves from real failures.

Status: Phase 0 (skeleton). See `PLAN.md` for the phases.

## Development

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run bandit -q -r src
uv run pytest --cov=skillctl --cov-fail-under=90
claude plugin validate .
```

## License

MIT.
