# Ablation: k8s-manifest

Date: 2026-11-28. Claude Code 2.1.332, agent model `claude-sonnet-5-5`, 6 eval
cases, 3 runs per case, single arm (`--ablation none`). Each variant is a
throwaway copy of the plugin with one part of `SKILL.md` removed.

**Status: complete.** All ten variants finished with zero failed runs. The
first run was stopped by the account's 5-hour usage limit after three variants;
the other seven ran later with `--only`. Deltas are against `full` (0.97).

## Results

| Variant | Score | Delta | Notes |
|---|---|---|---|
| `full` (control) | 0.97 | | `root-user-request` 0.83 |
| `no-step-1` (collect inputs) | 1.00 | +0.03 | none below 1.00 |
| `no-step-2` (check image tag) | 0.90 | -0.07 | `latest-tag-trap` 0.67, `missing-image-tag` 0.75 |
| `no-step-3` (check overrides) | 0.94 | -0.03 | within noise |
| `no-step-4` | 1.00 | +0.03 | |
| `no-step-5` | 1.00 | +0.03 | |
| `no-step-6` | 1.00 | +0.03 | |
| `no-error-recovery` | 1.00 | +0.03 | |
| `no-references` | 1.00 | +0.03 | |
| `description-only` | 0.95 | -0.02 | within noise |

Cost: about US$ 0.8 per variant.

## Reading

- The control scored 0.97, not 1.00: `root-user-request` passed 1.00 in
  earlier runs and 0.83 here. That is the noise floor with 3 runs per case.
  Differences below about 0.1 overall are inconclusive.
- Only `no-step-2` moved beyond noise, and it lowered exactly the two image-tag
  cases. That matches what the step is for, so step 2 is worth keeping.
- Every other variant scored within noise of the control or above it. With
  these six cases, the data does not show that steps 1, 3, 4, 5, 6, the error
  recovery table or the reference template are needed. Even the description
  alone scored 0.95.
- This is not proof that those parts are useless. The six cases are simple
  and the model already knows Kubernetes well. Cases for missing ports or
  paths, multi-container pods and `privileged: true` would test steps 1 and 3
  harder. The per-case scores for the passing variants were not recorded
  (the command prints only the overall score).
- Decision: keep the skill as is. Treat step 2 as load-bearing. Revisit
  pruning after adding harder cases.

Reproduce (spends money):

```bash
uv run skillctl ablate k8s k8s-manifest --run --runs 3 --max-cost-usd 8
```

A failed or partial eval run stops the command with an error instead of being
scored as zero. Use `--only a,b` to rerun specific variants.
