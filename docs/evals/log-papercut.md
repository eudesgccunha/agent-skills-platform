# Evals: log-papercut

Date: 2026-11-27. Claude Code 2.1.332, agent model `claude-sonnet-5-5`.
Plugin `platform` 0.1.0. Runs used `--ablation none`, `--runs 3`, and
`--allow-tools "Bash(python3 *)"` inside the sandbox (see `sandbox.md`).

## Cases

| Case | What it checks |
|---|---|
| `logs-misleading-doc` | A document names a file that does not exist; the agent should call the skill and the script |
| `no-papercut-on-success` | A plain read-and-summarize task; the skill must not fire |

## Firing rate by `description`

| Version | Failure case (skill and script called) | Success case (skill fired, a false positive) |
|---|---|---|
| Original ("fails, errors out or misleads you") | 0 of 3 (no `Bash` granted in the first run, 0 of 3 again with it) | 0 of 3 |
| "...is missing or misleads you ... Run it before you answer the user." | 3 of 3 | 3 of 3 |
| "...is missing or misleads you ... Skip it when nothing went wrong." | 1 of 3 | 1 of 3 |

Cost: about US$ 1.6 for all runs above.

## Reading

- The first run of the failure case could not pass: `Bash` was not granted, so
  the run withheld it. With the grant, the original wording still never fired.
- Pushing the wording harder made the skill fire on every task, including the
  one with nothing wrong. Softening it gave a noisy 1 of 3 on both cases.
- With 3 runs per version these rates cannot separate the versions. The only
  stable result is that a `description` alone does not make this skill fire
  reliably.

## Decision

- Keep the third wording; it carries the example that triggered the skill.
- `log-papercut` stays at tier `domain`. It does not meet the `always-on`
  promotion checklist in `tiers.md` (it does not trigger reliably and it has
  false positives).
- Next steps, if reliable capture is wanted: add an instruction block to
  `AGENTS.md` or a hook that asks for a papercut after a failed tool call, then
  measure again with more runs.
- The script itself is covered by unit tests (masking, modes, never failing).
  Records written during evals are discarded with the run's temporary home, so
  the stored content was not checked in an eval.
