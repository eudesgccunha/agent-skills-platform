# Contributing

Thanks for your interest. This project is small; keep changes focused.

## Setup

```bash
uv sync --all-groups
```

Python >= 3.11 and [`uv`](https://docs.astral.sh/uv/) are required.

## Before you open a pull request

Run the full check and make sure it passes:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src plugins tests
uv run bandit -q -r src plugins
uv run pytest --cov=skillctl --cov-fail-under=90
uv run skillctl lint plugins
claude plugin validate .
```

## Conventions

- Test first for Python code. Coverage on `skillctl` must stay >= 90%.
- Conventional Commits (`feat:`, `fix:`, `docs:`, ...).
- Code, commands and docs in English.
- Dependencies: `PyYAML` only (`safe_load` only). Scripts inside skills use the
  standard library only.
- New skills: `uv run skillctl new <plugin> <skill>`, then fill `spec.md`.
  Every skill needs a `spec.md` and eval cases under `plugins/<plugin>/evals/`.
- Rules and contracts live in `docs/reference.md`. Update docs with the code.

## Evals cost money

`claude plugin eval` and `skillctl ablate --run` spend API usage. Always pass
`--max-cost-usd`. Evals that grant `Bash` must run in the sandbox described in
`docs/evals/sandbox.md`. Do not claim a score you did not run; say how many
runs and which model.

## Secrets and privacy

Never commit keys, tokens or personal data. Papercut and telemetry records must
not contain prompt text or file contents.

## Pull requests

Target `develop`. Describe what changed, why, and what you ran to check it.
