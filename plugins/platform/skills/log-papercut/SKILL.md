---
name: log-papercut
description: Records a papercut in a private local inbox. Use when a command, document, skill or tool you rely on fails, errors, is missing or misleads you (for example a doc naming a file that does not exist), even if you work around it. Skip it when nothing went wrong.
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/log_papercut.py *)
---

## Steps

### 1. Name what failed

Pick a `kind` (`command`, `document`, `skill`, `tool` or `other`) and a `ref`
that identifies the thing, such as `cmd:kubeconform`, `doc:README.md` or
`skill:k8s-manifest`. Skip mistakes that were only yours.

Verify: you can state the `kind` and the `ref` in one short phrase each.

### 2. Record it

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/log_papercut.py \
  --kind skill --ref skill:k8s-manifest --signature "short stable label" \
  --trying "what you were doing" --ran "the command, if any" \
  --expected "what you expected" --happened "what happened" \
  --did-instead "how you worked around it" --fix "your idea for a fix" --blocked
```

Add `--blocked` only when you could not continue. Keep each value short. Never
include secrets, file contents or the user's prompt.

Verify: the command printed nothing on stderr.

### 3. Resume the task

Go back to the original task. Do not mention the papercut unless it changes
the result.

Verify: you are working on the original task again.

## Error recovery

| Failure | Fix |
|---|---|
| stderr shows `papercut: could not record` | Continue the task and tell the user once that logging failed |
| `python3` is not found | Skip logging and tell the user once |
| A value is longer than 500 characters | Shorten it; the script clips the rest |
| The same failure happens again | Record it again with the same `ref` and `signature` so it groups |
