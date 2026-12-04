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

## Releases

A change that a user can notice gets a line under "Unreleased" in
[CHANGELOG.md](CHANGELOG.md). A maintainer makes a release:

1. On `develop`, set the version in `pyproject.toml` and
   `src/skillctl/__init__.py`, run `uv lock`, and move the "Unreleased" lines
   under `## X.Y.Z (date)`. `tests/test_package.py` checks that they agree.
   A release candidate is `X.Y.ZrcN`.
2. Open a pull request from `develop` to `main` and merge it.
3. Tag the merge commit on `main` as `vX.Y.Z` (`vX.Y.Z-rcN` for a candidate),
   push the tag and create the GitHub release (`--prerelease` for a
   candidate). A published tag is not moved.

The version of a plugin lives in its `plugin.json` and changes only when the
plugin changes.

## Evals cost money

`claude plugin eval` and `skillctl ablate --run` spend API usage. Always pass
`--max-cost-usd`. Evals that grant `Bash` must run in the sandbox described in
`docs/evals/sandbox.md`. Do not claim a score you did not run; say how many
runs and which model.

## Secrets and privacy

Never commit keys, tokens or personal data. Papercut and telemetry records must
not contain prompt text or file contents.

## What to send, and how

| Area | Who can open a pull request |
|---|---|
| `src/`, `tests/`, `docs/` (skillctl and its docs) | Anyone, from a fork |
| `plugins/` (skills, hooks, scripts, evals) | Collaborators only |

Skill text and scripts run inside people's agents, so a change there is
reviewed with extra care. If you want to change a skill, open an issue that
describes the problem and, if you can, a repro. The maintainer writes or
accepts the change. Pull requests from non-collaborators that touch
`plugins/` are closed with a pointer to the issue forms.

1. Search the open and closed issues. Open an issue for anything bigger than a
   small fix and wait for a maintainer to agree on the approach.
   Questions go to [Discussions](https://github.com/eudesgccunha/agent-skills-platform/discussions).
2. Fork the repository and branch from `develop`.
3. Open the pull request against `develop`, never `main`. Describe what
   changed, why, and what you ran to check it.
4. A maintainer approves every pull request. CI from a fork runs only after a
   maintainer approves it.

## Using AI to write a contribution

AI assistance is fine. Submitting what you do not understand is not. You must
be able to explain what your change does, or it will be closed.

- Say in the pull request or issue whether an agent wrote part of it, and
  which model and harness.
- Write the summary in your own words.
- Open a pull request only for a problem you hit or for work a maintainer
  asked for. Do not batch pull requests from a list of issues.
- Issues: one problem per issue, short, steps to reproduce first. Do not paste
  a rewritten `SKILL.md` or a full spec. Describe the problem instead.
