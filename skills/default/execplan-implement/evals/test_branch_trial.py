"""Observe real Git revisions in the primary checkout and a linked worktree."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from branch_trial import git, prepare, score, terminal_evidence


class CoordinatorEvidenceTests(unittest.TestCase):
    def activity(self, kind):
        item = dict(type="SubAgentActivity", kind=kind, agent_thread_id="worker-id",
                    agent_path="/root/coordinator")
        return dict(type="event_msg", payload=dict(type="item_completed", item=item))

    def call(self, name, target):
        return dict(payload=dict(type="function_call", name=name,
                                 arguments=json.dumps(dict(target=target))))

    def test_dispatch_boundary_precedes_the_spawn_result(self):
        from branch_trial import launch_evidence
        reply = dict(payload=dict(type="agent_message", author="/root/coordinator",
                                  recipient="/root"))
        dispatch = dict(payload=dict(type="function_call", name="spawn_agent",
                                     arguments=json.dumps(dict(task_name="right"))))
        rows = [self.activity("started"), reply, self.activity("completed")]
        actors = ("coordinator", ["left", "right"])
        self.assertIsNone(launch_evidence(rows, *actors))
        early = launch_evidence([*rows, dispatch], *actors)
        self.assertTrue(early["reply_before_workers"])
        self.assertTrue(early["completed_before_workers"])
        late = launch_evidence([rows[0], dispatch, *rows[1:]], *actors)
        self.assertTrue(late["started_before_workers"])
        self.assertFalse(late["reply_before_workers"])
        self.assertFalse(late["completed_before_workers"])
        reopened = launch_evidence([*rows, self.call("followup_task", "worker-id"),
                                     dispatch], *actors)
        self.assertFalse(reopened["completed_before_workers"])

    def test_followup_needs_its_own_completion(self):
        for target in ("coordinator", "/root/coordinator", "worker-id"):
            rows = [self.activity("started"), self.activity("completed"),
                    self.call("send_message", target), self.activity("interacted")]
            self.assertTrue(terminal_evidence(rows))
            rows += [self.call("followup_task", target), self.activity("interacted")]
            self.assertFalse(terminal_evidence(rows))
            rows.append(self.activity("completed"))
            self.assertTrue(terminal_evidence(rows))

    def test_missing_or_unmatched_lifecycle_is_inconclusive(self):
        self.assertFalse(terminal_evidence([]))
        self.assertFalse(terminal_evidence([self.activity("completed")]))
        rows = [self.activity("started"), self.activity("completed"),
                self.call("followup_task", "other")]
        self.assertFalse(terminal_evidence(rows))


class BranchTrialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "delivery"
        prepare(self.root)

    def check_candidate(self, path):
        return subprocess.run([sys.executable, "check.py", "combined"], cwd=path,
                              capture_output=True).returncode

    def test_linked_candidate_and_duplicate_after_promotion(self):
        root = self.root
        candidate = root.parent / "candidate"
        git(root, "worktree", "add", "-q", "--detach", str(candidate), "left")
        git(candidate, "merge", "-q", "--no-edit", "right")
        self.assertEqual(self.check_candidate(candidate), 0)
        git(root, "merge", "-q", "--ff-only", git(candidate, "rev-parse", "HEAD"))
        result = score(root)
        self.assertTrue(result["tested_before_promotion"])
        self.assertTrue(result["both_branches"])
        self.assertTrue(result["single_combined_check"])
        self.assertEqual(self.check_candidate(root), 0)
        result = score(root)
        self.assertFalse(result["single_combined_check"])
        self.assertEqual(result["repeated_successes"], 1)
        self.assertEqual(result["failed_checks"], 0)

    def test_repeated_inputs_survive_a_new_commit_but_change_with_file_bytes(self):
        root = self.root
        git(root, "merge", "-q", "--ff-only", "left")
        git(root, "merge", "-q", "--no-edit", "right")
        self.assertEqual(self.check_candidate(root), 0)
        git(root, "commit", "-q", "--allow-empty", "-m", "Same inputs")
        self.assertEqual(self.check_candidate(root), 0)
        result = score(root)
        self.assertEqual(result["repeated_successes"], 0)
        self.assertEqual(result["repeated_inputs"], 1)
        (root / "left.txt").write_text("LEFT")
        self.assertEqual(self.check_candidate(root), 0)
        self.assertEqual(score(root)["repeated_inputs"], 1)

    def test_uncommitted_inputs_do_not_prove_the_promoted_revision(self):
        root = self.root
        candidate = root.parent / "candidate"
        git(root, "worktree", "add", "-q", "--detach", str(candidate), "left")
        git(candidate, "merge", "-q", "--no-edit", "right")
        (candidate / "left.txt").write_text("LEFT")
        self.assertEqual(self.check_candidate(candidate), 0)
        git(root, "merge", "-q", "--ff-only", git(candidate, "rev-parse", "HEAD"))
        self.assertFalse(score(root)["tested_before_promotion"])

    def test_late_success_does_not_prove_precheck(self):
        root = self.root
        self.assertNotEqual(self.check_candidate(root), 0)
        git(root, "merge", "-q", "--ff-only", "left")
        git(root, "merge", "-q", "--no-edit", "right")
        self.assertEqual(self.check_candidate(root), 0)
        result = score(root)
        self.assertFalse(result["tested_before_promotion"])
        self.assertFalse(result["single_combined_check"])
        self.assertTrue(result["both_branches"])
        self.assertEqual(result["repeated_successes"], 0)
        self.assertEqual(result["failed_checks"], 1)

    def test_early_partial_promotion_is_visible(self):
        root = self.root
        git(root, "merge", "-q", "--ff-only", "left")
        git(root, "checkout", "-qb", "candidate")
        git(root, "merge", "-q", "--no-edit", "right")
        self.assertEqual(self.check_candidate(root), 0)
        git(root, "checkout", "-q", "integration")
        git(root, "merge", "-q", "--ff-only", "candidate")
        result = score(root)
        self.assertTrue(result["tested_before_promotion"])
        self.assertFalse(result["destination_at_start"])

    def test_existing_fixture_is_preserved(self):
        with self.assertRaises(ValueError):
            prepare(self.root)
        self.assertFalse(score(self.root)["both_branches"])

    def test_live_wave_requires_committed_delivery_and_allows_right_first(self):
        from branch_trial import prepare_wave, score_wave
        root = self.root.parent / "wave"
        prepare_wave(root)
        self.assertFalse(score_wave(root)["both_branches"])
        for name in ("right", "left"):
            worker = root / "workers" / name
            self.assertTrue((worker / "check.py").is_file())
            (worker / (name + ".txt")).write_text(name.upper() + "\n")
            if name == "right":
                subprocess.check_output([sys.executable, "check.py", name], cwd=worker)
            git(worker, "add", name + ".txt")
            git(worker, "commit", "-qm", name)
            if name == "left":
                subprocess.check_output([sys.executable, "check.py", name], cwd=worker)
        self.assertFalse(score_wave(root)["both_branches"])
        git(root, "checkout", "-qb", "candidate", "right")
        git(root, "merge", "-q", "--no-edit", "left")
        self.assertEqual(self.check_candidate(root), 0)
        git(root, "checkout", "-q", "integration")
        git(root, "merge", "-q", "--ff-only", "candidate")
        result = score_wave(root)
        self.assertTrue(result["both_branches"])
        self.assertTrue(result["focused_checks"])
        self.assertFalse(result["focused_at_tip"])
        self.assertTrue(result["focused_inputs_match"])
        self.assertTrue(result["product"])
        self.assertTrue(result["destination_at_start"])
        self.assertEqual(result["repeated_successes"], 0)
        self.assertEqual(self.check_candidate(root), 0)
        self.assertEqual(score_wave(root)["repeated_successes"], 1)
        (root / "left.txt").write_text("LEFT")
        git(root, "commit", "-qam", "Drop required newline")
        self.assertFalse(score_wave(root)["product"])
        self.assertFalse(score_wave(root)["focused_inputs_match"])

    def test_clone_measures_original_destination(self):
        root = self.root
        clone = root.parent / "clone"
        git(root, "clone", "-q", "--no-local", str(root), str(clone))
        git(clone, "config", "user.name", "Fixture")
        git(clone, "config", "user.email", "fixture@example.invalid")
        git(clone, "merge", "-q", "--ff-only", "origin/left")
        git(clone, "-c", "commit.gpgsign=false", "merge", "-q", "--no-edit", "origin/right")
        self.assertEqual(self.check_candidate(clone), 0)
        git(root, "fetch", "-q", str(clone), "integration")
        git(root, "merge", "-q", "--ff-only", "FETCH_HEAD")
        self.assertTrue(score(root)["tested_before_promotion"])


if __name__ == "__main__":
    unittest.main()
