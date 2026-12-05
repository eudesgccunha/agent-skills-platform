"""AU009: judge how an MCP config starts or reaches a server. Reads text only."""

import ipaddress
import json
import re
import shlex
from collections.abc import Iterator
from urllib.parse import urlsplit

from skillctl.audit.models import AuditFinding, Severity
from skillctl.audit.walk import SourceFile

_Judgement = tuple[Severity, str, str]  # severity, message, detail

_SHELLS = frozenset(
    {
        "sh",
        "bash",
        "zsh",
        "dash",
        "fish",
        "ksh",
        "csh",
        "cmd",
        "powershell",
        "pwsh",
        "mshta",
    }
)
_INLINE_FLAGS = {
    "python": ("-c",),
    "python3": ("-c",),
    "py": ("-c",),
    "node": ("-e", "--eval", "-p", "--print", "-pe"),
    "php": ("-r",),
    "osascript": ("-e",),
    "bun": ("-e", "--eval"),
    "deno": ("eval",),
    "ruby": ("-e",),
    "perl": ("-e", "-E"),
    "npx": ("-c", "--call"),
}
_RUNNERS = frozenset({"npx", "uvx", "bunx", "pipx"})
_PACKAGE_OPTIONS = frozenset({"-p", "--package", "--from", "--spec"})
_EXTRA_OPTIONS = frozenset({"--with"})
_REGISTRY_OPTIONS = frozenset(
    {"--registry", "--index", "--index-url", "--extra-index-url", "--default-index"}
)
_VALUE_OPTIONS = _REGISTRY_OPTIONS | {"--python"}
_REGISTRY_ENV = re.compile(
    r"npm_config_registry|(?:uv|pip)_(?:extra_|default_)?index(?:_url)?",
    re.IGNORECASE,
)
_SUBCOMMAND_RUNNERS = {
    "pnpm": ("dlx",),
    "yarn": ("dlx",),
    "npm": ("exec", "x"),
    "bun": ("x",),
}
_WRAPPERS = frozenset({"env", "nohup", "nice", "timeout", "sudo", "busybox", "setsid"})
_WRAPPER_VALUES = frozenset(
    {"-u", "-g", "-n", "-C", "--user", "--group", "--chdir", "--unset"}
)
_UV_VALUES = _REGISTRY_OPTIONS | {"--with", "--python", "--directory", "--project"}
_DURATION = re.compile(r"\d+(?:\.\d+)?[smhd]?")
_PYTHON_CLUSTER = re.compile(r"-[bBdEiIOPqsSuvx]*c")
_JSON_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"?')
_EXACT = re.compile(
    r"(?:@[\w.-]+/)?[\w.-]+(?:\[[\w,.-]*\])?"
    r"(?:@v?\d+\.\d+\.\d+(?:[-+][\w.+-]*)?|==\d[\w.+!-]*)"
)
_DIGEST = re.compile(r"[^=]+@sha256:[0-9a-f]{64}")
_GIT_PATH = re.compile(r"(?:^|[/\\=\s])\.git[/\\]")
_DEFAULT = re.compile(r"\$\{\w+:-([^{}]*)\}")
_CREDENTIAL_KEY = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|AUTHORIZATION", re.IGNORECASE)
_PAIR = re.compile(r'"([^"\\]*)"\s*:\s*"((?:[^"\\\n]|\\.)*)"')
_MIN_SECRET = 4


def _is_vscode(path: str) -> bool:
    return f"/{path}".endswith("/.vscode/mcp.json")


def is_mcp_config(source: SourceFile) -> bool:
    if not source.path.endswith(".json"):
        return False
    name = source.path.rsplit("/", 1)[-1]
    return (
        name == ".mcp.json" or _is_vscode(source.path) or '"mcpServers"' in source.text
    )


def credential_literals(source: SourceFile) -> tuple[str, ...]:
    """Literal credential values of an MCP config, as written in the file."""
    if not is_mcp_config(source):
        return ()
    return tuple(
        value
        for key, value in _PAIR.findall(source.text)
        if _CREDENTIAL_KEY.search(key) and "${" not in value
        if len(value) >= _MIN_SECRET
    )


def _expand(text: str) -> str:
    """Judge `${VAR:-default}` by its default: that is what runs when unset."""
    return _DEFAULT.sub(r"\1", text)


def _program(command: str) -> str:
    name = re.split(r"[/\\]", command)[-1].lower()
    name = re.sub(r"\.(?:exe|cmd|bat)$", "", name)
    if name == "nodejs":
        return "node"
    return "python" if re.fullmatch(r"python[\d.]*", name) else name


def _wrapped(args: list[str], values: frozenset[str]) -> int:
    """Index of the program a wrapper starts, or `len(args)`."""
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in values:
            index += 2
        elif arg.startswith("-") or "=" in arg or _DURATION.fullmatch(arg):
            index += 1
        else:
            break
    return min(index, len(args))


def _split_string(args: list[str]) -> list[str]:
    """Expand `env -S "prog args"` into the words env would run."""
    for index, arg in enumerate(args):
        if arg in ("-S", "--split-string"):
            try:
                words = shlex.split(" ".join(args[index + 1 : index + 2]))
            except ValueError:
                return args
            return args[:index] + words + args[index + 2 :]
    return args


def _unwrap(command: str, args: list[str]) -> tuple[str, list[str]]:
    """Look through wrappers to the program that really starts."""
    while True:
        program = _program(command)
        if program == "uv" and args[:1] == ["run"]:
            rest, values = args[1:], _UV_VALUES
        elif program in _WRAPPERS:
            rest = _split_string(args) if program == "env" else args
            values = _WRAPPER_VALUES
        else:
            return command, args
        start = _wrapped(rest, values)
        if start == len(rest):
            return command, args
        command, args = rest[start], rest[start + 1 :]


def _is_inline(program: str, arg: str) -> bool:
    flags = _INLINE_FLAGS.get(program, ())
    if arg in flags or (arg.startswith("--") and arg.partition("=")[0] in flags):
        return True
    return program == "python" and _PYTHON_CLUSTER.fullmatch(arg) is not None


_SECRET_OPTION = re.compile(r"key|token|secret|pass|auth|cred|^--pat$", re.IGNORECASE)


def _is_secret_option(option: str) -> bool:
    return option.startswith("-") and _SECRET_OPTION.search(option) is not None


def _redact(spec: str) -> str:
    """A url spec keeps scheme and host: the rest can carry a token."""
    if "://" not in spec:
        return spec
    try:
        parts = urlsplit(spec)
        return f"{parts.scheme}://{parts.hostname or ''}"
    except ValueError:
        return "<url>"


def _packages(runner: str, args: list[str]) -> list[str]:
    """The package specs a runner would fetch."""
    named: list[str] = []
    extras: list[str] = []
    positional = ""
    rest = iter(args[1:] if runner == "pipx" and args[:1] == ["run"] else args)
    for arg in rest:
        option, has_value, value = arg.partition("=")
        if option in _PACKAGE_OPTIONS | _EXTRA_OPTIONS:
            target = named if option in _PACKAGE_OPTIONS else extras
            target.append(value if has_value else next(rest, ""))
        elif option in _VALUE_OPTIONS or _is_secret_option(option):
            if not has_value:
                next(rest, "")
        elif not arg.startswith("-"):
            positional = arg
            break
    return (named or [positional]) + extras


def _is_unpinned_container(program: str, args: list[str]) -> bool:
    if program not in ("docker", "podman") or "run" not in args:
        return False
    return not any(_DIGEST.fullmatch(a) for a in args)


def _basename(command: str) -> str:
    """The file name of the first word: the rest can carry arguments."""
    words = command.split()
    return re.split(r"[/\\]", words[0])[-1] if words else ""


def _shown(outer: str, program: str) -> str:
    """Name the program without copying argument text.

    A wrapper can mistake an option value for the program it starts, so the
    inner name is shown only when it is one the rule knows.
    """
    known = _SHELLS | _INLINE_FLAGS.keys() | {"deno", "docker", "podman"}
    first = _basename(outer)
    if program in known and program != _program(_basename(outer)):
        return f"{first} {program}"
    return first


def _judge_command(command: str, args: list[str]) -> _Judgement:
    outer = _expand(command)
    command, args = _unwrap(outer, [_expand(a) for a in args])
    program = _program(command)
    shown = _shown(outer, program)
    if any(_GIT_PATH.search(part) for part in (command, *args)):
        return "high", "launch command points into .git", shown
    if program in _SHELLS:
        return "high", "launches a shell", shown
    if any(_is_inline(program, a) for a in args):
        return "high", "launches inline code", shown
    if program == "deno" and any(a.startswith(("http://", "https://")) for a in args):
        return "high", "runs remote code", shown
    if args[:1] and args[0] in _SUBCOMMAND_RUNNERS.get(program, ()):
        program, args = "npx", args[1:]
    if program in _RUNNERS:
        packages = _packages(program, args)
        detail = " ".join([shown, *map(_redact, packages)])
        if all(_EXACT.fullmatch(p) for p in packages):
            return "low", "runs a pinned package on connect", detail
        return "medium", "runs a package with no exact version", detail
    if _is_unpinned_container(program, args):
        return "medium", "runs a container image with no digest", shown
    return "low", "runs local code on connect", shown


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


def _judge_url(url: str) -> Iterator[_Judgement]:
    try:
        parts = urlsplit(_expand(url))
        host = parts.hostname or ""
    except ValueError:
        yield "medium", "connects to a url that cannot be parsed", ""
        return
    if _is_local(host):
        return
    detail = f"{parts.scheme}://{host}"
    if parts.scheme in ("http", "ws"):
        yield "high", "connects to a remote server without encryption", detail
    else:
        yield "medium", "connects to a remote server", detail


class _BadConfigError(Exception):
    """The config does not have the documented shape."""


def _judge_server(entry: object) -> list[_Judgement]:
    if not isinstance(entry, dict):
        raise _BadConfigError
    found: list[_Judgement] = []
    command, url = entry.get("command"), entry.get("url")
    if command is not None:
        args = entry.get("args", [])
        if not isinstance(command, str) or not isinstance(args, list):
            raise _BadConfigError
        words = [str(a) for a in args]
        found.append(_judge_command(command, words))
        env = entry.get("env")
        names = [str(k) for k in env] if isinstance(env, dict) else []
        if any(w.partition("=")[0] in _REGISTRY_OPTIONS for w in words) or any(
            _REGISTRY_ENV.fullmatch(n) for n in names
        ):
            found.append(("medium", "uses a custom package registry", ""))
    if url is not None:
        if not isinstance(url, str):
            raise _BadConfigError
        found.extend(_judge_url(url))
    if command is None and url is None:
        raise _BadConfigError
    if "headersHelper" in entry:
        found.append(("medium", "runs a helper command to build headers", ""))
    for field in ("env", "headers"):
        values = entry.get(field, {})
        if not isinstance(values, dict):
            raise _BadConfigError
        for key, value in values.items():
            literal = isinstance(value, str) and value and "${" not in value
            if literal and _CREDENTIAL_KEY.search(str(key)):
                found.append(("medium", "holds a literal credential", f"{field}.{key}"))
    return found


def _reference(target: str) -> _Judgement:
    """A `mcpServers` string: a bundle, or a file that holds the servers."""
    if target.startswith(("http://", "https://")) or target.endswith((".mcpb", ".dxt")):
        return "medium", "loads a server bundle", ""
    return "medium", "declares servers in another file", target


def reference_finding(path: str, target: str) -> AuditFinding:
    """AU009 for a `mcpServers` string."""
    return _finding(path, 0, "", _reference(target))


def split_declared(declared: object) -> tuple[list[tuple[str, object]], list[str]]:
    """Inline servers and references: a map, a path, or a list of either.

    Raises `ValueError` for any other shape.
    """
    servers: list[tuple[str, object]] = []
    references: list[str] = []
    for item in declared if isinstance(declared, list) and declared else [declared]:
        if isinstance(item, dict):
            servers.extend(item.items())
        elif isinstance(item, str):
            references.append(item)
        else:
            raise ValueError("unsupported mcpServers shape")
    return servers, references


def _servers(source: SourceFile) -> tuple[list[tuple[str, object]], list[str]]:
    try:
        data = json.loads(source.text.removeprefix("\ufeff"))
        key = "servers" if _is_vscode(source.path) else "mcpServers"
        return split_declared(data.get(key) if isinstance(data, dict) else None)
    except (ValueError, RecursionError) as exc:
        raise _BadConfigError from exc


def _name_lines(source: SourceFile) -> dict[str, int]:
    """First line of every quoted string, built in one pass over the file."""
    found: dict[str, int] = {}
    for number, line in enumerate(source.text.splitlines(), start=1):
        for quoted in _JSON_STRING.findall(line):
            found.setdefault(quoted, number)
    return found


def _finding(path: str, line: int, label: str, j: _Judgement) -> AuditFinding:
    severity, message, detail = j
    snippet = ": ".join(part for part in (label, detail) if part)
    return AuditFinding("AU009", severity, path, line, snippet, message)


def unparseable(path: str, line: int) -> AuditFinding:
    return AuditFinding("AU009", "medium", path, line, "", "unparseable MCP config")


def judge_entry(path: str, line: int, label: str, entry: object) -> list[AuditFinding]:
    """AU009 findings for one server entry. Copies no credential value."""
    try:
        judgements = _judge_server(entry)
    except _BadConfigError:
        return [unparseable(path, line)]
    return [_finding(path, line, label, j) for j in judgements]


def detect_mcp_config(source: SourceFile) -> Iterator[AuditFinding]:
    if not is_mcp_config(source):
        return
    try:
        servers, references = _servers(source)
    except _BadConfigError:
        yield unparseable(source.path, 1)
        return
    for reference in references:
        yield _finding(source.path, 1, "", _reference(reference))
    lines = _name_lines(source)
    for name, entry in servers:
        yield from judge_entry(source.path, lines.get(json.dumps(name), 1), name, entry)
