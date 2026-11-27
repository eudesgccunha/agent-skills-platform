# AGENTS.md

Repository of personal agent skills with lint and evals. Full plan in `PLAN.md`.

## Rules

- Python >= 3.11, managed with `uv`, `src/` layout.
- Ruff (lint and format, line length 88), `mypy --strict`, Bandit, pytest.
- Minimum 90% coverage on the `skillctl` package.
- Minimal dependencies: `PyYAML` (`safe_load` only); `types-PyYAML` in dev.
- Scripts inside skills use the standard library only.
- Commands, code and documentation in English.
- TDD for Python code. Conventional Commits.
- Never read or write secrets.

## Verification

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run bandit -q -r src
uv run pytest --cov=skillctl --cov-fail-under=90
claude plugin validate .
```

Note: `plugins` stays out of `mypy` and `bandit` until Python code exists there
(Phase 3), because `mypy` fails on a folder with no `.py` files.
From Phase 1 on, also run `uv run skillctl lint plugins`.
