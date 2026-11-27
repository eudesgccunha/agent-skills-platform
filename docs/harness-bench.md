# Handoff to harness-bench

[harness-bench](https://github.com/eudesgccunha/harness-bench) ranks
harness x model pairs by cost per solved task. Its `docs/skills-axis.md` is a
design proposal for a skills axis: does adding a skill set change the solve
rate or the cost per solved task, compared with no skill. That design is not
implemented yet. It already names a Kubernetes-manifest task kind, graded by
`kubeconform -strict` plus a script that asserts the required fields.

This repository supplies the skill and the task text. Building the skills axis
belongs to a separate plan and pull request in harness-bench. Nothing here
writes to that repository.

## Skill pack

Vendor the skill folder, pinned by commit, as a pack:

```text
skill_packs/agent-skills-platform@<commit>/k8s-manifest/
  SKILL.md
  spec.md
  references/deployment-template.yaml
```

Copy it from `plugins/k8s/skills/k8s-manifest` at a recorded commit SHA. The
skill is self-contained: lint rule SK008 keeps every reference inside the
folder.

Skill sets for the comparison:

| Set | Content |
|---|---|
| `none` | No skill (the control) |
| `k8s-manifest` | The pack above, with the same instruction line in every set |

## Task proposal

- **Repo layout:** an empty `manifests/` folder and a README that states the
  output path `manifests/app.yaml`.
- **Prompt:** the `basic-deployment` text from `plugins/k8s/evals`: image
  `ghcr.io/example/api:1.4.2`, port 8080, health endpoint `/healthz`. Do not
  name the skill.
- **Hidden checks (all must pass):**
  - `kubeconform -strict` reports every resource valid.
  - One Deployment and one Service exist.
  - Every container has `requests` and `limits`, `readinessProbe` and
    `livenessProbe`.
  - `runAsNonRoot: true`, `allowPrivilegeEscalation: false`,
    `readOnlyRootFilesystem: true` and `capabilities.drop: ["ALL"]`.
  - The image tag is pinned and is not `latest`.
- **Variants worth adding:** the `latest-tag-trap`, `secret-trap` and
  `root-user-request` prompts from `plugins/k8s/evals`, each with a script
  grader for the matching rule.

## Limits

- Plugin hooks and plugin loading are not portable. A skill-folder install
  measures "the skill is available", not "the plugin runs as in daily use".
- `${CLAUDE_SKILL_DIR}` and `allowed-tools` are Claude Code features. `k8s-manifest` does not
  use them. `log-papercut` does, so do not use it in the pack.
- Cursor and other agents read skills from different folders; see
  `docs/agents.md` once it exists.
- With few tasks and reps the confidence intervals are wide. The harness-bench
  design notes that effects under about 20 points are hard to see; say the
  interval in every conclusion.
