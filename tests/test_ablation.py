import hashlib
import os
import stat
from pathlib import Path

import pytest
import support

from skillctl import ablation
from skillctl.ablation import (
    AblationError,
    DeltaFromFull,
    EvalScore,
    Variant,
    build_variants,
    claude_runner,
    count_cases,
    estimate_cost,
    materialize,
    plan_ablation,
    run_ablation,
)
from skillctl.cli import main

WITH_REFERENCES = support.VALID_SKILL_MD + "\nSee `references/guide.md`.\n"


def names(variants: list[Variant]) -> list[str]:
    return [v.name for v in variants]


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def make_plugin(tmp_path: Path, *, references: bool = False) -> Path:
    skill_md = WITH_REFERENCES if references else support.VALID_SKILL_MD
    skill_dir = support.write_skill(tmp_path, plugin="k8s", skill_md=skill_md)
    if references:
        (skill_dir / "references").mkdir()
        (skill_dir / "references" / "guide.md").write_text("guide\n", encoding="utf-8")
    plugin_dir = tmp_path / "plugins" / "k8s"
    for case in ("one", "two"):
        (plugin_dir / "evals" / case).mkdir(parents=True)
        (plugin_dir / "evals" / case / "prompt.md").write_text("hi\n", encoding="utf-8")
    (plugin_dir / "evals" / "results" / "old").mkdir(parents=True)
    (plugin_dir / "evals" / "results" / "old" / "prompt.md").write_text(
        "x", encoding="utf-8"
    )
    return plugin_dir


def test_variants_cover_every_step() -> None:
    variants = build_variants(support.VALID_SKILL_MD)
    assert names(variants) == [
        "no-step-1",
        "no-step-2",
        "no-error-recovery",
        "description-only",
    ]


def test_references_variant_only_when_referenced() -> None:
    assert "no-references" in names(build_variants(WITH_REFERENCES))
    assert "no-references" not in names(build_variants(support.VALID_SKILL_MD))
    [variant] = [
        v for v in build_variants(WITH_REFERENCES) if v.name == "no-references"
    ]
    assert variant.skill_md == WITH_REFERENCES
    assert variant.drop_references is True


def test_no_step_removes_only_that_step() -> None:
    variants = {v.name: v for v in build_variants(support.VALID_SKILL_MD)}
    text = variants["no-step-1"].skill_md
    assert "### 1." not in text
    assert "touch out.txt" not in text
    assert "### 2. Check the file" in text
    assert "## Error recovery" in text


def test_no_error_recovery_removes_section() -> None:
    variants = {v.name: v for v in build_variants(support.VALID_SKILL_MD)}
    text = variants["no-error-recovery"].skill_md
    assert "## Error recovery" not in text
    assert "File missing" not in text
    assert "### 2. Check the file" in text


def test_description_only_keeps_frontmatter() -> None:
    variants = {v.name: v for v in build_variants(support.VALID_SKILL_MD)}
    text = variants["description-only"].skill_md
    assert text.startswith("---\nname: demo\n")
    assert text.endswith("---\n")
    assert "## Steps" not in text


def test_headings_inside_code_fences_are_not_steps() -> None:
    text = support.VALID_SKILL_MD.replace(
        "Run `cat out.txt`.", "```\n### 9. not a step\n```"
    )
    assert "no-step-9" not in names(build_variants(text))
    assert (
        "### 9. not a step"
        in {v.name: v for v in build_variants(text)}["no-step-1"].skill_md
    )


def test_skill_without_sections_gets_only_description_only() -> None:
    text = "---\nname: demo\ndescription: x\n---\n\nJust prose.\n"
    assert names(build_variants(text)) == ["description-only"]


def test_invalid_frontmatter_gets_no_description_only() -> None:
    assert build_variants("no frontmatter\n") == []


def test_materialize_leaves_original_untouched(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    before = tree_hash(plugin_dir)
    variant = Variant("no-step-1", "---\nname: demo\n---\nchanged\n", False)
    copy = materialize(plugin_dir, "demo", variant, tmp_path / "out")
    assert tree_hash(plugin_dir) == before
    assert (
        (copy / "skills/demo/SKILL.md")
        .read_text(encoding="utf-8")
        .endswith("changed\n")
    )
    assert (copy / "evals/one/prompt.md").is_file()
    assert not (copy / "evals/results").exists()


def test_materialize_drops_references_in_copy_only(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path, references=True)
    variant = Variant("no-references", WITH_REFERENCES, True)
    copy = materialize(plugin_dir, "demo", variant, tmp_path / "out")
    assert not (copy / "skills/demo/references").exists()
    assert (plugin_dir / "skills/demo/references/guide.md").is_file()


def test_materialize_does_not_follow_symlinks(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    secret = tmp_path / "outside.txt"
    secret.write_text("outside", encoding="utf-8")
    (plugin_dir / "link.txt").symlink_to(secret)
    copy = materialize(
        plugin_dir,
        "demo",
        Variant("v", "---\nname: demo\n---\n", False),
        tmp_path / "out",
    )
    assert (copy / "link.txt").is_symlink()


def test_materialize_missing_skill(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    with pytest.raises(AblationError, match="skill 'nope'"):
        materialize(plugin_dir, "nope", Variant("v", "x", False), tmp_path / "out")


def test_count_cases_ignores_results(tmp_path: Path) -> None:
    assert count_cases(make_plugin(tmp_path)) == 2


def test_estimate_cost() -> None:
    assert estimate_cost(variants=9, cases=6, runs=3) == pytest.approx(6.48)
    assert estimate_cost(variants=1, cases=1, runs=1, per_run_usd=1.5) == 1.5


class FakeRunner:
    def __init__(self, scores: list[float], cost: float = 0.1) -> None:
        self.scores = scores
        self.cost = cost
        self.calls: list[Path] = []

    def __call__(self, plugin_dir: Path, runs: int, max_cost_usd: float) -> EvalScore:
        self.calls.append(plugin_dir)
        assert plugin_dir.is_dir()
        return EvalScore(self.scores[len(self.calls) - 1], self.cost)


def test_run_refuses_when_estimate_exceeds_cap(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    runner = FakeRunner([1.0] * 10)
    with pytest.raises(AblationError, match="estimate"):
        run_ablation(plugin_dir, "demo", runs=3, max_total_usd=0.1, runner=runner)
    assert runner.calls == []


def test_run_returns_scores_with_full_first_and_cleans_up(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    runner = FakeRunner([1.0, 0.9, 0.8, 1.0, 0.5])
    results = run_ablation(
        plugin_dir, "demo", runs=1, max_total_usd=5, runner=runner, per_run_usd=0.01
    )
    assert [name for name, _ in results] == [
        "full",
        "no-step-1",
        "no-step-2",
        "no-error-recovery",
        "description-only",
    ]
    assert [score.score for _, score in results] == [1.0, 0.9, 0.8, 1.0, 0.5]
    assert all(not path.exists() for path in runner.calls)


def test_run_stops_when_budget_is_spent(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    runner = FakeRunner([1.0] * 5, cost=5.0)
    results = run_ablation(
        plugin_dir, "demo", runs=1, max_total_usd=8, runner=runner, per_run_usd=0.001
    )
    assert len(results) == 2


def fake_claude(directory: Path, payload: dict[str, object], exit_code: int) -> None:
    script = directory / "claude"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "args = sys.argv[1:]\n"
        "path = args[args.index('--json') + 1]\n"
        f"open(path, 'w').write(json.dumps({payload!r}))\n"
        f"sys.exit({exit_code})\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)


def test_claude_runner_reads_score_and_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_claude(
        bin_dir, {"aggregates": {"overallScore": 0.75}, "costUsd": 0.5}, exit_code=1
    )
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    score = claude_runner(tmp_path, runs=2, max_cost_usd=1.0)
    assert score == EvalScore(0.75, 0.5)


def test_claude_runner_errors_without_claude(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(AblationError, match="claude"):
        claude_runner(tmp_path, runs=1, max_cost_usd=1.0)


def test_claude_runner_errors_on_bad_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_claude(bin_dir, {"unexpected": 1}, exit_code=0)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    with pytest.raises(AblationError, match="result"):
        claude_runner(tmp_path, runs=1, max_cost_usd=1.0)


def test_cli_default_is_dry_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_plugin(tmp_path)

    def boom(*args: object, **kwargs: object) -> EvalScore:
        raise AssertionError("dry run must not call the runner")

    assert main(["ablate", "k8s", "demo", "--root", str(tmp_path)], runner=boom) == 0
    out = capsys.readouterr().out
    assert "no-step-1" in out
    assert "estimate" in out and "dry run" in out


def test_cli_run_prints_table_with_deltas(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_plugin(tmp_path)
    runner = FakeRunner([1.0, 0.9, 1.0, 1.0, 0.5])
    argv = ["ablate", "k8s", "demo", "--root", str(tmp_path), "--run", "--runs", "1"]
    assert main(argv, runner=runner) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "full score=1.00 delta=+0.00" in lines[0]
    assert any("no-step-1 score=0.90 delta=-0.10" in line for line in lines)


def test_cli_errors_exit_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_plugin(tmp_path)
    assert main(["ablate", "nope", "demo", "--root", str(tmp_path)]) == 2
    assert "plugin 'nope'" in capsys.readouterr().err
    assert main(["ablate", "k8s", "Bad Name", "--root", str(tmp_path)]) == 2
    assert "invalid" in capsys.readouterr().err
    cap = [
        "ablate",
        "k8s",
        "demo",
        "--root",
        str(tmp_path),
        "--run",
        "--max-cost-usd",
        "0.01",
    ]
    assert main(cap) == 2
    assert "estimate" in capsys.readouterr().err


def test_module_exposes_defaults() -> None:
    assert ablation.PER_RUN_USD == 0.04


def add_bash_case(plugin_dir: Path) -> None:
    case = plugin_dir / "evals" / "needs-bash"
    (case / "graders").mkdir(parents=True)
    (case / "prompt.md").write_text("hi\n", encoding="utf-8")
    (case / "graders" / "ran.md").write_text(
        "---\ntype: tool_used\ntool: Bash\n---\n", encoding="utf-8"
    )


def test_cases_that_need_bash_are_not_counted(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    add_bash_case(plugin_dir)
    assert count_cases(plugin_dir) == 2


def test_materialize_leaves_out_cases_that_need_bash(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    add_bash_case(plugin_dir)
    variant = Variant("v", "---\nname: demo\n---\n", False)
    copy = materialize(plugin_dir, "demo", variant, tmp_path / "out")
    assert not (copy / "evals" / "needs-bash").exists()
    assert (copy / "evals" / "one" / "prompt.md").is_file()
    assert (plugin_dir / "evals" / "needs-bash" / "prompt.md").is_file()


def run_with_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: dict[str, object]
) -> EvalScore:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_claude(bin_dir, payload, exit_code=2)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return claude_runner(tmp_path, runs=1, max_cost_usd=1.0)


def test_claude_runner_rejects_partial_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {
        "aggregates": {"overallScore": 0.0},
        "costUsd": 0.0,
        "partial": True,
        "partialReason": "credential rejected",
    }
    with pytest.raises(AblationError, match="credential rejected"):
        run_with_payload(tmp_path, monkeypatch, payload)


def test_claude_runner_rejects_runs_that_errored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {
        "aggregates": {"overallScore": 0.0},
        "costUsd": 0.0,
        "partial": False,
        "cases": [
            {
                "name": "basic",
                "arms": {
                    "with": [{"error": "API error: usage limit"}, {"error": None}]
                },
            }
        ],
    }
    with pytest.raises(AblationError, match="usage limit"):
        run_with_payload(tmp_path, monkeypatch, payload)


def test_claude_runner_accepts_clean_results_with_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {
        "aggregates": {"overallScore": 1.0},
        "costUsd": 0.2,
        "partial": False,
        "cases": [{"name": "basic", "arms": {"with": [{"error": None}]}}],
    }
    assert run_with_payload(tmp_path, monkeypatch, payload) == EvalScore(1.0, 0.2)


def test_run_reports_each_result_as_it_completes(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    seen: list[str] = []
    runner = FakeRunner([1.0, 0.9, 0.8, 1.0, 0.5])
    run_ablation(
        plugin_dir,
        "demo",
        runs=1,
        max_total_usd=5,
        runner=runner,
        per_run_usd=0.01,
        on_result=lambda name, score: seen.append(name),
    )
    assert seen[0] == "full"
    assert len(seen) == 5


def test_results_survive_a_failing_variant(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    seen: list[str] = []

    def runner(plugin_dir: Path, runs: int, max_cost_usd: float) -> EvalScore:
        if seen:
            raise AblationError("eval runs failed")
        return EvalScore(1.0, 0.1)

    with pytest.raises(AblationError):
        run_ablation(
            plugin_dir,
            "demo",
            runs=1,
            max_total_usd=5,
            runner=runner,
            per_run_usd=0.01,
            on_result=lambda name, score: seen.append(name),
        )
    assert seen == ["full"]


def test_only_limits_variants_and_estimate(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    runner = FakeRunner([0.9, 0.8])
    results = run_ablation(
        plugin_dir,
        "demo",
        runs=1,
        max_total_usd=0.2,
        runner=runner,
        per_run_usd=0.04,
        only=frozenset({"no-step-2", "description-only"}),
    )
    assert [name for name, _ in results] == ["no-step-2", "description-only"]


def test_only_rejects_unknown_variants(tmp_path: Path) -> None:
    plugin_dir = make_plugin(tmp_path)
    with pytest.raises(AblationError, match="unknown variant"):
        run_ablation(
            plugin_dir,
            "demo",
            runs=1,
            max_total_usd=5,
            runner=FakeRunner([1.0]),
            only=frozenset({"nope"}),
        )


def test_cli_only_prints_results_without_baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_plugin(tmp_path)
    monkeypatch.setattr("skillctl.cli.claude_runner", FakeRunner([0.5, 0.7]))
    argv = ["ablate", "k8s", "demo", "--root", str(tmp_path), "--run", "--runs", "1"]
    assert main([*argv, "--only", "no-step-1,no-step-2"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("no-step-1 score=0.50 delta=n/a")


def test_cli_prints_finished_variants_before_a_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_plugin(tmp_path)
    calls: list[int] = []

    def runner(plugin_dir: Path, runs: int, max_cost_usd: float) -> EvalScore:
        calls.append(1)
        if len(calls) == 2:
            raise AblationError("usage limit")
        return EvalScore(1.0, 0.1)

    monkeypatch.setattr("skillctl.cli.claude_runner", runner)
    argv = ["ablate", "k8s", "demo", "--root", str(tmp_path), "--run", "--runs", "1"]
    assert main(argv) == 2
    captured = capsys.readouterr()
    assert "full score=1.00" in captured.out
    assert "usage limit" in captured.err


@pytest.mark.parametrize("heading", ["###  1. Create the file", "###\t1.\tCreate"])
def test_every_step_lint_accepts_gets_a_variant(heading: str) -> None:
    text = support.VALID_SKILL_MD.replace("### 1. Create the file", heading)
    assert names(build_variants(text))[:2] == ["no-step-1", "no-step-2"]


@pytest.mark.parametrize(
    ("heading", "message"),
    [
        ("### Notes", "step heading must look like '### 1. <objective>'"),
        ("### 1.", "step heading must look like '### 1. <objective>'"),
        ("  ### 1. Create the file", "expected step 1 but found step 2"),
        ("### 2. Create the file", "expected step 1 but found step 2"),
    ],
)
def test_broken_steps_are_refused(heading: str, message: str) -> None:
    text = support.VALID_SKILL_MD.replace("### 1. Create the file", heading)
    with pytest.raises(AblationError, match=rf"SKILL\.md:\d+ SK005 {message}"):
        build_variants(text)


def test_refusal_counts_the_other_problems() -> None:
    text = support.VALID_SKILL_MD.replace("### 1.", "### 5.").replace(
        "### 2.", "### 7."
    )
    with pytest.raises(AblationError, match=r"SKILL\.md:8 SK005 .*\(and 1 more\)"):
        build_variants(text)


@pytest.mark.parametrize("extra", [[], ["--run"]])
def test_cli_refuses_broken_steps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    plugin_dir = make_plugin(tmp_path)
    skill_md = plugin_dir / "skills" / "demo" / "SKILL.md"
    broken = support.VALID_SKILL_MD.replace("### 2.", "### 7.")
    skill_md.write_text(broken, encoding="utf-8")
    code = main(["ablate", "k8s", "demo", "--root", str(tmp_path), *extra])
    assert code == 2
    assert "SKILL.md:14 SK005" in capsys.readouterr().err


def test_plan_selects_variants_and_estimates_them(tmp_path: Path) -> None:
    plan = plan_ablation(
        make_plugin(tmp_path),
        "demo",
        runs=1,
        max_total_usd=0.01,
        per_run_usd=0.04,
        only=frozenset({"no-step-1"}),
    )
    assert [v.name for v in plan.variants] == ["no-step-1"]
    assert plan.estimate_usd == pytest.approx(0.08)
    assert plan.over_cap


def test_delta_is_measured_against_the_full_skill() -> None:
    delta = DeltaFromFull()
    assert delta("full", EvalScore(1.0, 0)) == 0.0
    assert delta("no-step-1", EvalScore(0.75, 0)) == -0.25


def test_delta_is_unknown_without_the_full_skill() -> None:
    assert DeltaFromFull()("no-step-1", EvalScore(0.5, 0)) is None


def dry_run(root: Path, *extra: str) -> int:
    def never(plugin_dir: Path, runs: int, max_cost_usd: float) -> EvalScore:
        raise AssertionError("a dry run must not call the runner")

    argv = ["ablate", "k8s", "demo", "--root", str(root), "--runs", "1", *extra]
    return main(argv, runner=never)


def test_cli_dry_run_honours_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_plugin(tmp_path)
    assert dry_run(tmp_path, "--only", "no-step-1") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "no-step-1"
    assert lines[1].startswith("dry run: 1 variants x 2 cases")


def test_cli_dry_run_rejects_unknown_variant(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_plugin(tmp_path)
    assert dry_run(tmp_path, "--only", "nope") == 2
    assert "unknown variant(s): nope" in capsys.readouterr().err


def test_cli_dry_run_warns_above_the_cap(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_plugin(tmp_path)
    assert dry_run(tmp_path, "--max-cost-usd", "0.01") == 0
    assert "above the cap $0.01" in capsys.readouterr().out
