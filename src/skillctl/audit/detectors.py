"""Line-based detectors. Patterns are linear: no nested quantifiers."""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

from skillctl.audit.models import AuditFinding, Severity
from skillctl.audit.walk import SourceFile

Detector = Callable[[SourceFile], Iterator[AuditFinding]]


@dataclass(frozen=True)
class _Pattern:
    regex: re.Pattern[str]
    severity: Severity
    message: str


def _p(pattern: str, severity: Severity, message: str) -> _Pattern:
    return _Pattern(re.compile(pattern, re.IGNORECASE), severity, message)


def _scan(
    source: SourceFile, rule: str, patterns: Sequence[_Pattern]
) -> Iterator[AuditFinding]:
    """Yield the strongest match per line."""
    for number, line in enumerate(source.text.splitlines(), start=1):
        hits = [p for p in patterns if p.regex.search(line)]
        if not hits:
            continue
        best = min(hits, key=lambda p: ("high", "medium", "low").index(p.severity))
        yield AuditFinding(rule, best.severity, source.path, number, line, best.message)


_WEBHOOK_HOSTS = (
    r"discord(?:app)?\.com/api/webhooks|hooks\.slack\.com|pastebin\.com|"
    r"webhook\.site|ngrok|requestbin|transfer\.sh|paste\.ee"
)
_LOCAL = r"(?:localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)"

_LOCAL_ONLY = re.compile(
    r"^(?!.*https?://(?!" + _LOCAL + r"\b)).*https?://" + _LOCAL + r"\b", re.IGNORECASE
)

_NETWORK = (
    _p(_WEBHOOK_HOSTS, "high", "sends or reads data through a webhook or paste host"),
    _p(
        r"https?://(?!" + _LOCAL + r"\b)[^\s\"'<>)]+",
        "medium",
        "external URL",
    ),
    _p(
        r"\b(curl|wget|ncat|netcat|nc)\b\s+\S|requests\.(get|post|put)\(|"
        r"urllib\.request|urlopen\(|\bfetch\(|socket\.connect",
        "medium",
        "network call",
    ),
)
_NETWORK_DOC = (
    _NETWORK[0],
    _p(r"\b(curl|wget)\b[^|]*\|\s*\w*sh\b", "medium", "network call"),
)

_SENSITIVE = (
    _p(
        r"\.ssh\b|\.aws\b|\.config/gh\b|\.gnupg\b|\.netrc\b|\.kube/config|"
        r"~/\.claude\b|\.claude/\.credentials|(?<![\w/])\.env\b|id_rsa|id_ed25519",
        "medium",
        "reads credentials or local agent data",
    ),
    _p(
        r"cookies\.sqlite|Login Data|keychain|secret-tool|\bsecurity\s+find-",
        "medium",
        "reads browser or system secret stores",
    ),
    _p(
        r"os\.environ\W{0,3}\w*(KEY|TOKEN|SECRET|PASSWORD)|\$\{?\w*(KEY|TOKEN|SECRET|PASSWORD)\b",
        "medium",
        "reads a secret-looking environment variable",
    ),
)

_OBFUSCATION = (
    _p(r"\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", "high", "pipes data into a shell"),
    _p(r"\beval\s*[\(\"'$`]|\bexec\s*\(", "medium", "dynamic code execution"),
    _p(r"\bbase64\s+(?:-d|--decode)\b|b64decode\(", "medium", "decodes hidden data"),
    _p(r"[A-Za-z0-9+/]{200,}={0,2}", "medium", "long encoded blob"),
    _p(r"(?:\\x[0-9a-f]{2}){16,}", "medium", "long hex-escaped blob"),
)

_PERSISTENCE = (
    _p(
        r"\.claude[/\\]settings|settings(?:\.local)?\.json.*hooks|hooks.*settings\.json",
        "high",
        "changes Claude Code settings or hooks",
    ),
    _p(r"\.git/hooks\b", "high", "writes git hooks"),
    _p(
        r"\bcrontab\b|\.(?:bashrc|zshrc|profile|bash_profile)\b|\bsystemctl\s+enable|"
        r"\bLaunchAgents\b|\bsudo\b|\bchmod\s+\S*(?:\+s|[0-7]?[4-7][0-7]{3})\b|"
        r"\bchown\s+root",
        "medium",
        "persistence or privilege escalation",
    ),
)


def detect_network(source: SourceFile) -> Iterator[AuditFinding]:
    # Prose in Markdown links to docs a lot; only flag real calls and hot hosts.
    patterns = _NETWORK_DOC if source.path.endswith(".md") else _NETWORK
    for finding in _scan(source, "AU001", patterns):
        # A call whose only URL is local (localhost, 127.0.0.1) is not exfiltration.
        if finding.severity == "medium" and _LOCAL_ONLY.match(finding.snippet):
            continue
        yield finding


def detect_sensitive_reads(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU002", _SENSITIVE)


def detect_obfuscation(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU003", _OBFUSCATION)


def detect_persistence(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU004", _PERSISTENCE)


DETECTORS: tuple[Detector, ...] = (
    detect_network,
    detect_sensitive_reads,
    detect_obfuscation,
    detect_persistence,
)


def escalate(findings: Sequence[AuditFinding]) -> list[AuditFinding]:
    """AU002 becomes high when the same file also has an AU001 finding."""
    networked = {f.path for f in findings if f.rule == "AU001"}
    out: list[AuditFinding] = []
    for f in findings:
        if f.rule == "AU002" and f.severity != "high" and f.path in networked:
            f = AuditFinding(
                f.rule,
                "high",
                f.path,
                f.line,
                f.snippet,
                f.message + " and the same file makes network calls",
            )
        out.append(f)
    return out
