# Papercuts

A papercut is one small failure of a command, document, skill or tool. The
`log-papercut` skill (plugin `platform`) records each one as a JSON line so
repeated failures can be grouped, turned into eval cases and fixed.

## Cycle

1. **Record:** the agent runs `log_papercut.py` right after a failure.
2. **Group:** `skillctl papercut group` groups by `ref` and `signature`.
3. **Promote:** `skillctl papercut promote <id> --plugin <name>` writes a
   draft case to `plugins/<name>/evals-drafts/<case>/`.
4. **Review:** the maintainer rewrites the prompt and grader, then moves the
   folder to `plugins/<name>/evals/`.
5. **Test:** run the case with and without the plugin; it must fail first.
6. **Fix:** change the skill in a PR and run the case again.

Drafts live outside `evals/` because a case without a real grader would break
`claude plugin eval` for the whole suite.

## Storage and safety

- File: `$PAPERCUTS_HOME/inbox.jsonl` (default `~/.agent-papercuts/`),
  folder mode `0700`, file mode `0600`.
- Each text field is cut to 500 characters. Tokens, keys, passwords and
  authorization headers are masked (best effort, covered by tests).
- The script records only fields passed on the command line. It never reads
  files or prompts.
- On any error it prints a warning on stderr and exits 0.

## Worked example (2026-11-27)

The eval `root-user-request` scored 0.44 with the plugin: the skill wrote
`runAsUser: 0` because the user asked for it. Two occurrences were recorded
with `ref=skill:k8s-manifest`, grouped into one entry, and promoted to a
draft. The reviewed case is `plugins/k8s/evals/root-user-request`. The fix
was a new `SKILL.md` step. Result: 0.44 before, 1.00 after.

Not simulated end to end: the agent invoking `log-papercut` on its own. That
needs `Bash` in evals, which requires a sandbox and the maintainer's approval.
