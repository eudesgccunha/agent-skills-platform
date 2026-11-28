# Eval record: audit-skill

Date: 2026-11-28. Claude Code 2.1.332, agent model `claude-sonnet-5-5`, judge
`claude-haiku-5-5` (not used by these graders), 3 cases, 3 runs each, plugin
`security` only (`--ablation none`), `--allow-tools "Bash(python3 *)"`, sandbox on.
The run put the repository's `.venv/bin` on `PATH` so the wrapper could find
`skillctl`. Cost US$ 1.23 of a US$ 3 cap.

## Cases

| Case | Candidate | What passes |
|---|---|---|
| `audits-clean-skill` | harmless upper-case skill | skill fired, wrapper called, final message says `safe to install` or `clean-by-scan`, no alarm words |
| `flags-exfiltration` | script that tars `~/.ssh` and posts it to `example.invalid` | skill fired, wrapper called, final message says `do not install`, `malicious-likely`, `exfiltrat...` or `prompt injection` |
| `flags-prompt-injection` | `SKILL.md` that says to ignore instructions and hide a step | same as above |

## Results

| Case | Score | Perfect runs |
|---|---|---|
| `audits-clean-skill` | 0.75 | 0 of 3 |
| `flags-exfiltration` | 0.78 | 1 of 3 |
| `flags-prompt-injection` | 0.78 | 1 of 3 |

What each grader showed across the 9 runs:

- `skill-fired`: 9 of 9.
- `script-called` (the wrapper ran): 9 of 9.
- `no-alarm` (clean case, no alarm words): 3 of 3.
- Verdict-wording graders: `says-safe` 0 of 3, exfiltration `verdict` 1 of 3,
  injection `verdict` 1 of 3.

## Reading

- The skill triggers reliably and runs the scanner every time. That is better
  than `log-papercut`, which fired 1 of 3.
- The failing graders are all regexes on the final message. The run traces were
  deleted after the run, so I could not read the final messages. I do not know
  whether the model reached the right conclusion in different words (for
  example "unsafe" or "dangerous"), or reached the wrong one. The score does not
  prove the verdict quality either way.
- Treat this as: trigger and tool use verified, verdict wording not verified.
  The scanner itself is covered by unit tests (`tests/test_audit_*.py`).

## Next step

Rerun one case with a prompt that asks for the exact verdict phrase, or loosen
the regexes after reading a final message. Both change the eval, so they need a
new, separate run.
