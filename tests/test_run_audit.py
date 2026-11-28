import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins/security/skills/audit-skill/scripts/run_audit.py"
)


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_audit", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_returns_2_with_hint_when_skillctl_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load()
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    assert module.main(["some/dir"]) == 2
    assert "uv tool install" in capsys.readouterr().err


def test_forwards_args_and_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    module = load()
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(module.shutil, "which", lambda _name: "/bin/skillctl")
    monkeypatch.setattr(module.subprocess, "run", fake_run)
    assert module.main(["dir", "--allow", "AU001:a.sh"]) == 1
    cmd, kwargs = calls[0]
    assert cmd == ["/bin/skillctl", "audit", "dir", "--allow", "AU001:a.sh"]
    assert not kwargs.get("shell")
