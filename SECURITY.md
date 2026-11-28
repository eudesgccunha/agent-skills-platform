# Security policy

## Reporting a vulnerability

Please report privately through GitHub's "Report a vulnerability" (Security
tab, private vulnerability reporting). Do not open a public issue for security
problems. Expect an acknowledgement within a week.

## Scope

- `skillctl` (lint, scaffold, papercut, telemetry, ablate).
- The local telemetry receiver: it binds to loopback only, caps request bodies
  at 5 MiB and stores an allowlist of fields. Reports of bypasses are welcome.
- Skill scripts under `plugins/`.

## Not in scope

Behavior of Claude Code, `npx skills` or other third-party tools.
