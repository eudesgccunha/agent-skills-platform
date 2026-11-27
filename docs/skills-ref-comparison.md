# skills-ref comparison

`skills-ref validate` (agentskills reference library, commit `83021e2`) was run
next to `skillctl lint` on three skills:

| Case | skills-ref | skillctl |
|---|---|---|
| Valid `name` and `description` | valid | no SK001/SK002 |
| `name` differs from folder, no `description` | both reported | SK001 and SK002 |
| Unknown frontmatter field (`owner`) | rejected | SK001 |

## Decision: keep it out of CI

- `skillctl` SK001/SK002 already cover the same frontmatter checks.
- `skills-ref` has no PyPI release; running it needs an unpinned install from
  Git, which adds supply-chain surface to every CI run.
- It does not check steps, `Verify:` lines, `spec.md`, references or manifests.

Revisit if the Agent Skills specification adds rules `skillctl` lacks.
