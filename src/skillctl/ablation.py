"""Ablation: measure what each part of a skill is worth by removing it.

Each variant is a throwaway copy of the plugin with one part of ``SKILL.md``
removed. The original plugin is never modified.
"""

import json
import re
import shutil

# Only used to run the local claude CLI with a fixed argument list.
import subprocess  # nosec B404
import tempfile
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from skillctl.anatomy import Steps, read_anatomy
from skillctl.loader import parse_frontmatter
from skillctl.models import Document

PER_RUN_USD = 0.04
AGENT_MODEL = "claude-sonnet-5-5"
JUDGE_MODEL = "claude-haiku-5-5"
EVAL_TIMEOUT_SECONDS = 3600
COPY_IGNORE = shutil.ignore_patterns("results", ".git", "__pycache__")
NEEDS_BASH = re.compile(r"^tool:\s*[\"']?Bash\b", re.MULTILINE)


class AblationError(Exception):
    """Raised for user-facing problems; the message is safe to print."""


@dataclass(frozen=True)
class Variant:
    name: str
    skill_md: str
    drop_references: bool


@dataclass(frozen=True)
class EvalScore:
    score: float
    cost_usd: float


@dataclass(frozen=True)
class AblationPlan:
    """What an ablation would score and what it is expected to cost."""

    plugin_dir: Path
    skill: str
    variants: tuple[Variant, ...]
    cases: int
    runs: int
    estimate_usd: float
    max_total_usd: float

    @property
    def over_cap(self) -> bool:
        return self.estimate_usd > self.max_total_usd


class DeltaFromFull:
    """Score difference to the full skill, which has to be scored first."""

    def __init__(self) -> None:
        self._full: float | None = None

    def __call__(self, name: str, result: EvalScore) -> float | None:
        if name == "full":
            self._full = result.score
        return None if self._full is None else result.score - self._full


class Runner(Protocol):
    def __call__(
        self, plugin_dir: Path, runs: int, max_cost_usd: float
    ) -> EvalScore: ...


def _remove_lines(text: str, start: int, end: int) -> str:
    """Drop 1-based lines ``start`` up to (not including) ``end``."""
    lines = text.splitlines(keepends=True)
    return "".join(lines[: start - 1] + lines[end - 1 :])


def _refuse_broken_steps(steps: Steps) -> None:
    """Removing a step is only meaningful when every step heading is sound."""
    if not steps.problems:
        return
    first, *others = steps.problems
    more = f" (and {len(others)} more)" if others else ""
    raise AblationError(f"SKILL.md:{first.line} SK005 {first.message}{more}")


def build_variants(skill_md: str) -> list[Variant]:
    """One variant per step, plus error recovery, references and body.

    Raises ``AblationError`` when a step heading breaks SK005.
    """
    front = parse_frontmatter(skill_md)
    if front.data is None:
        return []
    anatomy = read_anatomy(Document(Path("SKILL.md"), skill_md, front))
    variants: list[Variant] = []
    if anatomy.steps is not None:
        _refuse_broken_steps(anatomy.steps)
        variants = [
            Variant(
                f"no-step-{step.number}",
                _remove_lines(skill_md, step.heading.number, step.end),
                False,
            )
            for step in anatomy.steps.steps
        ]
    recovery = anatomy.recovery
    if recovery is not None:
        text = _remove_lines(skill_md, recovery.line, recovery.end)
        variants.append(Variant("no-error-recovery", text, False))
    if "references/" in skill_md:
        variants.append(Variant("no-references", skill_md, True))
    header = "".join(skill_md.splitlines(keepends=True)[: front.end_line])
    variants.append(Variant("description-only", header, False))
    return variants


def materialize(plugin_dir: Path, skill: str, variant: Variant, dest: Path) -> Path:
    """Copy the plugin to ``dest`` with ``variant`` applied; return the copy."""
    source_skill = plugin_dir / "skills" / skill
    if not (source_skill / "SKILL.md").is_file():
        raise AblationError(f"skill '{skill}' not found in {plugin_dir}")
    copy = dest / plugin_dir.name
    shutil.copytree(plugin_dir, copy, symlinks=True, ignore=COPY_IGNORE)
    (copy / "skills" / skill / "SKILL.md").write_text(
        variant.skill_md, encoding="utf-8"
    )
    if variant.drop_references:
        shutil.rmtree(copy / "skills" / skill / "references", ignore_errors=True)
    for case in (copy / "evals").glob("*") if (copy / "evals").is_dir() else []:
        if case.is_dir() and _needs_bash(case):
            shutil.rmtree(case)
    return copy


def _needs_bash(case: Path) -> bool:
    """True when a grader of the case needs a Bash call, which ablation runs lack."""
    graders = case / "graders"
    if not graders.is_dir():
        return False
    return any(
        NEEDS_BASH.search(grader.read_text(encoding="utf-8"))
        for grader in graders.glob("*.md")
    )


def _runnable_cases(plugin_dir: Path) -> list[Path]:
    evals = plugin_dir / "evals"
    if not evals.is_dir():
        return []
    return [
        case
        for case in sorted(evals.iterdir())
        if case.name != "results"
        and (case / "prompt.md").is_file()
        and not _needs_bash(case)
    ]


def count_cases(plugin_dir: Path) -> int:
    """Cases an ablation run can score (cases that need Bash are left out)."""
    return len(_runnable_cases(plugin_dir))


def estimate_cost(
    variants: int, cases: int, runs: int, per_run_usd: float = PER_RUN_USD
) -> float:
    """Estimated spend: single-arm runs, ``per_run_usd`` each."""
    return variants * cases * runs * per_run_usd


def find_skill(root: Path, plugin: str, skill: str) -> Path:
    """Return the plugin directory that holds ``skill``, inside ``root``."""
    plugins_dir = (root / "plugins").resolve()
    plugin_dir = (plugins_dir / plugin).resolve()
    if not plugin_dir.is_relative_to(plugins_dir) or not plugin_dir.is_dir():
        raise AblationError(f"plugin '{plugin}' not found under {plugins_dir}")
    if not (plugin_dir / "skills" / skill / "SKILL.md").is_file():
        raise AblationError(f"skill '{skill}' not found in {plugin_dir}")
    return plugin_dir


def plan_ablation(
    plugin_dir: Path,
    skill: str,
    runs: int,
    max_total_usd: float,
    per_run_usd: float = PER_RUN_USD,
    only: Collection[str] | None = None,
) -> AblationPlan:
    """Select the variants and estimate the spend. Nothing is run.

    ``only`` limits the plan to the named variants (``full`` is a variant).
    """
    skill_md = (plugin_dir / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    variants = [Variant("full", skill_md, False), *build_variants(skill_md)]
    if only is not None:
        unknown = sorted(set(only) - {v.name for v in variants})
        if unknown:
            raise AblationError(f"unknown variant(s): {', '.join(unknown)}")
        variants = [v for v in variants if v.name in only]
    cases = count_cases(plugin_dir)
    return AblationPlan(
        plugin_dir,
        skill,
        tuple(variants),
        cases,
        runs,
        estimate_cost(len(variants), cases, runs, per_run_usd),
        max_total_usd,
    )


def execute_plan(
    plan: AblationPlan,
    runner: Runner,
    on_result: Callable[[str, EvalScore], None] | None = None,
) -> list[tuple[str, EvalScore]]:
    """Score every planned variant; refuse above the cap, stop when it is spent.

    ``on_result`` is called as each variant finishes, so finished results are
    never lost when a later variant fails.
    """
    if plan.over_cap:
        raise AblationError(
            f"estimate ${plan.estimate_usd:.2f} is above the cap "
            f"${plan.max_total_usd:.2f}; lower --runs or raise --max-cost-usd"
        )
    results: list[tuple[str, EvalScore]] = []
    spent = 0.0
    for variant in plan.variants:
        if spent >= plan.max_total_usd:
            break
        with tempfile.TemporaryDirectory() as scratch:
            copy = materialize(plan.plugin_dir, plan.skill, variant, Path(scratch))
            score = runner(copy, plan.runs, plan.max_total_usd - spent)
        spent += score.cost_usd
        results.append((variant.name, score))
        if on_result is not None:
            on_result(variant.name, score)
    return results


def run_ablation(
    plugin_dir: Path,
    skill: str,
    runs: int,
    max_total_usd: float,
    runner: Runner,
    per_run_usd: float = PER_RUN_USD,
    only: Collection[str] | None = None,
    on_result: Callable[[str, EvalScore], None] | None = None,
) -> list[tuple[str, EvalScore]]:
    """Plan and execute in one call."""
    plan = plan_ablation(plugin_dir, skill, runs, max_total_usd, per_run_usd, only)
    return execute_plan(plan, runner, on_result)


def claude_runner(
    plugin_dir: Path,
    runs: int,
    max_cost_usd: float,
    allow_tools: Sequence[str] = ("Write", "Edit"),
) -> EvalScore:
    """Run ``claude plugin eval`` on one plugin copy, without the baseline arm."""
    claude = shutil.which("claude")
    if claude is None:
        raise AblationError("the 'claude' command was not found on PATH")
    with tempfile.TemporaryDirectory() as scratch:
        result_path = Path(scratch) / "result.json"
        command = [
            claude,
            "plugin",
            "eval",
            str(plugin_dir),
            "--trust-plugin",
            "--ablation",
            "none",
            "--allow-tools",
            *allow_tools,
            "--runs",
            str(runs),
            "--model",
            AGENT_MODEL,
            "--judge-model",
            JUDGE_MODEL,
            "--max-cost-usd",
            f"{max_cost_usd:.2f}",
            "--no-publish",
            "--json",
            str(result_path),
        ]
        # A score below the threshold makes claude exit 1; the JSON still holds it.
        # Fixed argument list, no shell, no user-controlled command.
        subprocess.run(  # nosec B603
            command,
            check=False,
            capture_output=True,
            timeout=EVAL_TIMEOUT_SECONDS,
        )
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
            _raise_on_failed_runs(data)
            return EvalScore(
                float(data["aggregates"]["overallScore"]), float(data["costUsd"])
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise AblationError(f"no usable eval result ({exc})") from exc


def _raise_on_failed_runs(data: dict[str, object]) -> None:
    """A partial result or a run that errored is not a score of zero."""
    if data.get("partial"):
        raise AblationError(f"partial eval result: {data.get('partialReason')}")
    errors: list[str] = []
    cases = data.get("cases")
    for case in cases if isinstance(cases, list) else []:
        arms = case.get("arms", {}) if isinstance(case, dict) else {}
        for runs in arms.values() if isinstance(arms, dict) else []:
            for run in runs if isinstance(runs, list) else []:
                if isinstance(run, dict) and run.get("error"):
                    errors.append(str(run["error"]))
    if errors:
        raise AblationError(f"{len(errors)} eval runs failed, first: {errors[0]}")
