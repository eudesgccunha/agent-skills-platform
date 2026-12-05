"""Command line entry point. Parsing and output only; no business logic."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from skillctl.ablation import (
    AblationError,
    AblationPlan,
    DeltaFromFull,
    EvalScore,
    Runner,
    claude_runner,
    execute_plan,
    plan_ablation,
)
from skillctl.audit import AuditError, scan_directory
from skillctl.audit.configured import desktop_config_path
from skillctl.audit.configured_report import render_configured, scan_configured
from skillctl.audit.report import parse_allow, render_markdown
from skillctl.layout import LayoutError, find_skill
from skillctl.linter import lint_path
from skillctl.models import Finding
from skillctl.papercuts import (
    SCHEMA_VERSION,
    PapercutError,
    find_papercut,
    group_papercuts,
    load_papercuts,
    papercuts_home,
    promote,
)
from skillctl.scaffold import ScaffoldError, create_skill
from skillctl.telemetry import (
    TelemetryError,
    default_events_path,
    make_server,
    summarize,
)

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="skillctl", description="Lint and scaffold agent skills.")
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser("lint", help="check skills against rules SK001-SK012")
    lint.add_argument("path", nargs="?", default=".", type=Path)
    new = commands.add_parser("new", help="create a skill that passes lint")
    new.add_argument("plugin")
    new.add_argument("skill")
    new.add_argument("--root", type=Path, default=None)
    papercut = commands.add_parser("papercut", help="inspect recorded papercuts")
    actions = papercut.add_subparsers(dest="action", required=True)
    for action in ("list", "group", "promote"):
        sub = actions.add_parser(action)
        sub.add_argument("--home", type=Path, default=None)
        if action == "promote":
            sub.add_argument("id")
            sub.add_argument("--plugin", required=True)
            sub.add_argument("--name", default=None)
            sub.add_argument("--root", type=Path, default=None)
    ablate = commands.add_parser("ablate", help="measure parts of a skill by removal")
    ablate.add_argument("plugin")
    ablate.add_argument("skill")
    ablate.add_argument("--runs", type=int, default=3)
    ablate.add_argument("--max-cost-usd", type=float, default=8.0)
    ablate.add_argument("--run", action="store_true", help="spend money: run evals")
    ablate.add_argument("--only", default=None, help="comma-separated variant names")
    ablate.add_argument("--root", type=Path, default=None)
    audit = commands.add_parser(
        "audit", help="statically scan a third-party skill, plugin or MCP server"
    )
    audit.add_argument("target", type=Path, nargs="?")
    audit.add_argument(
        "--configured",
        action="store_true",
        help="judge the MCP servers configured on this machine, without starting them",
    )
    audit.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="RULE:path",
        help="ignore one rule in one file or server (repeatable)",
    )
    audit.add_argument("--output", type=Path, default=None, help="write report here")
    telemetry = commands.add_parser("telemetry", help="local skill usage telemetry")
    steps = telemetry.add_subparsers(dest="action", required=True)
    serve = steps.add_parser("serve", help="receive OTLP/HTTP JSON on loopback")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=4318)
    serve.add_argument("--out", type=Path, default=None)
    report = steps.add_parser("report", help="summarize recorded skill usage")
    report.add_argument("--file", type=Path, default=None)
    return parser


def _ablate(args: argparse.Namespace, runner: Runner) -> int:
    root = (args.root or Path.cwd()).resolve()
    try:
        only = frozenset(args.only.split(",")) if args.only else None
        plan = plan_ablation(
            find_skill(root, args.plugin, args.skill),
            args.skill,
            args.runs,
            args.max_cost_usd,
            only=only,
        )
        if not args.run:
            _print_dry_run(plan)
            return EXIT_OK
        delta_of = DeltaFromFull()

        def show(name: str, result: EvalScore) -> None:
            delta = delta_of(name, result)
            shown = "n/a" if delta is None else f"{delta:+.2f}"
            print(
                f"{name} score={result.score:.2f} delta={shown} "
                f"cost_usd={result.cost_usd:.2f}",
                flush=True,
            )

        execute_plan(plan, runner, on_result=show)
    except (AblationError, LayoutError) as exc:
        print(f"skillctl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK


def _print_dry_run(plan: AblationPlan) -> None:
    for variant in plan.variants:
        print(variant.name)
    print(
        f"dry run: {len(plan.variants)} variants x {plan.cases} cases x "
        f"{plan.runs} runs, estimate ${plan.estimate_usd:.2f}; pass --run to spend"
    )
    if plan.over_cap:
        print(
            f"warning: the estimate is above the cap ${plan.max_total_usd:.2f}; "
            "--run would refuse"
        )


def _scan_audit(args: argparse.Namespace) -> tuple[str, str]:
    """Run the requested audit. Returns the report text and the verdict."""
    if (args.target is None) != args.configured:
        raise AuditError("give a target directory or --configured, not both")
    allow = parse_allow(args.allow)
    if args.configured:
        home = Path.home()
        configured = scan_configured(home, desktop_config_path(home), allow)
        return render_configured(configured), configured.verdict
    target = args.target.resolve()
    if args.output is not None and args.output.resolve().is_relative_to(target):
        raise AuditError("--output must not be inside the target")
    report = scan_directory(target, allow)
    return render_markdown(report), report.verdict


def _audit(args: argparse.Namespace) -> int:
    try:
        text, verdict = _scan_audit(args)
    except AuditError as exc:
        print(f"skillctl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.output is None:
        print(text)
    else:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"skillctl: cannot write {args.output}: {exc}", file=sys.stderr)
            return EXIT_USAGE
    return EXIT_OK if verdict == "clean-by-scan" else EXIT_FINDINGS


def _telemetry(args: argparse.Namespace) -> int:
    if args.action == "report":
        for usage in summarize(args.file or default_events_path()):
            triggers = ",".join(f"{k}={v}" for k, v in sorted(usage.by_trigger.items()))
            print(
                f"{usage.skill} activations={usage.activations} "
                f"cost_usd={usage.cost_usd:.4f} tokens={usage.tokens} "
                f"triggers={triggers}"
            )
        return EXIT_OK
    out = args.out or default_events_path()
    try:
        server = make_server(args.host, args.port, out)
    except TelemetryError as exc:
        print(f"skillctl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    print(f"listening on {args.host}:{server.server_address[1]}, writing {out}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover - interactive stop
        pass
    finally:
        server.server_close()
    return EXIT_OK


def _papercut(args: argparse.Namespace) -> int:
    papercuts = load_papercuts(papercuts_home(args.home))
    unknown = sum(p.schema_version != SCHEMA_VERSION for p in papercuts)
    if unknown:
        print(
            f"skillctl: warning: {unknown} record(s) with an unknown "
            "schema_version; they may be read only in part",
            file=sys.stderr,
        )
    if args.action == "list":
        for p in papercuts:
            print(f"{p.id} {p.created_at} {p.kind} {p.ref} {p.signature}")
    elif args.action == "group":
        for g in group_papercuts(papercuts):
            print(
                f"{g.count} {g.ref} {g.signature} "
                f"blocked={g.blocked} last={g.last_seen}"
            )
    else:
        try:
            item = find_papercut(papercuts, args.id)
            draft = promote(item, args.root or Path.cwd(), args.plugin, args.name)
        except PapercutError as exc:
            print(f"skillctl: {exc}", file=sys.stderr)
            return EXIT_USAGE
        print(_display(draft))
    return EXIT_OK


def _display(path: Path) -> str:
    try:
        relative = os.path.relpath(path)
    except ValueError:
        return str(path)
    return str(path) if relative.startswith("..") else relative


def _format(finding: Finding) -> str:
    return f"{_display(finding.path)}:{finding.line} {finding.rule} {finding.message}"


def main(argv: Sequence[str] | None = None, runner: Runner | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_USAGE
    if args.command == "lint":
        if not args.path.is_dir():
            print(f"skillctl: '{args.path}' is not a directory", file=sys.stderr)
            return EXIT_USAGE
        findings = lint_path(args.path)
        for finding in findings:
            print(_format(finding))
        return EXIT_FINDINGS if findings else EXIT_OK
    if args.command == "papercut":
        return _papercut(args)
    if args.command == "ablate":
        return _ablate(args, runner or claude_runner)
    if args.command == "audit":
        return _audit(args)
    if args.command == "telemetry":
        return _telemetry(args)
    try:
        created = create_skill(args.root or Path.cwd(), args.plugin, args.skill)
    except ScaffoldError as exc:
        print(f"skillctl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    for path in created:
        print(_display(path))
    return EXIT_OK
