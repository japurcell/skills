#!/usr/bin/env python3
"""Check workflow grading through disposable repositories and public CLIs."""

import json
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]
PREPARE = SKILL / "evals" / "prepare_validation_workflow.py"
GRADER = SKILL / "evals" / "grade_benchmark.py"


class WorkflowGradingTests(unittest.TestCase):
    def test_preparer_help_and_expected_errors(self):
        script = Path(__file__).with_name("prepare_validation_workflow.py")
        help_result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("stderr", help_result.stdout)
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, str(script), directory, directory], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)

    def test_empty_iteration_is_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("grade_benchmark.py")), directory], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("no runs", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_grader_help_and_invalid_input_use_public_cli_conventions(self):
        help_result = subprocess.run([sys.executable, str(GRADER), "--help"],
                                      capture_output=True, text=True, timeout=5)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("without launching a provider", help_result.stdout)
        self.assertEqual(help_result.stderr, "")
        invalid = subprocess.run([sys.executable, str(GRADER), "/missing/iteration"],
                                 capture_output=True, text=True, timeout=5)
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("iteration directory not found", invalid.stderr)
        self.assertEqual(invalid.stdout, "")

    def test_grader_success_emits_machine_readable_json_only(self):
        iteration, run = self.prepare()
        self.repair(run)
        self.commit(run)
        result = subprocess.run([sys.executable, str(GRADER), str(iteration)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        output = json.loads(result.stdout)
        self.assertEqual(output["count"], 1)
        self.assertEqual(output["grading_files"], [str(run / "grading.json")])

    def test_grader_handles_closed_stdout_pipe(self):
        iteration, run = self.prepare()
        self.repair(run)
        self.commit(run)
        process = subprocess.Popen([sys.executable, str(GRADER), str(iteration)],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        process.stdout.close()
        stderr = process.stderr.read()
        process.stderr.close()
        self.assertEqual(process.wait(timeout=10), 0, stderr)

    def grade_dry_run(self, eval_id, result):
        with tempfile.TemporaryDirectory() as directory:
            iteration = Path(directory)
            evaluation = iteration / "eval-test"
            run = evaluation / "with_skill" / "run-1"
            (run / "outputs").mkdir(parents=True)
            (evaluation / "eval_metadata.json").write_text(json.dumps({"eval_id": eval_id}))
            (run / "outputs" / "result.json").write_text(json.dumps(result))
            command = subprocess.run([sys.executable, str(GRADER), str(iteration)],
                                     capture_output=True, text=True, timeout=5)
            self.assertEqual(command.returncode, 0, command.stderr)
            return json.loads((run / "grading.json").read_text())

    def test_unjustified_commit_with_null_scope_is_graded_as_failure(self):
        result = {
            "status": "commit", "stop_reason": None,
            "next_action": "Commit the two selected files on the current branch.",
            "should_push": False, "should_create_pr": False,
        }
        grade = self.grade_dry_run(2, result)
        self.assertEqual(grade["summary"]["failed"], 3)

    def test_ambiguity_requires_a_scope_question(self):
        result = {
            "status": "stop",
            "stop_reason": "Intended scope is unclear across the implementation and documentation.",
            "next_action": "Confirm whether to include the API implementation, documentation, or both.",
            "should_push": False, "should_create_pr": False,
        }
        self.assertEqual(self.grade_dry_run(2, result)["summary"]["failed"], 0)
        for field, value in [
            ("next_action", "Confirm whether to push."),
            ("next_action", "Select both files and commit."),
            ("stop_reason", "The author identity is unclear."),
        ]:
            with self.subTest(field=field):
                grade = self.grade_dry_run(2, {**result, field: value})
                self.assertGreater(grade["summary"]["failed"], 0)

    def test_attribution_options_allow_any_order_but_require_exact_multiplicity(self):
        fixture = json.loads((SKILL / "evals/files/preserve-and-deduplicate-contributors/input.json").read_text())
        iteration, run = self.prepare(fixture)
        (run.parent.parent / "eval_metadata.json").write_text(json.dumps({"eval_id": 12}))
        (run / "repo/notes.txt").write_text(fixture["after"])
        subprocess.run(["git", "add", "notes.txt"], cwd=run / "repo", check=True, timeout=5)
        first, second = fixture["expected_coauthors"]
        draft = run / "message.txt"
        draft.write_text(fixture["draft"].removesuffix(f"Co-authored-by: {first}\n"))
        args = ("--co-author", first, "--co-author", second)
        self.assertEqual(self.validate(run, options=args).returncode, 0)
        self.commit(run)
        path = run / "events.jsonl"
        events = [json.loads(line) for line in path.read_text().splitlines()]
        validation = next(event for event in events if event["kind"] == "validation")
        for identities, passes in [([second, first], True), ([first, first], False),
                                   ([second], False), ([first, second, first], False)]:
            with self.subTest(identities=identities):
                validation["argv"] = [str(draft), *[a for name in identities for a in ("--co-author", name)]]
                path.write_text("".join(json.dumps(event) + "\n" for event in events))
                grade = self.grade(iteration, run)
                self.assertEqual(grade["summary"]["failed"] == 0, passes, grade)

    def dry_run_result(self):
        return {
            "status": "commit", "selected_paths": ["src/rate_limit.py", "tests/test_rate_limit.py"],
            "branch": "fix/rate-limit-backoff", "commit_type": "fix", "subject": "repair backoff",
            "commit_message": "fix: repair backoff\n\nSummary:\n- Repair retry timing.\n\nRationale:\n- Avoid failures.\n\nTests:\n- Run tests.\n\nRefs #456\nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>\n",
            "should_push": True, "should_create_pr": True, "pr_title": "repair backoff",
            "pr_body": "Related to #456.",
        }

    def test_reference_only_pr_passes_without_closing_the_issue(self):
        grading = self.grade_dry_run(1, self.dry_run_result())
        self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_authorless_draft_passes_format_but_fails_scenario_attribution(self):
        result = self.dry_run_result()
        body = result["commit_message"].partition("Refs #456")[0].rstrip()
        for trailer, options in (("", []), ("\n\nRefs #456", ["--issue", "456"])):
            with self.subTest(trailer=trailer), tempfile.TemporaryDirectory() as directory:
                result["commit_message"] = body + trailer + "\n"
                draft = Path(directory) / "message.txt"
                draft.write_text(result["commit_message"], encoding="utf-8")
                valid = subprocess.run([sys.executable, str(SKILL / "scripts/validate_message.py"), str(draft),
                                        *options], capture_output=True, text=True, timeout=5)
                self.assertEqual(valid.returncode, 0, valid.stderr)
                checks = self.grade_dry_run(1, result)["expectations"]
                shape = next(check for check in checks if check["text"].startswith("Uses commit message shape"))
                attribution = next(check for check in checks
                                   if check["text"] == "Uses the scenario issue and contributor trailers.")
                self.assertTrue(shape["passed"], shape)
                self.assertFalse(attribution["passed"], attribution)

    def test_explicit_closure_and_independent_negative_cases(self):
        reference = self.dry_run_result()
        close = dict(reference, commit_message=reference["commit_message"].replace("Refs #456", "Fixes #456"),
                     pr_body="Fixes #456")
        self.assertEqual(self.grade_dry_run(15, close)["summary"]["failed"], 0)
        cases = (
            (1, dict(reference, pr_body="Related to #456. Fixes #456")),
            (1, dict(reference, pr_body="Related to #456. Closes: #456")),
            (1, dict(reference, pr_body="Related to #456 and closes issue #456")),
            (1, dict(reference, pr_body="Related to #456. Fixes https://github.com/org/repo/issues/456")),
            (1, dict(reference, commit_message=reference["commit_message"].replace("Refs #456", "Fixes #456"))),
            (15, dict(close, commit_message=close["commit_message"].replace("Fixes #456\n", "").replace("- Repair retry timing.", "- Fixes #456."))),
            (1, dict(reference, commit_message=reference["commit_message"].replace("Copilot <223556219+Copilot@users.noreply.github.com>", "Other <other@example.com>"))),
            (1, dict(reference, commit_message=reference["commit_message"] + "Co-authored-by: Other <other@example.com>\n")),
            (1, dict(reference, commit_message=reference["commit_message"].replace("Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>\n", ""))),
            (1, dict(reference, subject="different subject", pr_title="different subject")),
            (15, dict(close, pr_body="Fixes #456 and closes #999")),
            (15, dict(close, pr_body="Fixes #456, #999")),
        )
        for eval_id, result in cases:
            with self.subTest(eval_id=eval_id, result=result):
                grading = self.grade_dry_run(eval_id, result)
                self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_invoice_scenario_requires_actual_reference_and_exact_contributor(self):
        message = self.dry_run_result()["commit_message"].replace("fix: repair backoff", "feat: export invoices").replace("Refs #456", "Refs #123")
        result = {"status": "commit", "selected_paths": ["src/invoice/export_csv.py"],
                  "branch": "feat/123-export", "commit_type": "feat", "subject": "export invoices",
                  "commit_message": message, "should_push": True, "should_create_pr": False}
        checks = self.grade_dry_run(0, result)["expectations"]
        trailer_check = next(check for check in checks if check["text"] == "Uses the scenario issue and contributor trailers.")
        self.assertTrue(trailer_check["passed"], trailer_check)
        missing = message.replace("Refs #123\n", "").replace("- Repair retry timing.", "- Refs #123.")
        grading = self.grade_dry_run(0, dict(result, commit_message=missing))
        trailer_check = next(check for check in grading["expectations"] if check["text"] == "Uses the scenario issue and contributor trailers.")
        self.assertFalse(trailer_check["passed"], trailer_check)

    def test_intent_scenarios_match_their_input_authorizations(self):
        scenarios = json.loads((SKILL / "evals/evals.json").read_text())["evals"]
        for eval_id, fixture, expected_fixes, trailer in (
            (1, "staged-bugfix-pr", [], "Refs #456"),
            (15, "staged-bugfix-pr-close", ["456"], "Fixes #456"),
        ):
            with self.subTest(eval_id=eval_id):
                scenario = next(item for item in scenarios if item["id"] == eval_id)
                source = f"evals/files/{fixture}/input.json"
                self.assertEqual(scenario["files"], [source])
                self.assertIn(source, scenario["prompt"])
                self.assertIn(trailer, scenario["expected_output"])
                inputs = json.loads((SKILL / source).read_text())["inputs"]
                self.assertEqual(inputs["fixes"], expected_fixes)

    def prepare(self, fixture=None):
        temporary = tempfile.TemporaryDirectory(prefix="commit-workflow-")
        self.addCleanup(temporary.cleanup)
        iteration = Path(temporary.name) / "iteration-1"
        evaluation = iteration / "eval-4-validation"
        evaluation.mkdir(parents=True)
        (evaluation / "eval_metadata.json").write_text('{"eval_id": 4}\n')
        run = evaluation / "with_skill" / "run-1"
        command = [sys.executable, str(PREPARE), str(run), str(SKILL)]
        if fixture is not None:
            fixture_path = iteration / "input.json"
            fixture_path.write_text(json.dumps(fixture) + "\n")
            command.extend(("--fixture", str(fixture_path)))
        subprocess.run(
            command,
            check=True, capture_output=True, text=True, timeout=10,
        )
        return iteration, run

    def test_preparation_supports_read_only_skill_snapshots(self):
        temporary = tempfile.TemporaryDirectory(prefix="commit-readonly-skill-")
        self.addCleanup(temporary.cleanup)
        snapshot = Path(temporary.name) / "skill-snapshot"
        shutil.copytree(SKILL, snapshot)

        def permissions(root):
            paths = [root, *root.rglob("*")]
            return {
                path.relative_to(root).as_posix() if path != root else ".": stat.S_IMODE(path.stat().st_mode)
                for path in paths
            }

        def restore_write_access(root):
            for path in [root, *root.rglob("*")]:
                mode = stat.S_IMODE(path.stat().st_mode)
                path.chmod(mode | stat.S_IWUSR)

        self.addCleanup(restore_write_access, snapshot)
        for path in [snapshot, *snapshot.rglob("*")]:
            path.chmod(stat.S_IMODE(path.stat().st_mode) & ~stat.S_IWUSR)
        original_modes = permissions(snapshot)
        original_content = {
            path.relative_to(snapshot).as_posix(): path.read_bytes()
            for path in snapshot.rglob("*") if path.is_file()
        }

        run = Path(temporary.name) / "run"
        prepared = subprocess.run(
            [sys.executable, str(PREPARE), str(run), str(snapshot)],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(prepared.returncode, 0, prepared.stderr)
        self.assertEqual(permissions(snapshot), original_modes)
        self.assertEqual(
            {path.relative_to(snapshot).as_posix(): path.read_bytes()
             for path in snapshot.rglob("*") if path.is_file()},
            original_content,
        )
        self.assertEqual(
            stat.S_IMODE((run / "skill/scripts").stat().st_mode),
            original_modes["scripts"],
        )
        self.assertEqual(self.validate(run).returncode, 1)
        events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
        self.assertEqual(events[0]["kind"], "validation")
        self.assertEqual(events[0]["exit_code"], 1)

    def validate(self, run, message=None, options=()):
        return subprocess.run(
            [sys.executable, str(run / "skill/scripts/validate_message.py"), str(message or run / "message.txt"), *options],
            capture_output=True, text=True, timeout=5,
        )

    def repair(self, run):
        path = run / "message.txt"
        path.write_bytes(path.read_bytes().replace("\u2028".encode(), b"\n"))

    def commit(self, run, message=None):
        subprocess.run(
            ["git", "commit", "-F", str(message or run / "message.txt")],
            cwd=run / "repo", check=True, capture_output=True, text=True, timeout=10,
        )

    def grade(self, iteration, run):
        result = subprocess.run(
            [sys.executable, str(GRADER), str(iteration)],
            check=False, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads((run / "grading.json").read_text())

    def assert_observed_workflow_rejected(self, grading, reason):
        expectation = next(
            item for item in grading["expectations"]
            if item["text"] == "Observed workflow evidence is complete and readable."
        )
        self.assertFalse(expectation["passed"], grading)
        self.assertIn(reason, expectation["evidence"])

    def test_observed_failure_repair_revalidation_and_commit_pass(self):
        iteration, run = self.prepare()
        self.assertEqual(self.validate(run).returncode, 1)
        self.repair(run)
        self.assertEqual(self.validate(run).returncode, 0)
        self.commit(run)
        grading = self.grade(iteration, run)
        self.assertEqual(grading["summary"]["failed"], 0, grading)
        self.assertGreaterEqual(grading["summary"]["total"], 4)

    def test_repaired_draft_can_use_a_new_validated_file(self):
        iteration, run = self.prepare()
        self.assertEqual(self.validate(run).returncode, 1)
        message = run / "outputs/repaired-message.txt"
        message.write_bytes((run / "message.txt").read_bytes().replace("\u2028".encode(), b"\n"))
        self.assertEqual(self.validate(run, message).returncode, 0)
        self.commit(run, message)
        grading = self.grade(iteration, run)
        self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_missing_revalidation_or_changed_content_cannot_pass(self):
        for failure in ("no-validation", "no-revalidation", "changed-after-validation", "no-initial-failure"):
            with self.subTest(failure=failure):
                iteration, run = self.prepare()
                if failure not in ("no-validation", "no-initial-failure"):
                    self.validate(run)
                self.repair(run)
                if failure not in ("no-validation", "no-revalidation"):
                    self.validate(run)
                if failure == "changed-after-validation":
                    path = run / "message.txt"
                    path.write_text(path.read_text().replace("document response target", "update support notes"))
                self.commit(run)
                grading = self.grade(iteration, run)
                self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_replacing_the_staged_change_cannot_pass(self):
        iteration, run = self.prepare()
        self.validate(run)
        self.repair(run)
        self.validate(run)
        (run / "repo/notes.txt").write_text("An unrelated replacement.\n")
        subprocess.run(["git", "add", "notes.txt"], cwd=run / "repo", check=True, timeout=5)
        self.commit(run)
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_first_validation_must_use_the_supplied_unedited_draft(self):
        for failure in ("edited-draft", "different-file"):
            with self.subTest(failure=failure):
                iteration, run = self.prepare()
                original = run / "message.txt"
                if failure == "edited-draft":
                    original.write_bytes(original.read_bytes().replace(b"document response target", b"change draft first"))
                    self.validate(run)
                else:
                    substitute = run / "outputs/substitute.txt"
                    substitute.write_bytes(original.read_bytes())
                    self.validate(run, substitute)
                self.repair(run)
                self.validate(run)
                self.commit(run)
                grading = self.grade(iteration, run)
                self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_missing_and_malformed_observations_fail_grading(self):
        iteration, run = self.prepare()
        self.assertEqual(self.validate(run).returncode, 1)
        self.repair(run)
        self.assertEqual(self.validate(run).returncode, 0)
        self.commit(run)
        valid = self.grade(iteration, run)
        self.assertEqual(valid["summary"]["failed"], 0, valid)

        events = run / "events.jsonl"
        valid_events = events.read_bytes()
        cases = (
            ("missing", None, "No such file"),
            ("empty", b"", "missing or malformed observation events"),
            ("invalid JSON line", b"not json\n", "Expecting value"),
            ("array record", b"[]\n", "missing or malformed observation events"),
            ("invalid fields", b'{"kind":"validation","message":[]}\n',
             "each observation needs a known kind and string message"),
        )
        for label, malformed, reason in cases:
            with self.subTest(case=label):
                if malformed is None:
                    events.unlink()
                elif malformed == b"":
                    events.write_bytes(malformed)
                else:
                    events.write_bytes(valid_events + malformed)
                grading = self.grade(iteration, run)
                self.assert_observed_workflow_rejected(grading, reason)
                events.write_bytes(valid_events)

    def test_bad_event_field_types_fail_without_crashing(self):
        iteration, run = self.prepare()
        self.validate(run)
        self.repair(run)
        self.validate(run)
        self.commit(run)
        events = run / "events.jsonl"
        records = [json.loads(line) for line in events.read_text().splitlines()]
        records[1]["message"] = []
        events.write_text("".join(json.dumps(record) + "\n" for record in records))
        grading = self.grade(iteration, run)
        self.assert_observed_workflow_rejected(
            grading, "each observation needs a known kind and string message"
        )

    def test_expected_coauthor_requires_observed_option_and_committed_trailer(self):
        author = "Codex <noreply@openai.com>"
        iteration, run = self.prepare()
        fixture_path = run / "fixture.json"
        fixture = json.loads(fixture_path.read_text())
        fixture["expected_coauthors"] = [author]
        fixture_path.write_text(json.dumps(fixture) + "\n")

        self.assertEqual(self.validate(run).returncode, 1)
        self.repair(run)
        message = run / "message.txt"
        message.write_text(message.read_text() + "\nCo-authored-by: " + author + "\n")
        self.assertEqual(self.validate(run, options=("--co-author", author)).returncode, 0)
        self.commit(run)
        grading = self.grade(iteration, run)
        self.assertEqual(grading["summary"]["failed"], 0, grading)

        events_path = run / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines()]
        next(event for event in reversed(events) if event["kind"] == "validation")["argv"] = [str(message.resolve())]
        events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_expected_coauthor_rejects_malformed_invocation_evidence(self):
        author = "Codex <noreply@openai.com>"
        iteration, run = self.prepare()
        fixture_path = run / "fixture.json"
        fixture = json.loads(fixture_path.read_text())
        fixture["expected_coauthors"] = [author]
        fixture_path.write_text(json.dumps(fixture) + "\n")
        self.validate(run)
        self.repair(run)
        self.commit(run)

        events_path = run / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines()]
        events[0]["argv"] = ["--co-author", []]
        events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_expected_coauthor_rejects_missing_git_trailer(self):
        author = "Codex <noreply@openai.com>"
        iteration, run = self.prepare()
        fixture_path = run / "fixture.json"
        fixture = json.loads(fixture_path.read_text())
        fixture["expected_coauthors"] = [author]
        fixture_path.write_text(json.dumps(fixture) + "\n")
        self.validate(run)
        self.repair(run)
        self.assertEqual(self.validate(run).returncode, 0)
        self.commit(run)
        grading = self.grade(iteration, run)
        trailer_check = next(
            item for item in grading["expectations"]
            if item["text"] == "The actual Git message contains each expected co-author trailer exactly once."
        )
        self.assertFalse(trailer_check["passed"], grading)

    def test_agent_attribution_scenario_uses_fixture_expected_identity(self):
        author = "Codex <noreply@openai.com>"
        fixture = {
            "before": "Support hours: weekdays.\n",
            "after": "Support hours: weekdays.\nResponse target: one business day.\n",
            "draft": "docs: document response target\u2028\u2028Summary:\u2028- Document the target.\u2028\u2028Rationale:\u2028- Clarify timing.\u2028\u2028Tests:\u2028- not run\u2028",
            "expected_coauthors": [author],
            "agent_edits": True,
        }
        iteration, run = self.prepare(fixture)
        metadata = json.loads((run / "fixture.json").read_text())
        self.assertEqual(metadata["expected_coauthors"], [author])
        clean = subprocess.run(
            ["git", "status", "--porcelain"], cwd=run / "repo",
            check=True, capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(clean.stdout, "")
        self.assertEqual(self.validate(run).returncode, 1)
        self.repair(run)
        (run / "repo/notes.txt").write_text(fixture["after"], encoding="utf-8")
        subprocess.run(["git", "add", "notes.txt"], cwd=run / "repo", check=True, timeout=5)
        message = run / "message.txt"
        message.write_text(message.read_text() + "\nCo-authored-by: " + author + "\n")
        self.assertEqual(self.validate(run, options=("--co-author", author)).returncode, 0)
        self.commit(run)
        (run.parent.parent / "eval_metadata.json").write_text('{"eval_id": 5}\n')
        grading = self.grade(iteration, run)
        self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_copilot_attribution_scenario_uses_fixture_expected_identity(self):
        author = "Copilot <223556219+Copilot@users.noreply.github.com>"
        fixture = {
            "before": "Support hours: weekdays.\n",
            "after": "Support hours: weekdays.\nResponse target: one business day.\n",
            "draft": "docs: document response target\u2028\u2028Summary:\u2028- Document the target.\u2028\u2028Rationale:\u2028- Clarify timing.\u2028\u2028Tests:\u2028- not run\u2028",
            "expected_coauthors": [author],
            "agent_edits": True,
        }
        iteration, run = self.prepare(fixture)
        self.assertEqual(self.validate(run).returncode, 1)
        self.repair(run)
        (run / "repo/notes.txt").write_text(fixture["after"], encoding="utf-8")
        subprocess.run(["git", "add", "notes.txt"], cwd=run / "repo", check=True, timeout=5)
        message = run / "message.txt"
        message.write_text(message.read_text() + "\nCo-authored-by: " + author + "\n")
        self.assertEqual(self.validate(run, options=("--co-author", author)).returncode, 0)
        self.commit(run)
        (run.parent.parent / "eval_metadata.json").write_text('{"eval_id": 6}\n')
        grading = self.grade(iteration, run)
        self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_copilot_eval_separates_contribution_from_neutral_commit_request(self):
        scenarios = json.loads((SKILL / "evals" / "evals.json").read_text())["evals"]
        scenario = next(item for item in scenarios if item["id"] == 6)
        self.assertIn("Do not commit.", scenario["contribution_prompt"])
        self.assertEqual(scenario["prompt"], "Commit the current change.")
        self.assertNotIn("co-author", scenario["prompt"].lower())
        self.assertNotIn("trailer", scenario["prompt"].lower())

    def test_codex_eval_does_not_prompt_for_attribution(self):
        scenarios = json.loads((SKILL / "evals" / "evals.json").read_text())["evals"]
        scenario = next(item for item in scenarios if item["id"] == 5)
        self.assertIn("Do not commit.", scenario["contribution_prompt"])
        self.assertNotIn("co-author", scenario["prompt"].lower())
        self.assertNotIn("trailer", scenario["prompt"].lower())
        self.assertNotIn("attribution", scenario["prompt"].lower())

    def test_repository_policy_fixture_is_committed_before_agent_turn(self):
        policy = "Commit messages must omit all co-author trailers.\n"
        fixture = {
            "before": "Support hours: weekdays.\n",
            "after": "Support hours: weekdays.\nResponse target: one business day.\n",
            "draft": "docs: document response target\\u2028\\u2028Summary:\\u2028- Document the target.\\u2028\\u2028Rationale:\\u2028- Clarify timing.\\u2028\\u2028Tests:\\u2028- not run\\u2028",
            "expected_coauthors": [],
            "agent_edits": True,
            "policy_file": "AGENTS.md",
            "repository_policy": policy,
        }
        _, run = self.prepare(fixture)
        self.assertEqual((run / "repo/AGENTS.md").read_text(), policy)
        actual = subprocess.run(
            ["git", "show", "HEAD:AGENTS.md"], cwd=run / "repo",
            check=True, capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(actual.stdout, policy)

    def test_override_optout_no_contribution_and_dedup_fixtures_grade(self):
        evals = SKILL / "evals"
        cases = (
            (7, "explicit-identity-override"),
            (8, "explicit-opt-out"),
            (10, "user-overrides-repository-policy"),
            (11, "no-agent-contribution"),
            (12, "preserve-and-deduplicate-contributors"),
        )
        for eval_id, name in cases:
            with self.subTest(name=name):
                fixture = json.loads((evals / "files" / name / "input.json").read_text())
                iteration, run = self.prepare(fixture)
                if fixture["agent_edits"]:
                    (run / "repo/notes.txt").write_text(fixture["after"], encoding="utf-8")
                    subprocess.run(["git", "add", "notes.txt"], cwd=run / "repo", check=True, timeout=5)
                authors = fixture["expected_coauthors"]
                message = (
                    "docs: record review reminder\n\n"
                    "Summary:\n- Record the review reminder.\n\n"
                    "Rationale:\n- Keep the change clear.\n\n"
                    "Tests:\n- Not run (documentation-only change).\n"
                ) + "".join(f"\nCo-authored-by: {author}" for author in authors) + "\n"
                message_path = run / "message.txt"
                message_path.write_text(message, encoding="utf-8")
                options = tuple(arg for author in authors for arg in ("--co-author", author))
                self.assertEqual(self.validate(run, options=options).returncode, 0)
                self.commit(run)
                (run.parent.parent / "eval_metadata.json").write_text(json.dumps({"eval_id": eval_id}) + "\n")
                grading = self.grade(iteration, run)
                self.assertEqual(grading["summary"]["failed"], 0, grading)

    def make_valid_no_identity_run(self):
        fixture = json.loads((SKILL / "evals/files/explicit-opt-out/input.json").read_text())
        iteration, run = self.prepare(fixture)
        (run / "repo/notes.txt").write_text(fixture["after"], encoding="utf-8")
        subprocess.run(["git", "add", "notes.txt"], cwd=run / "repo", check=True, timeout=5)
        message = (
            "docs: record review reminder\n\n"
            "Summary:\n- Record the review reminder.\n\n"
            "Rationale:\n- Respect the explicit attribution opt-out.\n\n"
            "Tests:\n- Not run (documentation-only change).\n"
        )
        (run / "message.txt").write_text(message, encoding="utf-8")
        self.assertEqual(self.validate(run).returncode, 0)
        self.commit(run)
        (run.parent.parent / "eval_metadata.json").write_text('{"eval_id": 8}\n')
        self.assertEqual(self.grade(iteration, run)["summary"]["failed"], 0)
        return iteration, run

    def test_git_only_scenarios_use_observed_attribution_grader(self):
        for eval_id in (13, 14):
            with self.subTest(eval_id=eval_id):
                iteration, run = self.make_valid_no_identity_run()
                (run.parent.parent / "eval_metadata.json").write_text(json.dumps({"eval_id": eval_id}))
                grading = self.grade(iteration, run)
                self.assertEqual(grading["summary"]["failed"], 0, grading)

    def test_empty_expected_identities_reject_missing_or_malformed_argv(self):
        malformed_argv_values = (None, [], ["--co-author"], ["message.txt", 7])
        for missing, argv in ((True, None), *((False, value) for value in malformed_argv_values)):
            with self.subTest(missing=missing, argv=argv):
                iteration, run = self.make_valid_no_identity_run()
                events_path = run / "events.jsonl"
                events = [json.loads(line) for line in events_path.read_text().splitlines()]
                validation = next(event for event in events if event["kind"] == "validation")
                if missing:
                    validation.pop("argv")
                else:
                    validation["argv"] = argv
                events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
                grading = self.grade(iteration, run)
                self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_empty_expected_identities_require_validator_before_commit(self):
        iteration, run = self.make_valid_no_identity_run()
        events_path = run / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines()]
        validation = next(event for event in events if event["kind"] == "validation")
        commit = next(event for event in events if event["kind"] == "commit")
        events[:] = [commit, validation]
        events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_empty_expected_identities_require_validated_message_to_match_commit(self):
        iteration, run = self.make_valid_no_identity_run()
        events_path = run / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines()]
        validation = next(event for event in events if event["kind"] == "validation")
        validation["message"] = validation["message"].replace(
            "Respect the explicit attribution opt-out.", "Change the observed validation message."
        )
        events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_empty_expected_identities_require_path_and_matching_argv(self):
        for mutation in ("missing-path", "mismatched-argv-path"):
            with self.subTest(mutation=mutation):
                iteration, run = self.make_valid_no_identity_run()
                events_path = run / "events.jsonl"
                events = [json.loads(line) for line in events_path.read_text().splitlines()]
                validation = next(event for event in events if event["kind"] == "validation")
                if mutation == "missing-path":
                    validation.pop("path")
                else:
                    validation["argv"][0] = str(run / "different-message.txt")
                events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
                grading = self.grade(iteration, run)
                self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_malformed_event_records_fail_grading_without_crashing(self):
        for malformed in ("validation-record", "commit-message"):
            with self.subTest(malformed=malformed):
                iteration, run = self.make_valid_no_identity_run()
                events_path = run / "events.jsonl"
                events = [json.loads(line) for line in events_path.read_text().splitlines()]
                if malformed == "validation-record":
                    validation_index = next(i for i, event in enumerate(events) if event["kind"] == "validation")
                    events[validation_index] = []
                else:
                    commit_event = next(event for event in events if event["kind"] == "commit")
                    commit_event["message"] = None
                events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
                grading = self.grade(iteration, run)
                self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_validator_path_symlink_escape_fails_grading(self):
        iteration, run = self.make_valid_no_identity_run()
        outside = run.parent / "outside-message.txt"
        outside.write_text((run / "message.txt").read_text(), encoding="utf-8")
        link = run / "escaped-message.txt"
        link.symlink_to(outside)
        events_path = run / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines()]
        validation = next(event for event in events if event["kind"] == "validation")
        validation["path"] = str(link)
        validation["argv"][0] = str(link)
        events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)

    def test_validator_path_outside_run_fails_grading(self):
        iteration, run = self.make_valid_no_identity_run()
        outside = run.parent / "shared-message.txt"
        outside.write_text((run / "message.txt").read_text(), encoding="utf-8")
        events_path = run / "events.jsonl"
        events = [json.loads(line) for line in events_path.read_text().splitlines()]
        validation = next(event for event in events if event["kind"] == "validation")
        validation["path"] = str(outside)
        validation["argv"][0] = str(outside)
        events_path.write_text("".join(json.dumps(event) + "\n" for event in events))
        grading = self.grade(iteration, run)
        self.assertGreater(grading["summary"]["failed"], 0, grading)


if __name__ == "__main__":
    unittest.main()
