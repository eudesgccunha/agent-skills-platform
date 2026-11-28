"""Local receiver and report for Claude Code OpenTelemetry skill data.

Only an allowlist of attributes is ever read. Prompt text, commands and file
contents that Claude Code may send are dropped before anything is stored.
"""

import json
import os
import zlib
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

MAX_BODY = 5 * 1024 * 1024
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})
ACTIVATION_EVENTS = frozenset({"skill_activated", "claude_code.skill_activated"})
METRIC_KINDS = {"claude_code.cost.usage": "cost", "claude_code.token.usage": "tokens"}
ALLOWED_ATTRIBUTES = frozenset(
    {"event.name", "skill.name", "plugin.name", "invocation_trigger"}
)
ROUTES = {"/v1/logs": "logs", "/v1/metrics": "metrics"}


class TelemetryError(Exception):
    """Raised for user-facing problems; the message is safe to print."""


@dataclass(frozen=True)
class SkillEvent:
    ts: str
    kind: str
    skill: str
    plugin: str
    trigger: str
    cost_usd: float
    tokens: int


@dataclass(frozen=True)
class SkillUsage:
    skill: str
    activations: int
    by_trigger: dict[str, int]
    cost_usd: float
    tokens: int


def default_events_path() -> Path:
    return Path.home() / ".agent-telemetry" / "events.jsonl"


def _attributes(items: object) -> dict[str, str]:
    """Flatten OTLP attributes, keeping only allowlisted string values."""
    result: dict[str, str] = {}
    if not isinstance(items, list):
        return result
    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        value = item.get("value")
        if key in ALLOWED_ATTRIBUTES and isinstance(value, dict):
            text = value.get("stringValue")
            if isinstance(text, str):
                result[str(key)] = text
    return result


def _timestamp(record: Mapping[str, Any]) -> str:
    raw = record.get("timeUnixNano")
    try:
        seconds = int(str(raw)) / 1_000_000_000
        return datetime.fromtimestamp(seconds, tz=UTC).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _dicts(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _number(point: Mapping[str, Any]) -> float:
    for key in ("asDouble", "asInt"):
        if key in point:
            try:
                return float(point[key])
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def _log_events(payload: Mapping[str, Any]) -> list[SkillEvent]:
    events: list[SkillEvent] = []
    for resource in _dicts(payload.get("resourceLogs")):
        for scope in _dicts(resource.get("scopeLogs")):
            for record in _dicts(scope.get("logRecords")):
                attrs = _attributes(record.get("attributes"))
                body = record.get("body")
                body_text = body.get("stringValue") if isinstance(body, dict) else None
                name = attrs.get("event.name", body_text)
                skill = attrs.get("skill.name", "")
                if name not in ACTIVATION_EVENTS or not skill:
                    continue
                events.append(
                    SkillEvent(
                        ts=_timestamp(record),
                        kind="activation",
                        skill=skill,
                        plugin=attrs.get("plugin.name", ""),
                        trigger=attrs.get("invocation_trigger", ""),
                        cost_usd=0.0,
                        tokens=0,
                    )
                )
    return events


def _metric_events(payload: Mapping[str, Any]) -> list[SkillEvent]:
    events: list[SkillEvent] = []
    for resource in _dicts(payload.get("resourceMetrics")):
        for scope in _dicts(resource.get("scopeMetrics")):
            for metric in _dicts(scope.get("metrics")):
                kind = METRIC_KINDS.get(str(metric.get("name")))
                if kind is None:
                    continue
                for shape in ("sum", "gauge"):
                    container = metric.get(shape)
                    points = _dicts(
                        container.get("dataPoints")
                        if isinstance(container, dict)
                        else None
                    )
                    for point in points:
                        attrs = _attributes(point.get("attributes"))
                        skill = attrs.get("skill.name", "")
                        if not skill:
                            continue
                        value = _number(point)
                        events.append(
                            SkillEvent(
                                ts=_timestamp(point),
                                kind=kind,
                                skill=skill,
                                plugin=attrs.get("plugin.name", ""),
                                trigger="",
                                cost_usd=value if kind == "cost" else 0.0,
                                tokens=int(value) if kind == "tokens" else 0,
                            )
                        )
    return events


def extract_events(payload: Mapping[str, Any], signal: str) -> list[SkillEvent]:
    """Turn an OTLP/JSON payload into skill events; ``signal`` is logs or metrics."""
    if signal == "logs":
        return _log_events(payload)
    if signal == "metrics":
        return _metric_events(payload)
    raise TelemetryError(f"unknown signal '{signal}'")


def append_events(path: Path, events: list[SkillEvent]) -> None:
    """Append events as JSON lines; folder mode 0700, file mode 0600."""
    if not events:
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(asdict(event)) + "\n")


def summarize(path: Path) -> list[SkillUsage]:
    """Group stored events by skill; most activated first."""
    if not path.is_file():
        return []
    activations: dict[str, int] = defaultdict(int)
    triggers: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    cost: dict[str, float] = defaultdict(float)
    tokens: dict[str, int] = defaultdict(int)
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or not isinstance(record.get("skill"), str):
            continue
        skill = record["skill"]
        seen.add(skill)
        if record.get("kind") == "activation":
            activations[skill] += 1
            triggers[skill][str(record.get("trigger", ""))] += 1
        cost[skill] += float(record.get("cost_usd", 0.0))
        tokens[skill] += int(record.get("tokens", 0))
    usages = [
        SkillUsage(s, activations[s], dict(triggers[s]), cost[s], tokens[s])
        for s in seen
    ]
    return sorted(usages, key=lambda u: (-u.activations, u.skill))


def _decode(raw: bytes, encoding: str) -> bytes | int:
    """Return the decoded body, or an HTTP status code on failure."""
    if encoding in ("", "identity"):
        return raw
    if encoding != "gzip":
        return 415
    try:
        decoder = zlib.decompressobj(wbits=31)
        body = decoder.decompress(raw, MAX_BODY + 1)
    except zlib.error:
        return 400
    if len(body) > MAX_BODY or decoder.unconsumed_tail:
        return 413
    return body


def _handler(out: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _reply(self, status: int) -> None:
            body = b"{}"
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _drain(self, length: int) -> None:
            remaining = min(length, 2 * MAX_BODY)
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    return
                remaining -= len(chunk)

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self._reply(400)
            if length < 0:
                return self._reply(400)
            if length > MAX_BODY:
                self._drain(length)
                return self._reply(413)
            raw = self.rfile.read(length)
            signal = ROUTES.get(self.path)
            if signal is None:
                return self._reply(404)
            decoded = _decode(raw, self.headers.get("Content-Encoding", "").lower())
            if isinstance(decoded, int):
                return self._reply(decoded)
            try:
                payload = json.loads(decoded)
            except ValueError:
                return self._reply(400)
            if not isinstance(payload, dict):
                return self._reply(400)
            append_events(out, extract_events(payload, signal))
            return self._reply(200)

    return Handler


def make_server(host: str, port: int, out: Path) -> HTTPServer:
    """Create (but do not start) a loopback-only OTLP/HTTP JSON receiver."""
    if host not in LOOPBACK_HOSTS:
        raise TelemetryError("the receiver must bind to a loopback address")
    try:
        return HTTPServer((host, port), _handler(out))
    except OSError as exc:
        raise TelemetryError(
            f"cannot listen on {host}:{port}: {exc.strerror or exc}"
        ) from exc


__all__ = [
    "MAX_BODY",
    "SkillEvent",
    "SkillUsage",
    "TelemetryError",
    "append_events",
    "default_events_path",
    "extract_events",
    "make_server",
    "summarize",
]
