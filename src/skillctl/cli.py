"""Command line entry point. Parsing and output only; no business logic."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from skillctl.linter import lint_path
from skillctl.models import Finding
from skillctl.scaffold import ScaffoldError, create_skill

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
    lint = commands.add_parser("lint", help="check skills against rules SK001-SK010")
    lint.add_argument("path", nargs="?", default=".", type=Path)
    new = commands.add_parser("new", help="create a skill that passes lint")
    new.add_argument("plugin")
    new.add_argument("skill")
    new.add_argument("--root", type=Path, default=None)
    return parser


def _display(path: Path) -> str:
    try:
        relative = os.path.relpath(path)
    except ValueError:
        return str(path)
    return str(path) if relative.startswith("..") else relative


def _format(finding: Finding) -> str:
    return f"{_display(finding.path)}:{finding.line} {finding.rule} {finding.message}"


def main(argv: Sequence[str] | None = None) -> int:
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
    try:
        created = create_skill(args.root or Path.cwd(), args.plugin, args.skill)
    except ScaffoldError as exc:
        print(f"skillctl: {exc}", file=sys.stderr)
        return EXIT_USAGE
    for path in created:
        print(_display(path))
    return EXIT_OK
