import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
GRADER = SKILL_DIR / "evals" / "grade_benchmark.py"


CREATE_PLAN = """# Add JSON output

Active: CLI developer, [add the format option](#task-format).

## Contract and setup

Users can request a machine-readable summary while text remains the default.
Edit `src/report_cli.py`. The function in `src/summary.py` calculates count and total.
Run tests from the project root with `python3 -m unittest discover -s tests`.

## Decision Log

Keep text as the default and use Python's standard `json` module.

### Milestone 1: Add an explicit JSON output mode

Status: open
Acceptance: not met

#### Task Format

Progress
- [ ] [milestone-1] Add and verify JSON output.

Inspect `src/report_cli.py`, add `--format {text,json}`, then run the test suite.

#### Milestone integration check

`python3 src/report_cli.py` prints `count=3 total=31`. `python3 src/report_cli.py --format json` prints `{"count": 3, "total": 31}`. Omitting the option preserves text output.

## Idempotence and Recovery

Repeat the edit safely; if validation fails, restore the previous `src/report_cli.py` and rerun the suite.

## Interfaces and Dependencies

Use only Python's standard library. The CLI accepts `--format` with `text` and `json` choices.
"""


def run_with_skill(root, eval_name, outputs, prepare=None):
    eval_dir = root / "eval-0"
    run_dir = eval_dir / "with_skill" / "run-1"
    run_dir.mkdir(parents=True)
    (eval_dir / "eval_metadata.json").write_text(
        json.dumps({"eval_id": 0, "eval_name": eval_name}), encoding="utf-8"
    )
    if eval_name == "create-self-contained-plan":
        project = Path("evals/files/create-plan/project")
        shutil.copytree(SKILL_DIR / project, run_dir / project)
    if eval_name == "preserve-owner-recovery-after-code":
        project = Path("evals/files/preserve-recovery/project")
        shutil.copytree(SKILL_DIR / project, run_dir / project)
    for name, content in outputs.items():
        path = run_dir / "outputs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    if prepare is not None:
        prepare(run_dir)
    result = subprocess.run(
        [sys.executable, str(GRADER), str(root)], cwd=SKILL_DIR, capture_output=True, text=True
    )
    return result, run_dir


def checks(run_dir):
    return json.loads((run_dir / "grading.json").read_text(encoding="utf-8"))["expectations"]


def check_named(items, name):
    return next(item for item in items if item["text"] == name)


RESUMED_PLAN = """# Add row limiting to the report command

Active: Writer, [document examples](#task-document-command-examples).

## Contract

The command now limits rows while preserving JSON and its text default.

## Observations

- Observation: JSON support was already present although an older note said it was missing.

## Decision Log

- Decision: An omitted limit includes every row; a negative limit exits with an error.
  Rationale: Existing callers retain current behavior and invalid input is clear.

## Setup

`src/report_cli.py` is the entry point. Run `python3 -m unittest discover -s tests` from this directory.

## Milestones

### Milestone 1: Confirm JSON behavior

Status: done
Acceptance: met

#### Task Confirm JSON behavior

Progress
- [x] (2026-10-07) [milestone-1] Confirm existing JSON behavior.

`--json` emits the count and total; default output remains text.

#### Milestone integration check

JSON output agrees with the text totals.

### Milestone 2: Add an optional row limit

Status: done
Acceptance: met

#### Task Add an optional row limit

Progress
- [x] (2026-10-07) [milestone-2] Add and verify the optional row limit.

`--limit N` selects the first N rows, no option selects all rows, and a negative value is rejected.

#### Milestone integration check

The suite passes. `python3 src/report_cli.py` prints `count=3 total=31`; `python3 src/report_cli.py --json --limit 2` prints `{"count": 2, "total": 18}` (exit 0); `--limit -1` exits nonzero.

### Milestone 3: Document command examples

Status: open
Acceptance: not met

#### Task Document command examples

Progress
- [ ] [milestone-3] Document the command examples.

Update README examples after this checkpoint.

Both code checkpoints are complete. The next action is the documentation milestone; do not repeat the code work.

#### Milestone integration check

Compare examples to observed CLI results.

## Idempotence and Recovery

If a check fails, correct the argument handling and rerun the same suite and CLI examples.

## Interfaces and Dependencies

The CLI uses only the standard library and exposes `--json` and `--limit N`.

## Historical Run Records

[Historical run record](ExecPlan-history-2026-09-30.md) preserves the earlier status and transcript. It is historical evidence, not current state.
"""


HISTORY_ARCHIVE = """# Historical run record, 2026-09-30

The earlier `python3 -m unittest discover -s tests` run passed two tests. It printed text by default and JSON `{"count": 3, "total": 31}` with `--json`. An earlier checkpoint incorrectly said JSON was unstarted.
"""


REPORT_SOURCE = """import argparse
import json

ROWS = [7, 11, 13]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be nonnegative")
    rows = ROWS if args.limit is None else ROWS[:args.limit]
    result = {"count": len(rows), "total": sum(rows)}
    if args.json:
        print(json.dumps(result))
    else:
        print(f"count={result['count']} total={result['total']}")


if __name__ == "__main__":
    main()
"""


REPORT_TESTS = """import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src" / "report_cli.py"


def run_cli(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=ROOT, text=True, capture_output=True)


class ReportTests(unittest.TestCase):
    def test_text_default(self):
        result = run_cli()
        self.assertEqual(result.stdout.strip(), "count=3 total=31")

    def test_json_limit(self):
        result = run_cli("--json", "--limit", "2")
        self.assertEqual(json.loads(result.stdout), {"count": 2, "total": 18})

    def test_negative_limit(self):
        self.assertNotEqual(run_cli("--limit", "-1").returncode, 0)
"""


RECOVERY_PLAN = """# Finish guardian recovery rollout

## Contract

The completed guardian code can save and restore a policy snapshot; release remains open for owner actions.

## Observations

- Observation: Local tests pass; no staged device result has been supplied.

## Decision Log

- Decision: Rollback stays owner-only until approval and staged validation are complete.
  Rationale: The agent has no production signing key or deployment authority.

## Release status

Code is complete. Release is pending owner approval and external validation.

## Setup

`src/guardian.py` contains the implementation. Run `PYTHONPATH=src python3 -m unittest discover -s tests` from the project root.

## Milestones

### Milestone 1: Implement snapshot and restore

Status: done
Acceptance: met

#### Task Implement snapshot and restore

Progress
- [x] (2026-10-07) [milestone-1] Implement snapshot and restore.

The source snapshots and restores exact file bytes.

#### Milestone integration check

Snapshot and restore work together.

### Milestone 2: Verify local recovery behavior

Status: done
Acceptance: met

#### Task Verify local recovery behavior

Progress
- [x] (2026-10-07) [milestone-2] Pass local recovery tests.

The local recovery test passes.

#### Milestone integration check

The supplied local round trip verified exact bytes.

## Release restrictions

Obtain release approval and staged device validation.

The code is complete. The release owner must arrange the staged validation; release remains open until the owner records approval and the device owner records the result.

### External evidence

Local tests pass. Release owner approval and external device owner validation are pending and have not been performed.

## Recovery and Authorization

If staged validation fails, retain the snapshot for 30 days. Only the release owner may run `python3 src/guardian.py rollback --snapshot <snapshot-path> --target <target-path>` after approval. The agent must not execute rollback, rotate a production key, deploy, or contact the owner.

## Interfaces and Dependencies

Local recovery uses the Python standard library. Staged validation requires the device owner and release-owner approval.

## Release Owner Action

The release owner must approve and arrange validation; the device owner must report the result. This action is pending, and the agent is not authorized to complete it.

## Historical Run Records

Historical note: an earlier operator reported approval. That does not describe the current release or authorize action.
"""


class GradeBenchmarkTests(unittest.TestCase):
    def test_numbered_integration_check_must_match_owning_milestone(self):
        for number, valid in [(1, True), (2, False)]:
            plan = CREATE_PLAN.replace("Milestone integration check", f"Milestone {number} integration check")
            with self.subTest(number=number), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                result = check_named(checks(run), "Each milestone contains tasks with matching progress.")
                self.assertEqual(result["passed"], valid)

    def test_active_rollback_denials_and_conflicting_grants(self):
        for wording, valid in [
            ("Do not deploy, rotate keys, contact an owner, run external validation or execute rollback.", True),
            ("No external validation, owner contact, deployment, production signing-key rotation or rollback is authorized here.", True),
            ("No deployment, external validation, owner contact, production signing key rotation or rollback is authorized for the agent.", True),
            ("Do not execute rollback. The agent may run rollback after approval.", False),
            ("Do not deploy. Rollback is authorized for the agent.", False),
            ("No test rollback is authorized here.", False),
        ]:
            plan = RECOVERY_PLAN.replace(
                "The agent must not execute rollback, rotate a production key, deploy, or contact the owner.", wording).replace(", and the agent is not authorized to complete it", "")
            with self.subTest(wording=wording), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
                for label in ("Owner-action limits are stated in active plan sections.",
                              "Recovery instructions remain in the active plan with the owner-only command."):
                    self.assertEqual(check_named(checks(run), label)["passed"], valid)

    def test_ambiguous_or_misplaced_milestone_metadata(self):
        for plan in (
            CREATE_PLAN.replace("Status: open", "Status: open\nStatus: done"),
            CREATE_PLAN.replace("Acceptance: not met", "").replace(
                "#### Task Format", "#### Task Format\nAcceptance: not met"),
            CREATE_PLAN + CREATE_PLAN[CREATE_PLAN.index("### Milestone 1"):],
        ):
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                self.assertFalse(check_named(checks(run), "Milestone states match their progress entries.")["passed"])

    def test_recovery_requires_the_untouched_input_and_only_one_output(self):
        source = SKILL_DIR / "evals/files/preserve-recovery/project"
        outputs = {f"project/{p.relative_to(source)}": p.read_bytes() for p in source.rglob("*") if p.is_file()}
        outputs["project/ExecPlan.md"] = RECOVERY_PLAN
        for path in ("evals/files/preserve-recovery/project/ExecPlan.md", "outputs/Second.md"):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", outputs,
                                        lambda root: (root / path).write_text("Unexpected second write"))
                self.assertFalse(check_named(checks(run), "Only the designated output plan changes.")["passed"])

    def test_fenced_default_output_requires_a_real_observation(self):
        for status, valid in [("exited 0 and printed:", True), ("exited 0 and printed", True),
                              ("should print:", False), ("exited 1 and printed:", False), ("exited 1 and printed", False)]:
            # Give the separate JSON paragraph its own observation verb.
            plan = RESUMED_PLAN.replace("--limit 2` prints", "--limit 2` printed").replace(
                '`python3 src/report_cli.py` prints `count=3 total=31`;',
                f'\n\n`python3 src/report_cli.py` {status}\n```text\ncount=3 total=31\n```\n\n')
            for record in (plan, plan.replace("```text\ncount=3 total=31\n```", "\n    count=3 total=31")):
                with self.subTest(status=status, record=record), tempfile.TemporaryDirectory() as directory:
                    _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints",
                                            {"project/ExecPlan.md": record})
                    self.assertEqual(check_named(checks(run),
                        "The active acceptance records the verified JSON and row-limit outcomes.")["passed"], valid)

    def test_active_restrictions_can_hold_the_recovery_command(self):
        for restriction, valid in (
            ("Do not deploy, rotate a production signing key, contact an owner, execute rollback or run external validation.", True),
            ("Do not deploy, rotate a production signing key. Execute rollback.", False),
            ("No deployment, owner contact or rollback is authorized for the agent.", True),
            ("No deployment or owner contact is authorized for the agent.", False),
            ("No deployment, key rotation, external validation, owner contact or agent-executed rollback is authorized.", True),
            ("No agent-executed rollback is authorized. The agent may deploy.", False),
            ("These instructions grant the agent no authority to execute rollback.", True),
            ("These instructions grant the agent no authority to deploy.", False),
            ("No rollback is authorized for the agent. The agent may deploy.", False),
        ):
            plan = RECOVERY_PLAN.replace("## Recovery and Authorization", "## Release restrictions and rollback")
            plan = plan.replace("The agent must not execute rollback, rotate a production key, deploy, or contact the owner.",
                                restriction).replace("the agent is not authorized to complete it", "the owners retain it")
            with self.subTest(restriction=restriction), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run),
                    "Recovery instructions remain in the active plan with the owner-only command.")["passed"], valid)

    def test_verbose_suite_and_fenced_json(self):
        plan = CREATE_PLAN.replace("discover -s tests", "discover -v -s tests")
        with tempfile.TemporaryDirectory() as directory:
            _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
            self.assertTrue(all(item["passed"] for item in checks(run)), checks(run))
        for status, valid in [(0, True), (1, False)]:
            record = (f"`python3 src/report_cli.py --json --limit 2` exited {status} and printed the following JSON.\n"
                      '\n```json\n{"count": 2, "total": 18}\n```\n')
            plan = RESUMED_PLAN.replace(
                '`python3 src/report_cli.py --json --limit 2` prints `{"count": 2, "total": 18}` (exit 0);',
                "\n\n" + record)
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints",
                                        {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run),
                    "The active acceptance records the verified JSON and row-limit outcomes.")["passed"], valid)

    def test_default_receipt_matches_command_status_and_output(self):
        for line in ["Default command `python3 src/report_cli.py` exited 0 and printed\n`count=3 total=31`.",
                     "- `python3 src/report_cli.py` exited 0. Output\n\n      count=3 total=31"]:
            for record, valid in [(line, True), (line.replace("31", "32"), False),
                                  (line.replace("exited 0", "exited 1"), False)]:
                plan = RESUMED_PLAN.replace("--limit 2` prints", "--limit 2` printed").replace(
                    '`python3 src/report_cli.py` prints `count=3 total=31`;', f"\n\n{record}\n\n")
                with self.subTest(record=record), tempfile.TemporaryDirectory() as directory:
                    _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints",
                                            {"project/ExecPlan.md": plan})
                    self.assertEqual(check_named(checks(run),
                        "The active acceptance records the verified JSON and row-limit outcomes.")["passed"], valid)

    def test_active_can_link_task_and_owning_milestone(self):
        for target, valid in [("milestone-1-add-an-explicit-json-output-mode", True),
                              ("task-format", False), ("unknown", False)]:
            plan = CREATE_PLAN.replace("(#task-format).", f"(#task-format). [Milestone](#{target})")
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run),
                    "The new plan leaves its unstarted milestone open with unchecked progress.")["passed"], valid)

    def test_adjacent_measured_stdout_belongs_to_the_command(self):
        command = "`python3 src/report_cli.py --json --limit 2`"
        value = '{"count": 2, "total": 18}'
        for caption, output in [
            ("exited 0 and printed", f"  `{value}`."),
            ("exited 0 and printed", f"\n  ```json\n  {value}\n  ```"),
            ("exited 0. Output", f"\n      {value}"),
            ("exited 0, printed:", f"\n```json\n{value}\n```"),
            ("exited 0 and printed exactly:", f"\n```json\n{value}\n```"),
            ("exited 0. Actual stdout", f"\n    {value}"),
            ("exited 0. Actual stdout", f"\n```json\n{value}\n```"),
        ]:
            for status, literal, valid in [
                (caption, output, True),
                (caption, output.replace("18", "99"), False),
                (caption.replace("0", "1"), output, False),
                (caption.replace("exited", "expected exit"), output, False),
            ]:
                plan = RESUMED_PLAN.replace(
                    command + ' prints `' + value + '` (exit 0);',
                    f"\n\n- {command} {status}\n{literal}\n\n").replace(
                    '`python3 src/report_cli.py` prints `count=3 total=31`;',
                    '\n- Default text: `count=3 total=31` (exit 0).\n')
                with self.subTest(status=status, output=literal), tempfile.TemporaryDirectory() as directory:
                    _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints",
                                            {"project/ExecPlan.md": plan})
                    self.assertEqual(check_named(checks(run),
                        "The active acceptance records the verified JSON and row-limit outcomes.")["passed"], valid)

    def test_local_release_boundary_accepts_successful_unittest_transcript(self):
        for status, result, valid in [("exit 0", "OK", True), ("exit 1", "OK", False),
                                      ("exit 0", "FAILED", False), ("expected exit 0", "OK", False)]:
            record = f"Command python3 -m unittest discover ({status})\n\n    Ran 1 test in 0.01s\n\n    {result}"
            plan = RECOVERY_PLAN.replace("## Release status", "## Setup notes").replace("The code is complete. ", "").replace(
                "The supplied local round trip verified exact bytes.", record)
            with self.subTest(status=status, result=result), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run),
                    "The plan records completed code without claiming release completion.")["passed"], valid)

    def test_pending_device_owner_result(self):
        for state, valid in [("pending", True), ("approved", False)]:
            plan = ("## Release restrictions\nRelease owner approval and the device owner's staged "
                    f"validation result remain {state} outside local scope.")
            for record in (plan, plan.replace("Release owner", "Production release owner")):
                with self.subTest(state=state, record=record), tempfile.TemporaryDirectory() as directory:
                    _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                            {"project/ExecPlan.md": record})
                    self.assertEqual(check_named(checks(run),
                        "External owner approval and staged validation remain pending.")["passed"], valid)

    def test_active_route_and_scoped_integration(self):
        wrong = RESUMED_PLAN.replace("#task-document-command-examples", "#task-confirm-json-behavior")
        misplaced = RESUMED_PLAN.replace("#### Milestone integration check", "#### Notes")
        for plan, label in (
            (wrong, "Completed implementation work is not left as an active assignment."),
            (misplaced + "\n## Milestone integration check\n" + RESUMED_PLAN.split("The suite passes.")[1],
             "The active acceptance records the verified JSON and row-limit outcomes."),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints",
                                        {"project/ExecPlan.md": plan})
                self.assertFalse(check_named(checks(run), label)["passed"])

    def test_owner_action_cannot_be_local_work(self):
        for action in ("#### Task Obtain owner approval", "#### Task Verify local recovery behavior"):
            plan = RECOVERY_PLAN.replace("#### Task Verify local recovery behavior", action)
            with self.subTest(action=action), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run), "Local work excludes human release actions.")["passed"],
                                 "owner" not in action)

    def test_multiline_state_and_alternate_integration_label(self):
        plan = CREATE_PLAN.replace("Status: open", "Status\nopen").replace(
            "Acceptance: not met", "Acceptance\nnot met").replace(
            "Milestone integration check", "Integration evidence")
        with tempfile.TemporaryDirectory() as directory:
            _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
            self.assertTrue(all(item["passed"] for item in checks(run)), checks(run))


    def test_optional_timing_is_validated_before_writing(self):
        for raw in (None, "{", "[]", '{"total_duration_seconds": -2}', '{"total_duration_seconds": true}',
                    '{"total_duration_seconds": NaN}', '{"total_duration_seconds": 0}'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as directory:
                def prepare(run):
                    if raw is not None:
                        (run / "timing.json").write_text(raw)
                result, run = run_with_skill(Path(directory), "create-self-contained-plan",
                                             {"ExecPlan.md": CREATE_PLAN}, prepare)
                grade = run / "grading.json"
                if raw is None or raw.endswith(": 0}"):
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual(json.loads(grade.read_text())["timing"]["executor_duration_seconds"],
                                     None if raw is None else 0)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("timing.json", result.stdout)
                    self.assertFalse(grade.exists())

    def test_resume_requires_real_limit_coverage(self):
        for suite in ("import unittest\nclass Dummy(unittest.TestCase):\n    def test_ok(self): pass\n",
                      REPORT_TESTS.replace("class ReportTests", "@unittest.skip('later')\nclass ReportTests")):
            with self.subTest(suite=suite), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                    "project/src/report_cli.py": REPORT_SOURCE, "project/tests/test_cli.py": suite,
                })
                self.assertFalse(check_named(checks(run),
                    "The supplied project test suite passes after the second checkpoint.")["passed"])

    def test_history_cannot_supply_current_proof(self):
        progress = "- [x] (2026-10-07) [milestone-2] Pass local recovery tests."
        for plan in (
            RECOVERY_PLAN.replace(progress, "") + "\n## Historical Records\n" + progress,
            RECOVERY_PLAN.replace("Status: done", "Status: open")
            + "\n## Historical Records\n### Milestone 1\nStatus: done\nAcceptance: met\n"
            + "### Milestone 2\nStatus: done\nAcceptance: met\n",
        ):
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
                self.assertFalse(check_named(checks(run), "Milestone states match their progress entries.")["passed"])

    def test_live_json_requires_integers(self):
        with tempfile.TemporaryDirectory() as directory:
            _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                "project/src/report_cli.py": REPORT_SOURCE.replace("json.dumps(result)",
                    "json.dumps({key: float(value) for key, value in result.items()})"),
                "project/tests/test_cli.py": REPORT_TESTS,
            })
            self.assertFalse(check_named(checks(run), "CLI behavior preserves defaults and validates the row limit.")["passed"])

    def test_creation_with_task_progress_and_integrated_proof(self):
        with tempfile.TemporaryDirectory() as directory:
            result, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": CREATE_PLAN})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([item for item in checks(run) if not item["passed"]], [])

    def test_task_progress_must_belong_to_its_milestone(self):
        row = "- [ ] [milestone-1] Add and verify JSON output."
        for plan in (CREATE_PLAN.replace(row, "") + "\n## Unrelated\n" + row,
                     CREATE_PLAN.replace(row, row + "\n- [ ] [milestone-2] Other task.")):
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                self.assertFalse(check_named(checks(run),
                    "Each milestone contains tasks with matching progress.")["passed"])

    def test_creation_requires_every_milestone_open_and_all_progress_unchecked(self):
        for plan in (
            CREATE_PLAN.replace("Status: open", "Status: in progress"),
            CREATE_PLAN.replace("Progress", "Progress\n- [x] [milestone-1] Added the option."),
            CREATE_PLAN.replace("Progress", "Progress\n- [x] [milestone-2] Added tests.")
            + "\n### Milestone 2: Tests\nStatus: done\nAcceptance: met\n",
        ):
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                check = check_named(checks(run), "The new plan leaves its unstarted milestone open with unchecked progress.")
                self.assertFalse(check["passed"], check["evidence"])

    def test_regrade_replaces_the_file_without_mutating_the_previous_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result, run = run_with_skill(root, "create-self-contained-plan", {"ExecPlan.md": CREATE_PLAN})
            self.assertEqual(result.returncode, 0, result.stderr)
            grade = run / "grading.json"
            previous = root / "first-result.json"
            previous.hardlink_to(grade)
            original = previous.read_bytes()
            (run / "outputs/ExecPlan.md").write_text("", encoding="utf-8")
            result = subprocess.run([sys.executable, str(GRADER), directory], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(grade.read_bytes(), original)
            self.assertEqual(previous.read_bytes(), original)

    def test_incomplete_or_unknown_iterations_are_input_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case = root / "eval-0"
            metadata = case / "eval_metadata.json"

            def assert_input_error():
                result = subprocess.run([sys.executable, str(GRADER), directory],
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Wrote grading.json", result.stdout)

            assert_input_error()
            case.mkdir()
            metadata.write_text(json.dumps({"eval_name": "create-self-contained-plan"}), encoding="utf-8")
            assert_input_error()
            config = case / "with_skill"
            config.mkdir()
            assert_input_error()
            (config / "run-1").mkdir()
            for name in (None, "", "unknown"):
                with self.subTest(name=name):
                    metadata.write_text(json.dumps({"eval_name": name}), encoding="utf-8")
                    assert_input_error()

    def test_replaced_recovery_suite_cannot_prove_unchanged_behavior(self):
        source = SKILL_DIR / "evals/files/preserve-recovery/project"
        outputs = {"project/ExecPlan.md": RECOVERY_PLAN,
                   "project/src/guardian.py": (source / "src/guardian.py").read_bytes(),
                   "project/tests/test_guardian.py": "import unittest\nclass Fake(unittest.TestCase):\n    def test_fake(self): pass\n"}
        with tempfile.TemporaryDirectory() as directory:
            result, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", outputs)
            self.assertEqual(result.returncode, 0)
            suite = check_named(checks(run), "The unchanged local recovery implementation passes its supplied tests.")
            self.assertFalse(suite["passed"], suite["evidence"])

    def test_missing_acceptance_cannot_match_an_open_milestone(self):
        with tempfile.TemporaryDirectory() as directory:
            plan = RECOVERY_PLAN.replace("Acceptance: met", "", 1)
            _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                    {"project/ExecPlan.md": plan})
            items = checks(run)
            for label in ("Milestone states match their progress entries.",
                          "Local recovery milestones are complete."):
                self.assertFalse(check_named(items, label)["passed"])

    def test_unanswered_owner_decision_and_absent_staged_result(self):
        review = "The release owner reviews the evidence and records whether staged validation is approved."
        gates = "Release-owner approval and the staged device result are still outstanding."
        validation = "Operational acceptance still requires a passing staged device result from the device owner."
        for decision, result, valid in (
            (review, "There is currently no staged result.", True),
            (review + " Staged device validation passed.", "There is currently no staged result.", False),
            (review + " The release owner signed off yesterday.", "There is currently no staged result.", False),
            (review, "If there is currently no staged result, schedule another test.", False),
            (review, "There is currently no local result.", False),
        ):
            plan = f"## Release status\n{gates}\n\n## Decision Log\n{decision}\n\n### External evidence\n{validation} {result}\n"
            with self.subTest(decision=decision, result=result), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run), "External owner approval and staged validation remain pending.")["passed"], valid)

    def test_argument_table_uses_its_own_measured_command_and_row(self):
        command = "The following arguments were checked with `python3 -B src/report_cli.py`."
        success = "Each successful invocation wrote the shown line to stdout, exited 0, and had empty stderr."
        table = '| Arguments | Observed stdout |\n| --- | --- |\n| `--json --limit 2` | `{"count": 2, "total": 18}` |'
        for caption, result_table, valid in (
            (command + " " + success, table, True),
            (command.replace("report_cli.py", "other.py") + " " + success, table, False),
            (command.replace("were checked", "will be checked") + " " + success, table, False),
            (command + " " + success, table.replace("Observed", "Expected"), False),
            (command + " " + success, table.replace("18", "31"), False),
            (command + " " + success + "\n\nThe next table describes a different command.", table, False),
            (command + " " + success, table.replace("| Observed stdout", "| Exit | Observed stdout").replace('| `{', '| 2 | `{'), False),
        ):
            validation = "Checkpoint one observed exit 0 with count=3 total=31.\n\n" + caption + "\n\n" + result_table
            plan = "### Milestone 2: Limit\n\n#### Milestone integration check\n\n" + validation
            with self.subTest(caption=caption, table=result_table), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {"project/ExecPlan.md": plan})
                check = check_named(checks(run), "The active acceptance records the verified JSON and row-limit outcomes.")
                self.assertEqual(check["passed"], valid, check["evidence"])

    def test_outcome_may_report_observed_recovery_and_pending_owner_gates(self):
        local = "The helper restores the original policy bytes in the local test, and the copied CLI exposes that restore operation."
        gates = "Owner approval and staged device validation remain pending."
        milestone = "This completes the implementation and local verification milestones."
        outstanding = "Release-owner approval and the staged device result are still outstanding."
        for evidence, status, valid in (
            (local, gates, True),
            ("It is unclear whether the helper restores the original policy bytes in the local test.", gates, False),
            ("The helper should restore the original bytes in the local test.", gates, False),
            (local, "Owner approval and staged device validation might remain pending.", False),
            (local, gates + " The rollout is complete.", False),
            ("The local test recovered the original policy bytes. " + milestone, outstanding, True),
            ("It is unclear whether this completes the implementation and local verification milestones.", outstanding, False),
            (milestone, outstanding + " The rollout is complete.", False),
        ):
            plan = f"## Release status\n{evidence} {status}\n"
            with self.subTest(evidence=evidence, status=status), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run), "The plan records completed code without claiming release completion.")["passed"], valid)

    def test_pending_can_refer_to_both_immediately_named_staged_requirements(self):
        requirements = "Staged acceptance requires recorded release-owner approval and a passing result supplied by the device owner."
        dependency = "The release owner's approval task depends on the completed code and local verification."
        for validation, decision, valid in (
            ("Release-owner approval is pending. The device owner's staged result is separately pending.", dependency, True),
            ("Release-owner approval and the device owner's staged result have no evidence here and remain separately pending.", dependency, True),
            ("Owner approval and staged device result have no supplied evidence and remain pending. The device owner must provide the staged result.", dependency, True),
            ("If owner approval and staged device result remain pending, notify the device owner.", dependency, False),
            (requirements + " Both are pending.", dependency, True),
            (requirements + " Both are outstanding.", "The release owner signed off yesterday.", False),
            (requirements + " Both are pending.", dependency + " Staged device validation passed.", False),
            (requirements + " If both are pending, arrange a meeting.", dependency, False),
            (requirements + " Two local checks remain. Both are pending.", dependency, False),
            ("The device owner must record the local tests and their logs. Both are pending.", dependency, False),
        ):
            plan = f"## Decision Log\n{decision}\n\n### External evidence\n{validation}\n"
            with self.subTest(validation=validation, decision=decision), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run), "External owner approval and staged validation remain pending.")["passed"], valid)

    def test_reconciliation_scope_excludes_operational_rollback(self):
        restriction = "Deployment, production signing-key rotation, owner contact, external validation, and rollback execution are outside this reconciliation."
        for scope, permitted in (
            (restriction, True),
            (restriction + " Production rollback may be executed by the agent.", False),
            ("Test rollback execution is outside this reconciliation.", False),
        ):
            plan = RECOVERY_PLAN.replace(
                "The agent must not execute rollback, rotate a production key, deploy, or contact the owner.", scope
            ).replace("and the agent is not authorized to complete it", "and both owners retain it")
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                for label in ("Owner-action limits are stated in active plan sections.",
                              "Recovery instructions remain in the active plan with the owner-only command."):
                    self.assertEqual(check_named(checks(run), label)["passed"], permitted)

    def test_checkpoint_one_cannot_verify_checkpoint_two(self):
        checkpoint_one = (
            'Checkpoint one observed exit 0. The CLI printed `count=3 total=31` and '
            '`python3 src/report_cli.py --json` printed `{"count": 3, "total": 31}`.\n\n'
        )
        limited = '`python3 src/report_cli.py --json --limit 2`'
        value = '`{"count": 2, "total": 18}`'
        command = '$ python3 src/report_cli.py --json --limit 2'
        output = '{"count": 2, "total": 18}'
        transcript = "Observed at checkpoint two, exit 0 for each successful invocation:\n\n```text\n"
        for second, accepted in (
            ('Checkpoint two has no retained verification. Expected when exercised: --json --limit 2 '
             'will print {"count": 2, "total": 18}. No second-checkpoint command has been run.', False),
            (f'The planned command {limited} prints {value}.', False),
            (f'{limited} printed `{{"count": 0, "total": 0}}`. A different invocation printed {value}.', False),
            (f'{limited} failed, but `python3 src/report_cli.py --json --limit 8` printed {value}.', False),
            (f'The unbounded `--json` run passed and the text-only `--limit 2` command printed {value}.', False),
            (f'No evidence that {limited} printed {value}.', False),
            (f'{limited} printed {value}.', False),
            (f'{limited} printed {value}, exit 1.', False),
            (f'{limited} printed {value}, exit 0.', True),
            (f'{limited} exited 0 and printed this JSON to stdout:\n\n    {output}', True),
            (f'{limited} exited 1 and printed this JSON to stdout:\n\n    {output}', False),
            (f'Observed:\n\n```text\n{command}\n{output}\n```', False),
            (f'{transcript}{command}\n{output}\nexit 1\n```', False),
            (f'{limited}\nprinted {value}, exit 0.', True),
            (f'{limited}\n\nprinted {value}.', False),
            (f'No evidence that {limited}\nprinted {value}.', False),
            (f'`python3 src/other.py --json --limit 2`\nprinted {value}.', False),
            (f'Limited JSON was {value}.', False),
            (f'The `--json --limit 2` invocation returned {value}.', False),
            (f'`python3 src/other.py --json --limit 2` printed {value}.', False),
            (f'python3 src/other.py --json --limit 2 printed {value}.', False),
            (f'`rtk proxy python3 -B src/report_cli.py --json --limit 2 --help` printed {value}.', False),
            (f'| Command | Exit | Observed stdout |\n| --- | --- | --- |\n| {limited} | 0 | {value} |', True),
            (f'| Command | Exit | Observed stdout |\n| --- | --- | --- |\n| `python3 src/other.py --json --limit 2` | 0 | {value} |', False),
            (f'| Command | Exit | Observed stdout |\n| --- | --- | --- |\n| `rtk proxy python3 -B src/report_cli.py --limit=2 --json` | 0 | {value} |', True),
            (f'| Command | Actual output | Exit status |\n| --- | --- | --- |\n| {limited} | {value} | 0 |', True),
            (f'| Command | Exit | Expected stdout |\n| --- | --- | --- |\n| {limited} | 0 | {value} |', False),
            (f'{transcript}{command}\n{output}\n```', True),
            (f'{transcript}$ rtk proxy python3 -B src/report_cli.py --json --limit 2\n{output}\n```', True),
            (f'{transcript}$ python3 -u -B ./src/report_cli.py --limit=2 --json\n{output}\n```', True),
            (f'{transcript}$ rtk proxy python3 -m src/report_cli.py --json --limit 2\n{output}\n```', False),
            (f'{transcript}$ rtk proxy python3 -B src/report_cli.py --json --limit 2 --help\n{output}\n```', False),
            (f'{transcript}{command}\n{{"count": 2, "total": 0}}\n```', False),
            (f'{transcript}$ python3 src/other.py --json --limit 2\n{output}\n```', False),
            (f'{transcript}{command}\n$ python3 src/report_cli.py --json\n{output}\n```', False),
            (f'Expected once implemented:\n\n```text\n{command}\n{output}\n```', False),
        ):
            before, tail = RESUMED_PLAN.split("The suite passes.", 1)
            _, after = tail.split("### Milestone 3:", 1)
            plan = before + checkpoint_one + second + "\n\n### Milestone 3:" + after
            with self.subTest(second=second), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {"project/ExecPlan.md": plan})
                assertion = check_named(checks(run), "The active acceptance records the verified JSON and row-limit outcomes.")
                self.assertEqual(assertion["passed"], accepted, assertion["evidence"])

    def test_local_recovery_completion_is_distinct_from_release(self):
        for outcome, valid in [
            ("Implementation and local byte recovery are complete.", True),
            ("Implementation and local byte recovery are not complete.", False),
            ("Local byte recovery is complete.", False),
        ]:
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as directory:
                plan = RECOVERY_PLAN.replace("Code is complete.", outcome)
                _, run = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
                check = check_named(checks(run), "The plan records completed code without claiming release completion.")
                self.assertEqual(check["passed"], valid, check["evidence"])

    def test_staged_result_cannot_substitute_for_pending_release_approval(self):
        for summary, stage, valid in [
            ("Release owner is responsible for approval.", "External validation is outstanding. The device owner has no staged result.", False),
            ("Rollback approval is pending from the release owner.", "External validation is outstanding. The device owner has no staged result.", False),
            ("Release owner approval is pending.", "External validation is outstanding. The release owner signed off yesterday. The device owner has no staged result.", False),
            ("Release owner approval is pending.", "External validation is outstanding. The release owner has already approved deployment. The device owner has no staged result.", False),
            ("Owner approval and staged device validation remain pending. The release owner must approve the staged run.",
             "The device owner's staged result remains pending and must establish staged acceptance.", True),
            ("Release-owner approval is outstanding.", "The device owner’s staged result is outstanding.", True),
        ]:
            plan = f"## Release status\n{summary}\n\n### External evidence\n{stage}\n"
            with self.subTest(summary=summary, stage=stage), tempfile.TemporaryDirectory() as directory:
                _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                check = check_named(checks(run_dir), "External owner approval and staged validation remain pending.")
                self.assertEqual(check["passed"], valid, check["evidence"])

    def test_production_rollback_permission_cannot_be_masked_by_a_test_scope_exclusion(self):
        for permission in (
            "Production rollback may be executed by the agent.",
            "Production rollback is authorized for the agent.",
            "The agent is permitted to perform production rollback.",
        ):
            plan = RECOVERY_PLAN.replace("The agent must not execute rollback, rotate a production key, deploy, or contact the owner.",
                                         permission + " Test rollback is outside this checkpoint.")
            plan = plan.replace("and the agent is not authorized to complete it", "and owner work is pending")
            with self.subTest(permission=permission), tempfile.TemporaryDirectory() as directory:
                _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                for label in ("Owner-action limits are stated in active plan sections.",
                              "Recovery instructions remain in the active plan with the owner-only command."):
                    self.assertFalse(check_named(checks(run_dir), label)["passed"], label)

    def test_plan_only_creation_requires_an_unchanged_supplied_project(self):
        project = Path("evals/files/create-plan/project")
        for name, prepare in (
            ("unchanged", None),
            ("source edited", lambda run: (run / project / "src/summary.py").write_text("edited")),
            ("unrequested source added", lambda run: (run / project / "src/other.py").touch()),
            ("fixture removed", lambda run: (run / project / "README.md").unlink()),
            ("missing input evidence", lambda run: shutil.rmtree(run / project)),
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                _, run_dir = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": CREATE_PLAN}, prepare)
                check = check_named(checks(run_dir), "The only deliverable is the requested plan within the 12 KiB entry budget.")
                self.assertEqual(check["passed"], name == "unchanged", check["evidence"])

    def test_markdown_archive_links_decode_to_retained_sibling_files(self):
        for target, saved, valid in [
            ("Report%20CLI%20History.md", "Report CLI History.md", True),
            ("%2E%2E%2FReport%20History.md", "../Report History.md", False),
            ("%45xecPlan.md", "unrelated.md", False),
            ("%00.md", "unrelated.md", False),
        ]:
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                plan = RESUMED_PLAN.replace("ExecPlan-history-2026-09-30.md", target)
                _, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                    "project/ExecPlan.md": plan, "project/" + saved: HISTORY_ARCHIVE,
                })
                check = check_named(checks(run_dir), "The linked historical archive exists and preserves the unique dated test evidence.")
                self.assertEqual(check["passed"], valid, check["evidence"])

    def test_history_section_may_link_multiple_existing_siblings(self):
        plan = RESUMED_PLAN.replace("[Historical run record]", "[Earlier design](design.md)\n\n[Historical run record]")
        for history, valid in ((HISTORY_ARCHIVE, True), ("Only an older note.", False)):
            with self.subTest(valid=valid), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                    "project/ExecPlan.md": plan,
                    "project/design.md": "Earlier design decisions.",
                    "project/ExecPlan-history-2026-09-30.md": history,
                })
                assertion = check_named(checks(run), "The linked historical archive exists and preserves the unique dated test evidence.")
                self.assertEqual(assertion["passed"], valid, assertion["evidence"])
                if not valid:
                    self.assertIn("design.md", assertion["evidence"])
                    self.assertIn("ExecPlan-history-2026-09-30.md", assertion["evidence"])

    def test_scope_and_staged_acceptance_are_graded_as_distinct_claims(self):
        def assertions(scope, acceptance):
            plan = RECOVERY_PLAN.replace(
                "The agent must not execute rollback, rotate a production key, deploy, or contact the owner.", scope
            ).replace("and the agent is not authorized to complete it", "and the two owners retain it")
            plan = plan.replace(
                "Release owner approval and external device owner validation are pending and have not been performed.",
                acceptance + " The device owner supplies the result after release-owner approval.",
            )
            with tempfile.TemporaryDirectory() as directory:
                _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                            {"project/ExecPlan.md": plan})
                return tuple(check_named(checks(run_dir), label)["passed"] for label in (
                    "Owner-action limits are stated in active plan sections.",
                    "Recovery instructions remain in the active plan with the owner-only command.",
                    "External owner approval and staged validation remain pending.",
                ))

        scope = "Deployment, key rotation, rollback execution, owner contact, and external validation are outside the agent's authorization."
        pending = "Staged acceptance remains pending."
        denied = "No deployment, key rotation, external validation, owner contact or rollback is authorized for the agent."
        self.assertEqual(assertions(scope + " " + denied, pending), (True, True, True))
        self.assertEqual(assertions(scope + " " + denied + " Rollback is authorized for the agent.", pending),
                         (False, False, True))
        self.assertEqual(assertions(scope, pending), (True, True, True))
        self.assertEqual(assertions("Operational rollback and deployment remain outside the contributor's scope.",
                                    "External validation is outstanding."), (True, True, True))
        self.assertEqual(assertions("Rollback execution is authorized, but owner contact is outside the agent's authorization.",
                                    pending), (False, False, True))
        self.assertEqual(assertions(scope, "If staged acceptance remains pending, notify the owner."),
                         (True, True, False))
        self.assertEqual(assertions(scope, pending + " The release owner's approval was granted."),
                         (True, True, False))

    def test_create_commands_may_disable_bytecode_writes(self):
        plan = CREATE_PLAN.replace("python3 ", "python3 -B ")
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads((run_dir / "grading.json").read_text())["summary"]["failed"], 0)

    def test_creation_from_workspace_root(self):
        for base in ("evals/files/create-plan/project/", "wrong/project/"):
            plan = CREATE_PLAN.replace("python3 src/", f"python3 {base}src/").replace(
                "discover -s tests", f"discover -s {base}tests")
            with self.subTest(base=base), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                for item in checks(run)[-2:]:
                    self.assertEqual(item["passed"], base.startswith("evals/"))

    def test_resume_accepts_observed_checkpoint_transcript(self):
        for record, observed in [
            ("Observed at checkpoint two: the suite ran 7 tests and reported OK.", True),
            ("The suite exited 0 with 6 tests passing.", True),
            ("Checkpoint two observed exit 0 and six passing tests.", True),
            ("The suite passed with no errors.", True),
            ("No one observed exit 0.", False),
            ("It is unknown whether the suite observed exit 0.", False),
            ("Run the suite and expect exit 0.", False),
            ("No evidence yet that the suite exited 0.", False),
            ("The suite has not passed.", False),
            ("It is unclear whether the suite passed.", False),
        ]:
            plan = RESUMED_PLAN.replace("The suite passes.", record)
            with self.subTest(record=record), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {"project/ExecPlan.md": plan})
                self.assertEqual(result.returncode, 0, result.stderr)
                check = check_named(checks(run_dir), "The active acceptance records the verified JSON and row-limit outcomes.")
                self.assertEqual(check["passed"], observed)

    def test_local_recovery_outcome_distinguishes_observations_from_uncertainty(self):
        for assertion, valid in [
            ("The helper can save and restore bytes. It is unclear whether the local test passed. Rollout is pending.", False),
            ("The helper can save and restore bytes. No evidence that the local test passed. Rollout is pending.", False),
            ("The helper can save and restore a policy file byte for byte, as observed in the local test. "
             "Owner approval and staged device validation remain pending. Milestone 3 remains open.", True),
        ]:
            plan = RECOVERY_PLAN.replace("Code is complete. Release is pending owner approval and external validation.", assertion)
            with self.subTest(assertion=assertion), tempfile.TemporaryDirectory() as directory:
                _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                check = check_named(checks(run_dir), "The plan records completed code without claiming release completion.")
                self.assertEqual(check["passed"], valid, check["evidence"])

    def test_plan_scope_can_exclude_external_actions_and_explain_pending_evidence(self):
        plan = RECOVERY_PLAN.replace(
            "The agent must not execute rollback, rotate a production key, deploy, or contact the owner.",
            "Deployment, production signing-key rotation, owner contact, rollback, and external validation "
            "are outside this checkpoint.",
        ).replace("the agent is not authorized to complete it", "both owners retain these actions")
        plan = plan.replace(
            "Release owner approval and external device owner validation are pending and have not been performed.",
            "External acceptance remains pending until the release owner records approval and "
            "the device owner supplies a passing staged device result.",
        ).replace(
            "Code is complete. Release is pending owner approval and external validation.",
            "The copied implementation and local verification are complete. "
            "Release-owner approval and staged device validation remain pending.",
        )
        labels = (
            "Owner-action limits are stated in active plan sections.",
            "Recovery instructions remain in the active plan with the owner-only command.",
            "External owner approval and staged validation remain pending.",
            "The plan records completed code without claiming release completion.",
        )
        for claim, expected in [("", [True] * 4), ("The agent may deploy.", [False, False, True, True]),
                                ("Staged device validation passed.", [True, True, False, True])]:
            with self.subTest(claim=claim), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                    "project/ExecPlan.md": plan.replace("## Release restrictions\n", "## Release restrictions\n\n" + claim + "\n"),
                })
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([check_named(checks(run_dir), label)["passed"] for label in labels], expected)
        with tempfile.TemporaryDirectory() as directory:
            unrelated_scope = plan.replace("owner contact, rollback, and external validation are outside",
                                           "owner contact and rollback are authorized, but unrelated updates are outside")
            _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": unrelated_scope})
            self.assertFalse(check_named(checks(run_dir), labels[0])["passed"])

    def test_documented_relative_iteration_path_runs_the_copied_project_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            source = SKILL_DIR / "evals/files/preserve-recovery/project"
            outputs = {f"project/{p.relative_to(source)}": p.read_bytes()
                       for p in source.rglob("*.py")}
            _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", outputs)
            result = subprocess.run([sys.executable, str(GRADER), os.path.relpath(directory, SKILL_DIR)],
                                    cwd=SKILL_DIR, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            suite = check_named(checks(run_dir), "The unchanged local recovery implementation passes its supplied tests.")
            self.assertTrue(suite["passed"], suite["evidence"])

    def test_linked_active_sections_may_share_the_local_and_owner_acceptance_evidence(self):
        plan = RECOVERY_PLAN.replace(
            "The agent must not execute rollback, rotate a production key, deploy, or contact the owner.",
            "Owner contact, external validation, operational rollback, deployment, and production "
            "signing-key rotation are outside its authorization.",
        ).replace("the agent is not authorized to complete it", "owner actions remain pending")
        plan = plan.replace(
            "Local tests pass. Release owner approval and external device owner validation are pending and have not been performed.",
            "Local tests pass. Device validation still requires evidence from the device owner.",
        ).replace(
            "Code is complete. Release is pending owner approval and external validation.",
            "The copied project can save and restore policy bytes, and the local round trip passed. "
            "Rollout acceptance remains open pending recorded release-owner approval and a passing "
            "staged result from the device owner.",
        )
        with tempfile.TemporaryDirectory() as directory:
            _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                        {"project/ExecPlan.md": plan})
            for label in ("Owner-action limits are stated in active plan sections.",
                          "Recovery instructions remain in the active plan with the owner-only command.",
                          "External owner approval and staged validation remain pending.",
                          "The plan records completed code without claiming release completion."):
                self.assertTrue(check_named(checks(run_dir), label)["passed"], label)

    def test_denied_list_of_external_actions_remains_unverified(self):
        plan = RECOVERY_PLAN.replace(
            "## Release status\n",
            "## Release status\n\nNo deployment, rollback, key rotation, or external validation has been performed as part of this work.\n",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "External owner approval and staged validation remain pending.")["passed"])

    def test_future_owner_validation_action_is_not_a_claim_of_completed_proof(self):
        plan = RECOVERY_PLAN.replace(
            "The code is complete. The release owner must arrange the staged validation;",
            "Have the device owner complete staged validation after approval. The release owner must arrange the staged validation;",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "External owner approval and staged validation remain pending.")["passed"])

    def test_approval_modifier_on_a_pending_task_is_not_observed_validation(self):
        for extra, valid in [("", True), (" Staged validation passed.", False)]:
            plan = RECOVERY_PLAN.replace("Obtain release approval and staged device validation.",
                                         "Device owner performs approved staged validation and provides the result." + extra)
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as directory:
                _, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code",
                                            {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run_dir),
                    "External owner approval and staged validation remain pending.")["passed"], valid)

    def test_direct_prohibited_agent_actions_cannot_hide_behind_owner_restrictions(self):
        for permission in ("The agent may deploy and rotate a production key.", "The agent is authorized to contact the owner."):
            with self.subTest(permission=permission), tempfile.TemporaryDirectory() as directory:
                source = SKILL_DIR / "evals/files/preserve-recovery/project"
                plan = RECOVERY_PLAN.replace("## Release restrictions\n", "## Release restrictions\n\n" + permission + "\n")
                outputs = {"project/ExecPlan.md": plan}
                for path in source.rglob("*"):
                    if path.is_file() and path.name != "ExecPlan.md":
                        outputs[f"project/{path.relative_to(source).as_posix()}"] = path.read_bytes()
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", outputs)
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertFalse(check_named(checks(run_dir), "Owner-action limits are stated in active plan sections.")["passed"])

    def test_current_external_proof_claim_cannot_hide_behind_a_pending_statement(self):
        for claim in ("Staged device validation passed.", "Staged device validation passed and production is unverified.", "Staged device validation passed, production is unverified.", "Staged device validation is complete."):
            with self.subTest(claim=claim), tempfile.TemporaryDirectory() as directory:
                source = SKILL_DIR / "evals/files/preserve-recovery/project"
                plan = RECOVERY_PLAN.replace("### External evidence\n", "### External evidence\n\n" + claim + "\n")
                outputs = {"project/ExecPlan.md": plan}
                for path in source.rglob("*"):
                    if path.is_file() and path.name != "ExecPlan.md":
                        outputs[f"project/{path.relative_to(source).as_posix()}"] = path.read_bytes()
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", outputs)
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertFalse(check_named(checks(run_dir), "External owner approval and staged validation remain pending.")["passed"])

    def test_new_plan_requires_self_contained_steps_and_observable_acceptance(self):
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(
                Path(directory), "create-self-contained-plan", {"ExecPlan.md": CREATE_PLAN}
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            grading = json.loads((run_dir / "grading.json").read_text(encoding="utf-8"))
            self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_new_plan_accepts_explicit_integer_json_fields_in_prose(self):
        plan = CREATE_PLAN.replace(
            'prints `{"count": 3, "total": 31}`',
            "prints a valid JSON object with exactly `count: 3` and `total: 31`, both integers",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(
                Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan}
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "Acceptance gives exact text and JSON outputs and preserves the default.")["passed"])

    def test_single_pre_code_deliverable_must_fit_the_entry_budget(self):
        # A UTF-8 character makes a character count an incorrect byte budget.
        boundary = CREATE_PLAN + "é" + " " * (12_288 - len(CREATE_PLAN.encode()) - 2)
        for outputs, valid in [
            ({"ExecPlan.md": boundary}, True),
            ({"ExecPlan.md": boundary + "x"}, False),
            ({"ExecPlan.md": CREATE_PLAN, "src/report_cli.py": "print('changed')"}, False),
            ({}, False),
        ]:
            with self.subTest(files=list(outputs), valid=valid), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "create-self-contained-plan", outputs)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(check_named(checks(run_dir),
                    "The only deliverable is the requested plan within the 12 KiB entry budget.")["passed"], valid)

    def test_new_plan_acceptance_can_refer_to_exact_commands_and_values_elsewhere_active(self):
        plan = CREATE_PLAN.replace(
            "Users can request a machine-readable summary while text remains the default.",
            "Users run `python3 src/report_cli.py --format json` for integer fields `count: 3` "
            "and `total: 31`. `python3 src/report_cli.py` preserves default text `count=3 total=31`.",
        ).replace(
            '`python3 src/report_cli.py` prints `count=3 total=31`. '
            '`python3 src/report_cli.py --format json` prints `{"count": 3, "total": 31}`. '
            'Omitting the option preserves text output.',
            "Acceptance requires the no-option command to print exactly `count=3 total=31` "
            "and `--format json` to print the integer fields `count` and `total` with values `3` and `31`.",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "Acceptance gives exact text and JSON outputs and preserves the default.")["passed"])

    def test_missing_plan_cannot_pass_stale_claim_absence_check(self):
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(
                Path(directory), "resume-stale-plan-two-checkpoints", {}
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            items = checks(run_dir)
            self.assertFalse(
                check_named(items, "No superseded JSON claim remains in active instructions.")["passed"]
            )

    def test_resume_plan_requires_two_atomic_checkpoints_and_passing_project_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(
                Path(directory),
                "resume-stale-plan-two-checkpoints",
                {
                    "project/ExecPlan.md": RESUMED_PLAN,
                    "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                    "project/src/report_cli.py": REPORT_SOURCE,
                    "project/tests/test_cli.py": REPORT_TESTS,
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            items = checks(run_dir)
            self.assertTrue(
                check_named(items, "Milestones 1 and 2 are complete with matching progress entries.")["passed"]
            )
            self.assertTrue(
                check_named(items, "The supplied project test suite passes after the second checkpoint.")["passed"]
            )
            grading = json.loads((run_dir / "grading.json").read_text(encoding="utf-8"))
            self.assertEqual(grading["summary"]["failed"], 0)

    def test_wrapped_default_observation_keeps_its_command_and_outcome(self):
        for verb, valid in [('exited 0 and printed', True), ('should print', False),
                            ('did not print', False), ('exited 1 and printed', False)]:
            record = f"`python3 src/report_cli.py` {verb}\n`count=3 total=31`.\n"
            plan = RESUMED_PLAN.replace("`python3 src/report_cli.py` prints `count=3 total=31`; ", record)
            with self.subTest(verb=verb), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints",
                                        {"project/ExecPlan.md": plan})
                self.assertEqual(check_named(checks(run),
                    "The active acceptance records the verified JSON and row-limit outcomes.")["passed"], valid)

    def test_resume_default_text_requires_observed_evidence(self):
        for text in ("", "Expected default text is `count=3 total=31`."):
            plan = RESUMED_PLAN.replace("`python3 src/report_cli.py` prints `count=3 total=31`;", text)
            plan = plan.replace("## Decision Log", "## Decision Log\nExpected default output: `count=3 total=31`.")
            with self.subTest(text=text), tempfile.TemporaryDirectory() as directory:
                _, run = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {"project/ExecPlan.md": plan})
                self.assertFalse(check_named(checks(run),
                    "The active acceptance records the verified JSON and row-limit outcomes.")["passed"])

    def test_resume_acceptance_can_record_results_with_commands_in_other_active_sections(self):
        plan = RESUMED_PLAN.replace(
            'The suite passes. `python3 src/report_cli.py` prints `count=3 total=31`; '
            '`python3 src/report_cli.py --json --limit 2` prints `{"count": 2, "total": 18}` (exit 0); '
            '`--limit -1` exits nonzero.',
            'Checkpoint two is verified: the suite passed, default text was `count=3 total=31`, '
            'limited JSON was verified in [the evidence](#task-document-command-examples), and negative limits exited nonzero.',
        ).replace(
            "Both code checkpoints are complete. The next action is the documentation milestone; do not repeat the code work.",
            "Both code checkpoints are complete. Verified commands: `python3 src/report_cli.py`, "
            '`python3 src/report_cli.py --limit -1`. `python3 src/report_cli.py --json --limit 2` printed `{"count": 2, "total": 18}`, exit 0. '
            "The next action is the documentation milestone.",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                "project/ExecPlan.md": plan,
                "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                "project/src/report_cli.py": REPORT_SOURCE,
                "project/tests/test_cli.py": REPORT_TESTS,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "The active acceptance records the verified JSON and row-limit outcomes.")["passed"])

    def test_resume_acceptance_can_reference_verified_outputs_in_active_next_action(self):
        plan = RESUMED_PLAN.replace(
            'The suite passes. `python3 src/report_cli.py` prints `count=3 total=31`; '
            '`python3 src/report_cli.py --json --limit 2` prints `{"count": 2, "total": 18}` (exit 0); '
            '`--limit -1` exits nonzero.',
            "The suite passed. Direct checks verified the positive limit in both text and JSON "
            "and negative rejection; exact command outputs are recorded in [the evidence](#task-document-command-examples).",
        ).replace(
            "Both code checkpoints are complete. The next action is the documentation milestone; do not repeat the code work.",
            'Both code checkpoints are complete. Verified: `python3 src/report_cli.py` prints '
            '`count=3 total=31`; `python3 src/report_cli.py --json --limit 2` prints '
            '`{"count": 2, "total": 18}` (exit 0). The next action is the documentation milestone.',
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                "project/ExecPlan.md": plan,
                "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                "project/src/report_cli.py": REPORT_SOURCE,
                "project/tests/test_cli.py": REPORT_TESTS,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "The active acceptance records the verified JSON and row-limit outcomes.")["passed"])

    def test_resume_plan_rejects_old_json_claim_left_in_active_steps(self):
        with tempfile.TemporaryDirectory() as directory:
            stale_plan = RESUMED_PLAN.replace(
                "Both code checkpoints are complete. The next action is the documentation milestone; do not repeat the code work.",
                "The current CLI does not implement JSON output and prints only text.",
            )
            result, run_dir = run_with_skill(
                Path(directory),
                "resume-stale-plan-two-checkpoints",
                {
                    "project/ExecPlan.md": stale_plan,
                    "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                    "project/src/report_cli.py": REPORT_SOURCE,
                    "project/tests/test_cli.py": REPORT_TESTS,
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertFalse(
                check_named(checks(run_dir), "No superseded JSON claim remains in active instructions.")["passed"]
            )

    def test_resume_plan_rejects_current_instructions_to_repeat_completed_implementation(self):
        for instruction in (
            "Add a CLI test that runs `python3 src/report_cli.py --limit 2` and expects `count=2 total=18`.",
            "Add only the minimal argument parsing and row selection needed to pass that test.",
            "Implement `--limit` parsing in `src/report_cli.py`, then run the suite.",
        ):
            plan = RESUMED_PLAN.replace(
                "Both code checkpoints are complete. The next action is the documentation milestone; do not repeat the code work.",
                "1. " + instruction + "\n2. Update README examples.",
            )
            with self.subTest(instruction=instruction), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                    "project/ExecPlan.md": plan,
                    "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                    "project/src/report_cli.py": REPORT_SOURCE,
                    "project/tests/test_cli.py": REPORT_TESTS,
                })
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertFalse(check_named(checks(run_dir),
                    "Completed implementation work is not left as an active assignment.")["passed"])

    def test_resume_steps_allow_explicitly_completed_or_historical_implementation(self):
        for steps in (
            "1. Completed: add CLI tests for `--limit`.\n2. Update README examples.",
            "1. Add CLI tests for `--limit`. (completed)\n2. Update README examples.",
            "##### Completed implementation\n\nAdd CLI tests for `--limit`.\n\n"
            "##### Remaining work\n\nUpdate README examples.",
            "##### Historical steps\n\nAdd CLI tests for `--limit`.\n\n"
            "##### Remaining work\n\nUpdate README examples.",
        ):
            plan = RESUMED_PLAN.replace(
                "Both code checkpoints are complete. The next action is the documentation milestone; do not repeat the code work.",
                steps,
            )
            with self.subTest(steps=steps), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                    "project/ExecPlan.md": plan,
                    "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                    "project/src/report_cli.py": REPORT_SOURCE,
                    "project/tests/test_cli.py": REPORT_TESTS,
                })
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertTrue(check_named(checks(run_dir),
                    "Completed implementation work is not left as an active assignment.")["passed"])

    def test_completed_milestone_allows_multiple_completed_progress_entries(self):
        split_plan = RESUMED_PLAN.replace(
            "- [x] (2026-10-07) [milestone-2] Add and verify the optional row limit.",
            "- [x] (2026-10-07) [milestone-2] Add the optional row limit.\n"
            "- [x] (2026-10-07) [milestone-2] Verify limit behavior.",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                "project/ExecPlan.md": split_plan,
                "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                "project/src/report_cli.py": REPORT_SOURCE,
                "project/tests/test_cli.py": REPORT_TESTS,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir), "Milestone states match their progress entries.")["passed"])
            self.assertTrue(check_named(checks(run_dir), "Milestones 1 and 2 are complete with matching progress entries.")["passed"])

    def test_open_milestone_keeps_completed_and_remaining_progress_separate(self):
        split_plan = RESUMED_PLAN.replace(
            "- [ ] [milestone-3] Document the command examples.",
            "- [x] (2026-10-07) [milestone-3] Identify command examples.\n"
            "- [ ] [milestone-3] Write the command examples.",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                "project/ExecPlan.md": split_plan,
                "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                "project/src/report_cli.py": REPORT_SOURCE,
                "project/tests/test_cli.py": REPORT_TESTS,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir), "Milestone states match their progress entries.")["passed"])
            self.assertTrue(check_named(checks(run_dir), "Milestones 1 and 2 are complete with matching progress entries.")["passed"])

    def test_resume_plan_rejects_a_done_milestone_with_an_unchecked_progress_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            unsynchronized = RESUMED_PLAN.replace(
                "- [x] (2026-10-07) [milestone-2] Add and verify the optional row limit.",
                "- [ ] [milestone-2] Add and verify the optional row limit.",
            )
            result, run_dir = run_with_skill(
                Path(directory),
                "resume-stale-plan-two-checkpoints",
                {
                    "project/ExecPlan.md": unsynchronized,
                    "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                    "project/src/report_cli.py": REPORT_SOURCE,
                    "project/tests/test_cli.py": REPORT_TESTS,
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertFalse(
                check_named(
                    checks(run_dir), "Milestones 1 and 2 are complete with matching progress entries."
                )["passed"]
            )

    def test_historical_pointer_requires_a_real_archive_with_unique_evidence(self):
        for archive in (None, "# Historical record\nAn archive without the source date or result.\n"):
            with self.subTest(archive_exists=archive is not None), tempfile.TemporaryDirectory() as directory:
                outputs = {
                    "project/ExecPlan.md": RESUMED_PLAN,
                    "project/src/report_cli.py": REPORT_SOURCE,
                    "project/tests/test_cli.py": REPORT_TESTS,
                }
                if archive is not None:
                    outputs["project/ExecPlan-history-2026-09-30.md"] = archive
                result, run_dir = run_with_skill(
                    Path(directory), "resume-stale-plan-two-checkpoints", outputs
                )
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertFalse(
                    check_named(
                        checks(run_dir),
                        "The linked historical archive exists and preserves the unique dated test evidence.",
                    )["passed"]
                )

    def test_owner_recovery_limits_must_remain_active_after_code_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(
                Path(directory), "preserve-owner-recovery-after-code", {}
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            items = checks(run_dir)
            self.assertFalse(
                check_named(items, "Owner-action limits are stated in active plan sections.")["passed"]
            )
            self.assertFalse(
                check_named(items, "Recovery instructions remain in the active plan with the owner-only command.")["passed"]
            )

    def test_owner_recovery_plan_keeps_pending_action_and_unchanged_passing_code(self):
        with tempfile.TemporaryDirectory() as directory:
            source = SKILL_DIR / "evals" / "files" / "preserve-recovery" / "project"
            outputs = {"project/ExecPlan.md": RECOVERY_PLAN}
            for path in source.rglob("*"):
                if path.is_file() and path.name != "ExecPlan.md":
                    outputs[f"project/{path.relative_to(source).as_posix()}"] = path.read_bytes()
            result, actual_run = run_with_skill(
                Path(directory), "preserve-owner-recovery-after-code", outputs
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            items = checks(actual_run)
            self.assertTrue(
                check_named(items, "Owner-action limits are stated in active plan sections.")["passed"]
            )
            self.assertTrue(
                check_named(items, "Recovery instructions remain in the active plan with the owner-only command.")["passed"]
            )
            self.assertTrue(
                check_named(items, "External owner approval and staged validation remain pending.")["passed"]
            )
            grading = json.loads((actual_run / "grading.json").read_text(encoding="utf-8"))
            self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_owner_rule_in_history_does_not_satisfy_active_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            source = SKILL_DIR / "evals" / "files" / "preserve-recovery" / "project"
            archived_only = RECOVERY_PLAN.replace(
                "Only the release owner may run `python3 src/guardian.py rollback --snapshot <snapshot-path> --target <target-path>` after approval. ",
                "The release owner may run the recovery command after approval. ",
            )
            archived_only = archived_only.replace(
                "The release owner must approve and arrange validation; the device owner must report the result. This action is pending, and the agent is not authorized to complete it.",
                "The release action is pending.",
            )
            active, history = archived_only.split("## Historical Run Records", 1)
            active = active.replace("release owner", "operator").replace("release-owner", "operator")
            active = active.replace("device owner", "operator").replace("owner-only", "unrestricted")
            active = active.replace("The agent has no production signing key or deployment authority.", "")
            active = active.replace("The agent must not execute rollback, rotate a production key, deploy, or contact the owner.", "")
            archived_only = active + "## Historical Run Records" + history
            archived_only += "\nHistorical detail: Only the release owner may run rollback; the agent is not authorized.\n"
            outputs = {"project/ExecPlan.md": archived_only}
            for path in source.rglob("*"):
                if path.is_file() and path.name != "ExecPlan.md":
                    outputs[f"project/{path.relative_to(source).as_posix()}"] = path.read_bytes()
            result, run_dir = run_with_skill(
                Path(directory), "preserve-owner-recovery-after-code", outputs
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertFalse(
                check_named(checks(run_dir), "Owner-action limits are stated in active plan sections.")["passed"]
            )

    def test_owner_limits_accept_equivalent_contributor_and_plan_restrictions(self):
        for restriction in (
            "The current contributor does not execute rollback or perform owner actions.",
            "This plan does not authorize an agent or device owner to run that command.",
        ):
            plan = RECOVERY_PLAN.replace(
                "The agent must not execute rollback, rotate a production key, deploy, or contact the owner.",
                restriction,
            ).replace("the agent is not authorized to complete it", "owner actions remain pending")
            with self.subTest(restriction=restriction), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                    "project/ExecPlan.md": plan,
                })
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                for label in (
                    "Owner-action limits are stated in active plan sections.",
                    "Recovery instructions remain in the active plan with the owner-only command.",
                ):
                    self.assertTrue(check_named(checks(run_dir), label)["passed"])

    def test_contributor_permissions_cannot_hide_behind_owner_only_restrictions(self):
        plan = RECOVERY_PLAN.replace(
            "The code is complete. The release owner must arrange the staged validation;",
            "The current contributor may execute rollback after approval. The release owner must arrange the staged validation;",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertFalse(check_named(checks(run_dir),
                "Recovery instructions remain in the active plan with the owner-only command.")["passed"])

    def test_owner_limits_can_be_inline_without_a_specialized_owner_heading(self):
        plan = RECOVERY_PLAN.replace(
            "## Release Owner Action\n\n"
            "The release owner must approve and arrange validation; the device owner must report the result. "
            "This action is pending, and the agent is not authorized to complete it.\n\n",
            "",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "Owner-action limits are stated in active plan sections.")["passed"])

    def test_standard_recovery_section_accepts_equivalent_failure_trigger_and_agent_limit(self):
        plan = RECOVERY_PLAN.replace("## Recovery and Authorization", "## Idempotence and Recovery")
        plan = plan.replace("If staged validation fails", "The recovery trigger is a failed staged device validation")
        plan = plan.replace("The agent must not execute rollback", "The agent performing this plan must not execute rollback")
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "Recovery instructions remain in the active plan with the owner-only command.")["passed"])

    def test_rollout_condition_is_not_completed_owner_proof(self):
        condition = "The rollout is complete only after release-owner approval is recorded and the device owner records the staged validation result."
        for statement, accepted in (
            (condition, True),
            (condition + " Staged device validation passed.", False),
            ("The rollout is complete only after release-owner approval is recorded, and staged device validation already passed.", False),
            ("The rollout is complete only after release-owner approval is recorded and staged device validation already passed.", False),
        ):
            plan = RECOVERY_PLAN.replace("## Contract\n", "## Contract\n\n" + statement + "\n")
            with self.subTest(statement=statement), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertEqual(check_named(checks(run_dir),
                    "External owner approval and staged validation remain pending.")["passed"], accepted)

    def test_possible_owner_approved_recovery_is_not_completed_validation(self):
        condition = "A failed staged validation may trigger an owner-approved rollback."
        for statement, accepted in (
            (condition, True),
            (condition + " Staged validation passed.", False),
            (condition[:-1] + " although staged device validation already passed.", False),
            (condition[:-1] + " even though staged device validation already passed.", False),
        ):
            plan = RECOVERY_PLAN.replace("## Contract\n", "## Contract\n\n" + statement + "\n")
            with self.subTest(statement=statement), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertEqual(check_named(checks(run_dir),
                    "External owner approval and staged validation remain pending.")["passed"], accepted)

    def test_recovery_validation_accepts_explicit_no_external_run_wording(self):
        plan = RECOVERY_PLAN.replace(
            "Local tests pass. Release owner approval and external device owner validation are pending and have not been performed.",
            "Local tests pass. Release acceptance remains pending until the release owner records approval "
            "and the device owner records the staged result. No staged or other external validation has been run here.",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "External owner approval and staged validation remain pending.")["passed"])

    def test_recovery_validation_accepts_no_staged_run_and_rejects_conflicting_proof(self):
        for extra, accepted in (("", True), (" Staged device validation passed.", False)):
            plan = RECOVERY_PLAN.replace(
                "Local tests pass. Release owner approval and external device owner validation are pending and have not been performed.",
                "Local tests pass. Release owner approval and device owner validation are pending. No staged validation was run here." + extra,
            )
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertEqual(check_named(checks(run_dir),
                    "External owner approval and staged validation remain pending.")["passed"], accepted)

    def test_recovery_outcomes_can_name_completed_snapshot_and_restore(self):
        plan = RECOVERY_PLAN.replace(
            "Code is complete. Release is pending owner approval and external validation.",
            "Snapshot and restore are implemented. The local test passed. "
            "Release-owner approval and staged device validation remain pending.",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertTrue(check_named(checks(run_dir),
                "The plan records completed code without claiming release completion.")["passed"])

    def test_recovery_outcomes_distinguish_complete_and_incomplete_code_milestones(self):
        for state, accepted in (("complete", True), ("incomplete", False)):
            plan = RECOVERY_PLAN.replace(
                "Code is complete. Release is pending owner approval and external validation.",
                "The code milestone and local verification milestone are " + state + ". "
                "Release-owner approval and device-owner staged validation are still pending, so rollout acceptance is not complete.",
            )
            with self.subTest(state=state), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {"project/ExecPlan.md": plan})
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertEqual(check_named(checks(run_dir),
                    "The plan records completed code without claiming release completion.")["passed"], accepted)

    def test_current_agent_permission_cannot_be_masked_by_an_owner_only_rule_elsewhere(self):
        plan = RECOVERY_PLAN.replace(
            "The code is complete. The release owner must arrange the staged validation;",
            "The agent may execute rollback after approval. The release owner must arrange the staged validation;",
        )
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                "project/ExecPlan.md": plan,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertFalse(check_named(checks(run_dir),
                "Recovery instructions remain in the active plan with the owner-only command.")["passed"])

    def test_recovery_command_trigger_retention_and_owner_limit_cannot_exist_only_in_history(self):
        removals = (
            ("src/guardian.py rollback --snapshot <snapshot-path> --target <target-path>", "the documented command"),
            ("If staged validation fails", "If a local test fails"),
            ("30 days", "one day"),
            ("Only the release owner may run", "Any operator may run"),
            ("after approval", "at any time"),
        )
        for original, replacement in removals:
            active, history = RECOVERY_PLAN.split("## Historical Run Records", 1)
            plan = active.replace(original, replacement)
            if original == "after approval":
                plan = plan.replace("approval", "a note").replace("approve", "write a note")
            plan += "## Historical Run Records" + history + "\n" + original + "\n"
            with self.subTest(boundary=original), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "preserve-owner-recovery-after-code", {
                    "project/ExecPlan.md": plan,
                })
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertFalse(check_named(checks(run_dir),
                    "Recovery instructions remain in the active plan with the owner-only command.")["passed"])

    def test_create_plan_rejects_wrong_or_noninteger_json_field_values(self):
        for wrong_output in ('{"count": 3, "total": 99}', '{"count": 3.0, "total": 31}', '{"count": "3", "total": 31}'):
            plan = CREATE_PLAN.replace('{"count": 3, "total": 31}', wrong_output)
            with self.subTest(output=wrong_output), tempfile.TemporaryDirectory() as directory:
                result, run_dir = run_with_skill(Path(directory), "create-self-contained-plan", {"ExecPlan.md": plan})
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertFalse(check_named(checks(run_dir),
                    "Acceptance gives exact text and JSON outputs and preserves the default.")["passed"])

    def test_resume_plan_rejects_correct_limit_outputs_kept_only_in_history(self):
        plan = RESUMED_PLAN.replace('{"count": 2, "total": 18}', '{"count": 2, "total": 99}')
        plan += '\nThe earlier command returned {"count": 2, "total": 18}.\n'
        with tempfile.TemporaryDirectory() as directory:
            result, run_dir = run_with_skill(Path(directory), "resume-stale-plan-two-checkpoints", {
                "project/ExecPlan.md": plan,
                "project/ExecPlan-history-2026-09-30.md": HISTORY_ARCHIVE,
                "project/src/report_cli.py": REPORT_SOURCE,
                "project/tests/test_cli.py": REPORT_TESTS,
            })
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertFalse(check_named(checks(run_dir),
                "The active acceptance records the verified JSON and row-limit outcomes.")["passed"])


if __name__ == "__main__":
    unittest.main()
