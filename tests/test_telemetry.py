import gzip
import json
import stat
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import HTTPServer
from pathlib import Path
from typing import Any

import pytest

from skillctl.cli import main
from skillctl.telemetry import (
    MAX_BODY,
    SkillEvent,
    TelemetryError,
    append_events,
    extract_events,
    make_server,
    summarize,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


def test_extract_activation_from_logs() -> None:
    events = extract_events(load("otlp_logs.json"), "logs")
    assert events == [
        SkillEvent(
            ts="2026-09-21T14:13:20+00:00",
            kind="activation",
            skill="k8s-manifest",
            plugin="k8s",
            trigger="claude-proactive",
            cost_usd=0.0,
            tokens=0,
        )
    ]


def test_extract_cost_and_tokens_from_metrics() -> None:
    events = extract_events(load("otlp_metrics.json"), "metrics")
    costs = [e for e in events if e.kind == "cost"]
    tokens = [e for e in events if e.kind == "tokens"]
    assert [e.cost_usd for e in costs] == [0.0125, 0.0075]
    assert [e.tokens for e in tokens] == [120]
    assert {e.skill for e in events} == {"k8s-manifest"}


def test_extract_drops_prompt_and_tool_parameters() -> None:
    serialized = json.dumps(
        [e.__dict__ for e in extract_events(load("otlp_logs.json"), "logs")]
    )
    assert "SECRET" not in serialized
    assert "bash_command" not in serialized


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"resourceLogs": "x"},
        {"resourceLogs": [{"scopeLogs": [{}]}]},
        {"resourceLogs": [1]},
    ],
)
def test_extract_tolerates_odd_shapes(payload: dict[str, Any]) -> None:
    assert extract_events(payload, "logs") == []
    assert extract_events(payload, "metrics") == []


def test_extract_rejects_unknown_signal() -> None:
    with pytest.raises(TelemetryError):
        extract_events({}, "traces")


def test_append_events_private_modes(tmp_path: Path) -> None:
    out = tmp_path / "telemetry" / "events.jsonl"
    events = extract_events(load("otlp_logs.json"), "logs")
    append_events(out, events)
    append_events(out, events)
    assert len(out.read_text(encoding="utf-8").splitlines()) == 2
    assert stat.S_IMODE(out.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_append_nothing_creates_nothing(tmp_path: Path) -> None:
    out = tmp_path / "x" / "events.jsonl"
    append_events(out, [])
    assert not out.exists()


def test_summarize_groups_by_skill(tmp_path: Path) -> None:
    out = tmp_path / "events.jsonl"
    append_events(out, extract_events(load("otlp_logs.json"), "logs"))
    append_events(out, extract_events(load("otlp_logs.json"), "logs"))
    append_events(out, extract_events(load("otlp_metrics.json"), "metrics"))
    out.open("a", encoding="utf-8").write("not json\n[1]\n")
    [usage] = summarize(out)
    assert usage.skill == "k8s-manifest"
    assert usage.activations == 2
    assert usage.by_trigger == {"claude-proactive": 2}
    assert usage.cost_usd == pytest.approx(0.02)
    assert usage.tokens == 120


def test_summarize_missing_file_is_empty(tmp_path: Path) -> None:
    assert summarize(tmp_path / "nope.jsonl") == []


@pytest.fixture
def server(tmp_path: Path) -> Iterator[tuple[HTTPServer, Path]]:
    out = tmp_path / "events.jsonl"
    httpd = make_server("127.0.0.1", 0, out)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd, out
    httpd.shutdown()
    httpd.server_close()


def post(
    httpd: HTTPServer,
    path: str,
    body: bytes,
    headers: dict[str, str] | None = None,
) -> int:
    url = f"http://127.0.0.1:{httpd.server_address[1]}{path}"
    request = urllib.request.Request(
        url, data=body, method="POST", headers=headers or {}
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return exc.code


def test_server_accepts_logs_and_metrics(server: tuple[HTTPServer, Path]) -> None:
    httpd, out = server
    logs = (FIXTURES / "otlp_logs.json").read_bytes()
    metrics = (FIXTURES / "otlp_metrics.json").read_bytes()
    assert post(httpd, "/v1/logs", logs) == 200
    assert post(httpd, "/v1/metrics", metrics) == 200
    assert len(out.read_text(encoding="utf-8").splitlines()) == 4


def test_server_accepts_gzip(server: tuple[HTTPServer, Path]) -> None:
    httpd, out = server
    body = gzip.compress((FIXTURES / "otlp_logs.json").read_bytes())
    status = post(httpd, "/v1/logs", body, {"Content-Encoding": "gzip"})
    assert status == 200
    assert out.exists()


def test_server_rejects_bad_requests_and_writes_nothing(
    server: tuple[HTTPServer, Path],
) -> None:
    httpd, out = server
    assert post(httpd, "/v1/logs", b"{nope") == 400
    assert post(httpd, "/v1/logs", b"[1]") == 400
    assert post(httpd, "/v1/other", b"{}") == 404
    assert post(httpd, "/v1/logs", b"x", {"Content-Encoding": "br"}) == 415
    assert post(httpd, "/v1/logs", b"not gzip", {"Content-Encoding": "gzip"}) == 400
    assert not out.exists()


def test_server_rejects_oversized_body(server: tuple[HTTPServer, Path]) -> None:
    httpd, out = server
    big = b"{" + b" " * (MAX_BODY + 1) + b"}"
    assert post(httpd, "/v1/logs", big) == 413
    assert not out.exists()
    assert post(httpd, "/v1/logs", (FIXTURES / "otlp_logs.json").read_bytes()) == 200


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", "example.com", ""])
def test_make_server_refuses_non_loopback_hosts(host: str, tmp_path: Path) -> None:
    with pytest.raises(TelemetryError, match="loopback"):
        make_server(host, 0, tmp_path / "e.jsonl")


def test_cli_report_prints_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "events.jsonl"
    append_events(out, extract_events(load("otlp_logs.json"), "logs"))
    append_events(out, extract_events(load("otlp_metrics.json"), "metrics"))
    assert main(["telemetry", "report", "--file", str(out)]) == 0
    line = capsys.readouterr().out.strip()
    assert line.startswith("k8s-manifest activations=1 cost_usd=0.0200 tokens=120")
    assert "claude-proactive=1" in line


def test_cli_report_missing_file_prints_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["telemetry", "report", "--file", str(tmp_path / "none")]) == 0
    assert capsys.readouterr().out == ""


def test_cli_serve_rejects_non_loopback_host(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        ["telemetry", "serve", "--host", "0.0.0.0", "--out", str(tmp_path / "e")]
    )
    assert code == 2
    assert "loopback" in capsys.readouterr().err


def test_make_server_reports_port_in_use(tmp_path: Path) -> None:
    import socket

    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        with pytest.raises(TelemetryError, match="cannot listen"):
            make_server("127.0.0.1", port, tmp_path / "e.jsonl")


def test_cli_serve_reports_port_in_use(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import socket

    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = str(taken.getsockname()[1])
        code = main(
            ["telemetry", "serve", "--port", port, "--out", str(tmp_path / "e")]
        )
    assert code == 2
    assert "cannot listen" in capsys.readouterr().err
