# Skill usage telemetry

Claude Code can export OpenTelemetry events and metrics. `skillctl telemetry`
receives them on your machine and reports which skills ran and what they cost.

## Run it

```bash
# 1. Pick a free port. 4318 is the standard OTLP/HTTP port and may already
#    belong to a local collector: check with `ss -ltn | grep 4318`.
uv run skillctl telemetry serve --port 14318 --out ~/.agent-telemetry/events.jsonl

# 2. In another shell, start Claude Code with telemetry pointed at it.
CLAUDE_CODE_ENABLE_TELEMETRY=1 \
OTEL_LOGS_EXPORTER=otlp OTEL_METRICS_EXPORTER=otlp \
OTEL_EXPORTER_OTLP_PROTOCOL=http/json \
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:14318 \
OTEL_LOG_TOOL_DETAILS=1 \
claude

# 3. Read the summary.
uv run skillctl telemetry report --file ~/.agent-telemetry/events.jsonl
```

Example output from a real session:

```text
k8s:k8s-manifest activations=1 cost_usd=0.0453 tokens=114042 triggers=claude-proactive=1
```

## What is stored

Only these fields, one JSON line per event, in a folder with mode `0700` and a
file with mode `0600`:

| Field | Source |
|---|---|
| `ts`, `kind` (`activation`, `cost`, `tokens`) | event time and type |
| `skill`, `plugin` | `skill.name`, `plugin.name` |
| `trigger` | `invocation_trigger` (`claude-proactive`, `user-slash`, ...) |
| `cost_usd`, `tokens` | `claude_code.cost.usage`, `claude_code.token.usage` |

The receiver reads an allowlist of attributes. Prompt text, shell commands,
tool parameters and file contents are dropped before anything is written, even
when Claude Code sends them. It binds to `127.0.0.1` only, refuses bodies over
5 MiB, and accepts gzip.

## Things to know

- **Skill names carry the plugin prefix** (`k8s:k8s-manifest`).
- **`tokens` adds every token type** (input, output, cache read, cache
  creation). Treat it as volume, not as billed input.
- **Costs are not isolated to the skill.** They are the cost of the
  conversation while that skill was the active one.
- **`OTEL_LOG_TOOL_DETAILS=1` is needed for real skill names.** Without it,
  the Claude Code docs say names of third-party skills are masked as
  `third-party`. The flag also makes Claude Code send tool parameters (shell
  commands, file paths) to whatever endpoint you set. Point it only at a
  receiver you control. This receiver discards them.
- **Do not point it at an existing collector by accident.** The first live
  check of this feature used port 4318, which a local Docker OpenTelemetry
  collector already held, so one session's telemetry (including tool details)
  went to that collector instead. `skillctl telemetry serve` now reports
  `cannot listen on ...` when the port is taken, but Claude Code will still
  send to any listener on the endpoint you give it.

## Verified

- Unit tests with OTLP/JSON fixtures: extraction, allowlist, file modes,
  gzip, oversized and malformed bodies, loopback-only binding, port in use.
- One live session (`claude -p`, Claude Code 2.1.332, plugin loaded with
  `--plugin-dir`): the receiver stored one activation and the cost and token
  points for `k8s:k8s-manifest`.
- Not verified: the masking to `third-party` without the flag, metrics
  temporality other than the default `delta`, and traces.
