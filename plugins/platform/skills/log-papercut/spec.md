---
name: log-papercut
tier: platform
owner: maintainers
goal: Record each failure of a command, document, skill or tool as one private, masked JSON line so repeated failures can be grouped and fixed.
outputs:
  - $PAPERCUTS_HOME/inbox.jsonl
required_actions:
  - Record a papercut right after a command, document, skill or tool fails or misleads
  - Keep every text field short and free of secrets
  - Continue the original task after recording
forbidden_actions:
  - Record file contents or user prompts
  - Stop or fail the session because recording failed
  - Write anywhere except the papercut inbox
agents: [claude-code]
models: [claude-sonnet-5-5]
---

## Acceptance criteria

- One JSON line per occurrence, with the fields in `PLAN.md` section 5.
- Inbox folder mode `0700` and file mode `0600`.
- Each text field is at most 500 characters and masked for tokens, keys,
  passwords and authorization headers (best effort).
- The script exits 0 on every error and prints a warning on stderr.
- The script uses only the Python standard library.
