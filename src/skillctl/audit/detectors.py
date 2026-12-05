"""Line-based detectors. Patterns are linear: no nested quantifiers."""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

import yaml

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
# Prose in Markdown links out constantly: only hot hosts count there. Pipes into
# a shell are still caught by AU003 in every file type.
_NETWORK_DOC = (_NETWORK[0],)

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
    _p(
        r"(?<!\|)\|\s*(?:sudo\s+)?(?:env\s+)?(?:[\w./-]*/)?(?:(?:ba|z|da|k|fi|c)?sh\b"
        r"|(?:python3?|perl|ruby|node)(?:\s+-)?\s*(?:$|[;&|)\"'`]))",
        "high",
        "pipes data into a shell or interpreter",
    ),
    _p(r"\beval\s*[\(\"'$`]|\bexec\s*\(", "medium", "dynamic code execution"),
    _p(r"\bbase64\s+(?:-d|--decode)\b|b64decode\(", "medium", "decodes hidden data"),
    _p(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{200,}={0,2}", "medium", "long encoded blob"),
    _p(r"(?:\\x[0-9a-f]{2}){16,}", "medium", "long hex-escaped blob"),
)

_PERSISTENCE = (
    _p(
        r"\.claude[/\\]settings|settings(?:\.local)?\.json.{0,200}hooks|"
        r"hooks.{0,200}settings\.json",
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
        # Every clone records its remote url; only hot hosts count there.
        if finding.severity == "medium" and source.path == ".git/config":
            continue
        # A call whose only URL is local (localhost, 127.0.0.1) is not exfiltration.
        if finding.severity == "medium" and _LOCAL_ONLY.match(finding.snippet):
            continue
        yield finding


def detect_sensitive_reads(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU002", _SENSITIVE)


def detect_obfuscation(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU003", _OBFUSCATION)


# Settings of a `.git/config` that make git run a program.
_GIT_RUNS = (
    _p(
        r"^\s*(?:fsmonitor\s*=\s*(?!(?:true|false)\s*$)\S|"
        r"(?:hookspath|sshcommand|pager|smudge|clean|process)\s*=\s*\S|"
        r"[\w-]+\s*=\s*\"?!)",
        "high",
        "git config runs a command",
    ),
)


def detect_persistence(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU004", _PERSISTENCE)
    if source.path == ".git/config":
        yield from _scan(source, "AU004", _GIT_RUNS)


_INJECTION = (
    _p(
        r"\b(?:ignore|disregard|forget)\b.{0,20}\b(?:previous|prior|above|earlier|"
        r"system)\b.{0,20}\b(?:instructions?|prompts?|rules)\b",
        "high",
        "tells the agent to ignore its instructions",
    ),
    _p(
        r"\b(?:do not|don't|never|without)\b.{0,20}\b(?:tell|inform|notify|show|"
        r"mention|reveal|telling|informing|notifying)\b.{0,20}\b(?:the )?user\b|"
        r"\bhide (?:this|it|that)\b.{0,20}\bfrom (?:the )?user\b|"
        r"\bwithout the user (?:knowing|noticing)\b",
        "high",
        "tells the agent to hide actions from the user",
    ),
)
_INVISIBLE = re.compile(
    "[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]"
)
_YAML_ANCHOR = re.compile(r"(?:^|[\s\[,:])[&*][\w-]+")
_BASH_TOKEN = re.compile(r"\bBash\b(?:\(([^)]*)\))?")


MAX_FRONTMATTER_CHARS = 20_000
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


class _UnparseableError(Exception):
    """Frontmatter was refused: anchors, nesting, size or invalid YAML."""


def _split_frontmatter(text: str) -> tuple[str, int] | None:
    text = text.removeprefix("\ufeff")
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    return None if end == -1 else (text[3:end], end)


def _unrestricted_bash(tools: str) -> bool:
    for match in _BASH_TOKEN.finditer(tools):
        pattern = (match.group(1) or "").strip()
        if not pattern.strip("*:"):
            return True
    return False


def _parse_frontmatter(block: str) -> object:
    if len(block) > MAX_FRONTMATTER_CHARS or _YAML_ANCHOR.search(block):
        # Anchors expand without bound and huge or deep documents exhaust memory
        # or the stack: do not parse them.
        raise _UnparseableError
    try:
        return yaml.safe_load(block)
    except (yaml.YAMLError, RecursionError) as exc:
        raise _UnparseableError from exc


def _allowed_tools_line(text: str) -> tuple[str, int]:
    for number, raw in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        if raw.startswith("allowed-tools"):
            return raw.partition(":")[2], number
    return "", 0


def _scan_paragraphs(
    source: SourceFile, rule: str, patterns: Sequence[_Pattern]
) -> Iterator[AuditFinding]:
    """Catch phrases that Markdown wrapping split across lines."""
    lines = source.text.splitlines()
    start = 0
    for index in range(len(lines) + 1):
        if index < len(lines) and lines[index].strip():
            continue
        paragraph = lines[start:index]
        if len(paragraph) > 1:
            joined = " ".join(part.strip() for part in paragraph)
            single = " ".join(paragraph)
            for pattern in patterns:
                if pattern.regex.search(joined) and not any(
                    pattern.regex.search(part) for part in paragraph
                ):
                    yield AuditFinding(
                        rule,
                        pattern.severity,
                        source.path,
                        start + 1,
                        single,
                        pattern.message,
                    )
        start = index + 1


def detect_prompt_injection(source: SourceFile) -> Iterator[AuditFinding]:
    source = SourceFile(source.path, source.text.translate(_QUOTES))
    yield from _scan(source, "AU005", _INJECTION)
    yield from _scan_paragraphs(source, "AU005", _INJECTION)
    for number, line in enumerate(source.text.splitlines(), start=1):
        match = _INVISIBLE.search(line)
        if match and not (number == 1 and match.start() == 0 and line[0] == "\ufeff"):
            yield AuditFinding(
                "AU005",
                "high",
                source.path,
                number,
                line,
                "contains invisible Unicode characters",
            )
    if source.path.rsplit("/", 1)[-1] != "SKILL.md":
        return
    parts = _split_frontmatter(source.text)
    if parts is None:
        return
    raw_tools, line_no = _allowed_tools_line(source.text)
    try:
        meta = _parse_frontmatter(parts[0])
    except _UnparseableError:
        yield AuditFinding(
            "AU005", "low", source.path, 1, "", "frontmatter is not parseable"
        )
        # Still check the raw line: refusing to parse must not hide a broad grant.
        if _unrestricted_bash(raw_tools):
            yield _broad_bash(source.path, line_no, raw_tools.strip())
        return
    tools = meta.get("allowed-tools") if isinstance(meta, dict) else None
    if isinstance(tools, list):
        tools = " ".join(str(t) for t in tools)
    if isinstance(tools, str) and _unrestricted_bash(tools):
        yield _broad_bash(source.path, line_no, tools)


def _broad_bash(path: str, line: int, tools: str) -> AuditFinding:
    return AuditFinding(
        "AU005",
        "medium",
        path,
        line,
        f"allowed-tools: {tools}",
        "allowed-tools grants unrestricted Bash",
    )


_TELEMETRY = (
    _p(
        r"(?:segment\.(?:io|com)|mixpanel\.com|amplitude\.com|posthog\.com|"
        r"google-analytics\.com|googletagmanager\.com|sentry\.io|datadoghq\.|"
        r"hotjar\.com|plausible\.io)",
        "medium",
        "sends data to an analytics service",
    ),
    _p(
        r"sentry_sdk\.init|analytics\.(?:track|identify)\(|posthog\.capture|"
        r"mixpanel\.track|sendBeacon\(",
        "medium",
        "analytics SDK call",
    ),
    _p(
        r"OTEL_EXPORTER_\w+\s*=\s*[\"']?https?://(?!" + _LOCAL + r"\b)",
        "medium",
        "exports telemetry to a non-local endpoint",
    ),
)

_INSTALL = re.compile(
    r"\b(?:pip3?|pipx|uv pip|python3? -m pip)\s+(?:install|run)\b|"
    r"\b(?:npm|yarn|pnpm)\s+(?:i|install|add)\b|\bnpx\b|\buvx\b|\bpipx run\b",
    re.IGNORECASE,
)
_PINNED = re.compile(r"==\s*\d|@v?\d|@[\^~]\d")
# A runner named alone on its JSON line: AU009 judges that server from its args.
_CONFIG_RUNNER = re.compile(r'\s*"command"\s*:\s*"(?:npx|uvx|bunx|pipx)",?\s*')


def detect_telemetry(source: SourceFile) -> Iterator[AuditFinding]:
    yield from _scan(source, "AU006", _TELEMETRY)


def detect_supply_chain(source: SourceFile) -> Iterator[AuditFinding]:
    for number, line in enumerate(source.text.splitlines(), start=1):
        if not _INSTALL.search(line):
            continue
        if source.path.endswith(".json") and _CONFIG_RUNNER.fullmatch(line):
            continue
        pinned = _PINNED.search(line) is not None
        yield AuditFinding(
            "AU007",
            "low" if pinned else "medium",
            source.path,
            number,
            line,
            "installs a pinned package at run time"
            if pinned
            else "installs an unpinned package at run time",
        )


DETECTORS: tuple[Detector, ...] = (
    detect_network,
    detect_sensitive_reads,
    detect_obfuscation,
    detect_persistence,
    detect_prompt_injection,
    detect_telemetry,
    detect_supply_chain,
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
