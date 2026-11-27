"""Runs the registered rules over a workspace."""

from collections.abc import Sequence
from pathlib import Path

from skillctl.loader import load_workspace
from skillctl.models import Finding, Workspace
from skillctl.rules import ALL_RULES, Rule


def lint(workspace: Workspace, rules: Sequence[Rule] = ALL_RULES) -> list[Finding]:
    findings = [f for rule in rules for f in rule.check(workspace)]
    return sorted(findings, key=lambda f: (str(f.path), f.line, f.rule))


def lint_path(path: Path) -> list[Finding]:
    return lint(load_workspace(path))
