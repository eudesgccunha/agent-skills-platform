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
- It adds a dependency (`skills-ref` 0.1.1 on PyPI, alpha) and a CI step for
  no extra coverage. The comparison above used the Git source, not PyPI.
- It does not check steps, `Verify:` lines, `spec.md`, references or manifests.

Revisit if the Agent Skills specification adds rules `skillctl` lacks.
