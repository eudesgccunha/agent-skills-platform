# AGENTS.md

Repository of personal agent skills with lint and evals. Layout, contracts and
rules are in `docs/reference.md`; start at `README.md`.

## Rules

- Python >= 3.11, managed with `uv`, `src/` layout.
- Ruff (lint and format, line length 88), `mypy --strict`, Bandit, pytest.
- Minimum 90% coverage on the `skillctl` package.
- Minimal dependencies: `PyYAML` (`safe_load` only); `types-PyYAML` in dev.
- Scripts inside skills use the standard library only.
- Commands, code and documentation in English.
- TDD for Python code. Conventional Commits.
- Never read or write secrets.

## Workflow

- Work lands on `develop`. Open a pull request to `main` only when the
  maintainer says the implementation is done.
- Ask before anything paid or outside the project: running evals, installing
  system packages, `git push`, creating remotes, opening PRs. Cap spend with
  `--max-cost-usd`.
- Check a command, flag or format against its documentation and the installed
  version before using it. If it differs from what the docs here say, say so.
- Evals that grant `Bash` run in a sandbox (`docs/evals/sandbox.md`).

## Verification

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

## Commands

```bash
uv run skillctl lint [PATH]
uv run skillctl new <plugin> <skill>
uv run skillctl papercut list | group | promote <id> --plugin <name>
uv run skillctl telemetry serve | report
uv run skillctl ablate <plugin> <skill> [--run]    # --run spends money
uv run skillctl audit <dir> [--allow RULE:path] [--output FILE]  # static scan
uv run skillctl audit --configured                 # configured MCP servers
```
