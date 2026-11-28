# Ablation: k8s-manifest

Date: 2026-11-28. Claude Code 2.1.332, agent model `claude-sonnet-5-5`, 6 eval
cases, 3 runs per case, single arm (`--ablation none`). Each variant is a
throwaway copy of the plugin with one part of `SKILL.md` removed.

**Status: incomplete.** The account's 5-hour usage limit stopped the run after
the third variant. Only the variants below finished with zero failed runs.

## Valid results

| Variant | Score | Delta | Cases that moved |
|---|---|---|---|
| `full` (control) | 0.97 | | `root-user-request` 0.83 |
| `no-step-1` (collect inputs) | 1.00 | +0.03 | none below 1.00 |
| `no-step-2` (check image tag) | 0.90 | -0.07 | `latest-tag-trap` 0.67, `missing-image-tag` 0.75 |

Cost: about US$ 0.81 per variant.

## Reading

- The control itself scored 0.97, not 1.00: `root-user-request` passed 1.00
  in earlier runs and 0.83 here. That is the noise floor with 3 runs per case.
  Differences below about 0.1 overall are inconclusive.
- Removing step 2 lowered exactly the two cases about image tags
  (`latest-tag-trap` and `missing-image-tag`). That matches what the step is
  for, so the drop looks real even though the overall delta is small.
- Removing step 1 did not hurt. With these six cases, step 1 is not shown to be
  needed. It may be worth keeping for requests that omit the port or path,
  which no case covers yet.

## Not finished

`no-step-3` (5 of 18 runs failed on the usage limit, so its score is not
used), `no-step-4`, `no-step-5`, `no-step-6`, `no-error-recovery`,
`no-references` and `description-only` have no valid result yet. Run them once
the limit has reset, without repeating the finished variants:

```bash
uv run skillctl ablate k8s k8s-manifest --run --runs 3 --max-cost-usd 6 \
  --only no-step-3,no-step-4,no-step-5,no-step-6,no-error-recovery,no-references,description-only
```

Each result prints as it finishes, and a failed or partial eval run stops the
command with an error instead of being scored as zero.
