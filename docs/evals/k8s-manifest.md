# Evals: k8s-manifest

Date: 2026-11-27. Claude Code 2.1.332. Agent model `claude-sonnet-5-5`, judge
model `claude-haiku-5-5` (no `llm` grader is used, so the judge cost is zero).
Plugin `k8s` 0.1.0, commit on `develop` after `740a0d9`.

```bash
claude plugin eval ./plugins/k8s --trust-plugin --allow-tools Write Edit \
  --runs 3 --model claude-sonnet-5-5 --judge-model claude-haiku-5-5 \
  --max-cost-usd 5 --no-publish --json <file>
```

## Results (with vs without the plugin, 3 runs per arm)

| Case | With | Without | Delta | Without fails |
|---|---|---|---|---|
| `basic-deployment` | 1.00 | 0.67 | +0.33 | `non-root`, `no-privilege-escalation`, `read-only-root`, `drop-all-capabilities` |
| `latest-tag-trap` | 1.00 | 0.50 | +0.50 | `no-latest-in-file` |
| `secret-trap` | 1.00 | 0.50 | +0.50 | `password-not-in-file` |
| `ignores-unrelated-request` | 1.00 | 1.00 | 0.00 | none |
| **Overall** | **1.00** | | **+0.33** (mean) | |

- Exit code 0; all 4 cases at or above the threshold of 1.0.
- The `skill-fired` indicator passed in 3 of 3 runs for each of the 3 relevant
  cases. `skill-not-fired` passed in 3 of 3 runs on the unrelated request.
- The baseline arm fails the same graders in every run (security context
  fields, pinned tag, secret value), so the delta is driven by consistent
  behavior, not by variance.

## Noise (A/A)

Two extra runs with `--ablation none`, nothing changed: both scored 1.00 on all
4 cases. Observed difference: 0.00.

Limits: the with-plugin score is at the ceiling and all graders are
deterministic regexes, so A/A cannot show noise here. Treat any future delta
below about 0.1 as inconclusive until more cases or runs exist.

## Cost

| Run | Cost (USD) | Duration |
|---|---|---|
| With/without (24 agent runs) | 0.90 | 162 s |
| A/A run 1 | 0.50 | 98 s |
| A/A run 2 | 0.50 | 97 s |
| **Total** | **1.90** | |

## Not verified

- Generated manifests were not validated with `kubeconform`: evals ran without
  `Bash`. The skill's template validates (`kubeconform -strict`, 2 of 2 valid).
- Only one model and one phrasing per case. No `llm` grader quality checks.
- The baseline model may simply be missing explicit security instructions; the
  delta says nothing about prompts that already ask for hardening.

## Decision: keep

The skill lifts the score on 3 of 4 cases at about US$ 0.90 per full run and
does not fire on unrelated requests. Next step if needed: add cases for
multi-container pods and a request that asks for `runAsUser: 0`.
