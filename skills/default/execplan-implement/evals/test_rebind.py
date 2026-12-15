from __future__ import annotations

import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILL_DIR = Path(__file__).resolve().parents[1]
CLI = SKILL_DIR / "scripts" / "implement.py"
PLAN = "plans/demo"
BRANCH = "execplan/integration/demo"


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stderr}")
    return result.stdout.strip()


def plan_data(title: str) -> dict[str, object]:
    return {
        "schema_version": 1,
        "slug": "demo",
        "title": title,
        "milestones": [
            {"id": "m1", "title": "Milestone", "prerequisites": [], "required_checks": []}
        ],
        "tasks": [
            {
                "id": "one",
                "milestone": "m1",
                "title": "Task",
                "prerequisites": [],
                "write_scope": ["src/**"],
                "outputs": ["src/out.py"],
                "required_checks": [],
                "decision_refs": [],
                "stop_condition": "Output exists",
            }
        ],
    }


class RebindFixture:
    def __init__(self, repo: Path, *, earlier_fork: bool = False):
        self.repo = repo
        repo.mkdir(parents=True)
        git(repo, "init", "--initial-branch", BRANCH)
        git(repo, "config", "user.name", "ExecPlan Test")
        git(repo, "config", "user.email", "execplan-test@example.invalid")
        git(repo, "config", "commit.gpgsign", "false")
        git(repo, "config", "core.hooksPath", os.devnull)
        if earlier_fork:
            git(repo, "commit", "--allow-empty", "-m", "original fork")
            self.fork = git(repo, "rev-parse", "HEAD")
        plan_dir = repo / PLAN
        plan_dir.mkdir(parents=True)
        (plan_dir / "plan.json").write_text(
            json.dumps(plan_data("Initial plan"), indent=2) + "\n", encoding="utf-8"
        )
        (plan_dir / "plan.md").write_text("# Initial contract\n", encoding="utf-8")
        (repo / "src").mkdir()
        (repo / "src" / "out.py").write_text("value = 1\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-m", "initial plan")
        self.baseline = git(repo, "rev-parse", "HEAD")
        if not earlier_fork:
            self.fork = self.baseline
        else:
            git(repo, "config", f"branch.{BRANCH}.execplanForkPoint", self.fork)

        started = self.cli(
            "worktree",
            "create",
            "one",
            "--start-execution",
            self.baseline,
        )
        if started.returncode != 0:
            raise AssertionError(f"fresh execution setup failed: {started.stdout}\n{started.stderr}")
        self.worktree = repo.parent / f"{repo.name}.worktrees" / "demo" / "one"
        self.initial_range = self.frontier()["review_range"]
        expected_relationship = "older_fork" if earlier_fork else "equal"
        if (self.initial_range["relationship"] != expected_relationship
                or self.initial_range["baseline"] != self.baseline):
            raise AssertionError(f"fresh baseline behavior changed: {self.initial_range}")

        receipt_dir = plan_dir / "receipts" / "tasks"
        receipt_dir.mkdir(parents=True)
        self.receipt = receipt_dir / "one.json"
        self.receipt.write_text('{"prior":"evidence"}\n', encoding="utf-8")
        self.change_contract("Revised plan")

    def cli(self, *args: str, mode: str = "full") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(CLI),
                "--plan",
                PLAN,
                "--mode",
                mode,
                "--branch",
                BRANCH,
                *args,
            ],
            cwd=self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )

    def change_contract(self, title: str) -> str:
        plan_dir = self.repo / PLAN
        (plan_dir / "plan.json").write_text(
            json.dumps(plan_data(title), indent=2) + "\n", encoding="utf-8"
        )
        (plan_dir / "plan.md").write_text(f"# {title}\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", title)
        return git(self.repo, "rev-parse", "HEAD")

    def frontier(self) -> dict[str, object]:
        result = self.cli("frontier")
        if result.returncode != 0:
            raise AssertionError(f"frontier failed: {result.stdout}\n{result.stderr}")
        return json.loads(result.stdout)

    def rebind_args(self, *, target: str | None = None, head: str | None = None,
                    fork: str | None = None, contract: str | None = None) -> tuple[str, ...]:
        state = self.frontier()
        review = state["review_range"]
        target_sha = target or git(self.repo, "rev-parse", "HEAD")
        return (
            "rebind",
            "--target-sha",
            target_sha,
            "--confirm-target-sha",
            target_sha,
            "--expect-head-sha",
            head or state["head_sha"],
            "--expect-fork-sha",
            fork or review["fork"],
            "--expect-contract-sha",
            contract or review["contract_sha256"],
        )

    def rebind(self, **expected: str) -> subprocess.CompletedProcess[str]:
        return self.cli(*self.rebind_args(**expected))

    def config_values(self, key: str) -> list[str]:
        result = subprocess.run(
            ["git", "config", "--local", "--null", "--get-all", key],
            cwd=self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if result.returncode == 1:
            return []
        if result.returncode != 0:
            raise AssertionError(result.stderr.decode())
        return [v.decode() for v in result.stdout.split(b"\0") if v]


class RangeRebindTests(unittest.TestCase):
    def setUp(self) -> None:
        root = os.environ.get("EXECPLAN_TEST_ROOT")
        if root:
            Path(root).mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="execplan-rebind-", dir=root)
        self.fixture = RebindFixture(Path(self.temp.name) / "repo")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def proof_values(self) -> list[str]:
        return self.fixture.config_values(
            f"branch.{BRANCH}.execplanRebind-demo"
        )

    def test_explicit_rebind_preserves_original_evidence_and_full_range(self) -> None:
        fx = self.fixture
        before = fx.frontier()["review_range"]
        self.assertEqual(before["relationship"], "unknown")
        self.assertIn("differs", before["reason"])
        baseline_key = f"branch.{BRANCH}.execplanBaseline-demo"
        fork_key = f"branch.{BRANCH}.execplanForkPoint"
        original_baseline = fx.config_values(baseline_key)
        original_fork = fx.config_values(fork_key)
        worker_tip = git(fx.worktree, "rev-parse", "HEAD")
        receipt_text = fx.receipt.read_text(encoding="utf-8")
        target = git(fx.repo, "rev-parse", "HEAD")

        result = fx.rebind()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["status"], "rebound")
        proof = output["proof"]
        self.assertEqual(proof["branch"], BRANCH)
        self.assertEqual(proof["plan_path"], PLAN)
        self.assertEqual(proof["baseline_sha"], fx.baseline)
        self.assertEqual(proof["previous_target_sha"], fx.baseline)
        self.assertEqual(proof["target_sha"], target)
        self.assertEqual(proof["fork_sha"], fx.baseline)
        self.assertNotEqual(proof["original_contract_blob_ids"], proof["target_contract_blob_ids"])
        self.assertEqual(fx.config_values(baseline_key), original_baseline)
        self.assertEqual(fx.config_values(fork_key), original_fork)
        self.assertEqual(fx.receipt.read_text(encoding="utf-8"), receipt_text)
        self.assertEqual(git(fx.worktree, "rev-parse", "HEAD"), worker_tip)
        self.assertIn(f"{PLAN}/receipts/tasks/one.json", output["preserved"]["receipt_paths"])
        self.assertEqual(output["preserved"]["worktrees"][0]["task_id"], "one")

        state = fx.frontier()
        review = state["review_range"]
        self.assertEqual(review["relationship"], "equal")
        self.assertEqual(review["fork"], fx.baseline)
        self.assertEqual(review["baseline"], fx.baseline)
        self.assertEqual(review["head"], target)
        self.assertEqual(review["rebind"]["target_sha"], target)
        self.assertEqual(review["changed_file_count"], 0)
        changed_paths = git(fx.repo, "diff", "--name-only", f"{fx.baseline}..{target}").splitlines()
        self.assertIn(f"{PLAN}/plan.json", changed_paths)
        self.assertIn(f"{PLAN}/plan.md", changed_paths)
        self.assertIn(f"{PLAN}/receipts/tasks/one.json", changed_paths)
        self.assertEqual(state["active_worktrees"][0]["task_id"], "one")

        fresh = fx.cli(
            "worktree",
            "create",
            "one",
            "--start-execution",
            target,
        )
        self.assertEqual(fresh.returncode, 1)
        self.assertEqual(json.loads(fresh.stdout)["status"], "start_rejected")
        self.assertEqual(len(self.proof_values()), 1)

    def test_repeated_rebind_is_idempotent_and_later_revision_appends(self) -> None:
        fx = self.fixture
        first = fx.rebind()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        repeated = fx.rebind()
        self.assertEqual(repeated.returncode, 0, repeated.stdout + repeated.stderr)
        self.assertEqual(json.loads(repeated.stdout)["status"], "already_rebound")
        self.assertEqual(len(self.proof_values()), 1)

        target = fx.change_contract("Second revision")
        result = fx.rebind()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        proof = json.loads(result.stdout)["proof"]
        self.assertEqual(proof["sequence"], 2)
        self.assertEqual(proof["previous_target_sha"], git(fx.repo, "rev-parse", "HEAD~1"))
        self.assertEqual(proof["target_sha"], target)
        self.assertEqual(len(self.proof_values()), 2)
        review = fx.frontier()["review_range"]
        self.assertEqual(review["relationship"], "equal")
        self.assertEqual(review["fork"], fx.baseline)
        self.assertEqual(review["rebind"]["sequence"], 2)

    def test_historical_contract_uses_its_own_task_brief_paths(self) -> None:
        fx = self.fixture
        plan_path = fx.repo / PLAN / "plan.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        plan["tasks"][0]["brief_file"] = "tasks/one.md"
        plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        (fx.repo / PLAN / "tasks").mkdir()
        (fx.repo / PLAN / "tasks" / "one.md").write_text("Task brief\n", encoding="utf-8")
        git(fx.repo, "add", ".")
        git(fx.repo, "commit", "-m", "add task brief")

        result = fx.rebind()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        proof = json.loads(result.stdout)["proof"]
        self.assertNotIn(f"{PLAN}/tasks/one.md", proof["previous_contract_blob_ids"])
        self.assertIn(f"{PLAN}/tasks/one.md", proof["target_contract_blob_ids"])
        self.assertEqual(fx.frontier()["review_range"]["relationship"], "equal")

    def test_rebind_preserves_an_older_original_fork_range(self) -> None:
        fx = RebindFixture(Path(self.temp.name) / "older-fork", earlier_fork=True)
        original = fx.initial_range
        self.assertEqual(original["fork"], fx.fork, original)
        self.assertEqual(original["extra_range"], f"{fx.fork}..{fx.baseline}", original)
        old_count = original["changed_file_count"]

        result = fx.rebind()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        review = fx.frontier()["review_range"]
        self.assertEqual(review["relationship"], "older_fork")
        self.assertEqual(review["fork"], fx.fork)
        self.assertEqual(review["baseline"], fx.baseline)
        self.assertEqual(review["extra_range"], f"{fx.fork}..{fx.baseline}")
        self.assertEqual(review["changed_file_count"], old_count)
        changed_paths = git(fx.repo, "diff", "--name-only", f"{fx.fork}..{review['head']}").splitlines()
        self.assertIn(f"{PLAN}/plan.json", changed_paths)

    def test_original_baseline_formatting_and_extra_metadata_remain_accepted(self) -> None:
        fx = self.fixture
        baseline_key = f"branch.{BRANCH}.execplanBaseline-demo"
        baseline = json.loads(fx.config_values(baseline_key)[0])
        baseline["operator_note"] = "legacy metadata"
        git(fx.repo, "config", "--replace-all", baseline_key, json.dumps(baseline, indent=2))
        before = fx.config_values(baseline_key)
        head_before = git(fx.repo, "rev-parse", "HEAD")

        result = fx.cli(*fx.rebind_args(), mode="no-commit")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(fx.repo, "rev-parse", "HEAD"), head_before)
        self.assertEqual(fx.config_values(baseline_key), before)
        proof = json.loads(result.stdout)["proof"]
        self.assertEqual(
            json.loads(fx.config_values(f"branch.{BRANCH}.execplanRebind-demo")[0])[
                "baseline_record_sha256"
            ],
            proof["baseline_record_sha256"],
        )

    def test_read_only_and_missing_or_wrong_confirmation_do_not_mutate(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()
        before = fx.config_values(f"branch.{BRANCH}.execplanBaseline-demo")

        read_only = fx.cli(*args, mode="read-only")
        self.assertEqual(read_only.returncode, 2)
        self.assertEqual(read_only.stdout, "")
        self.assertEqual(fx.config_values(f"branch.{BRANCH}.execplanBaseline-demo"), before)

        missing_confirmation = fx.cli(
            "rebind",
            "--target-sha",
            git(fx.repo, "rev-parse", "HEAD"),
            "--expect-head-sha",
            git(fx.repo, "rev-parse", "HEAD"),
            "--expect-fork-sha",
            fx.baseline,
            "--expect-contract-sha",
            fx.frontier()["review_range"]["contract_sha256"],
        )
        self.assertEqual(missing_confirmation.returncode, 2)
        self.assertEqual(missing_confirmation.stdout, "")
        self.assertEqual(self.proof_values(), [])

        wrong_confirmation = fx.cli(
            *args[:3],
            args[3],
            "0" * 40,
            *args[5:],
        )
        self.assertEqual(wrong_confirmation.returncode, 1)
        self.assertEqual(json.loads(wrong_confirmation.stdout)["status"], "rebind_rejected")
        self.assertEqual(self.proof_values(), [])

        abbreviated = fx.cli(
            *args[:2],
            args[2][:12],
            args[3],
            args[2][:12],
            *args[5:],
        )
        self.assertEqual(abbreviated.returncode, 1)
        self.assertEqual(json.loads(abbreviated.stdout)["status"], "rebind_rejected")
        self.assertEqual(self.proof_values(), [])

    def test_stale_head_fork_and_contract_expectations_are_rejected(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()
        cases = [
            fx.rebind(head="0" * 40),
            fx.rebind(fork="1" * 40),
            fx.rebind(contract="2" * 64),
        ]
        for result in cases:
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "rebind_rejected")
            self.assertEqual(self.proof_values(), [])
        self.assertEqual(len(args), 11)

    def test_head_advancing_after_confirmation_and_dirty_checkout_are_rejected(self) -> None:
        fx = self.fixture
        stale_args = fx.rebind_args()
        fx.change_contract("Advanced after confirmation")
        stale = fx.cli(*stale_args)
        self.assertEqual(stale.returncode, 1)
        self.assertEqual(json.loads(stale.stdout)["status"], "rebind_rejected")
        self.assertEqual(self.proof_values(), [])

        dirty_args = fx.rebind_args()
        (fx.repo / "uncommitted.txt").write_text("not committed\n", encoding="utf-8")
        dirty = fx.cli(*dirty_args)
        self.assertEqual(dirty.returncode, 1)
        self.assertEqual(json.loads(dirty.stdout)["status"], "rebind_rejected")
        self.assertEqual(self.proof_values(), [])
        (fx.repo / "uncommitted.txt").unlink()
        operation_marker = fx.repo / ".git" / "CHERRY_PICK_HEAD"
        operation_marker.write_text("0" * 40 + "\n", encoding="ascii")
        in_progress = fx.cli(*dirty_args)
        self.assertEqual(in_progress.returncode, 1)
        self.assertEqual(json.loads(in_progress.stdout)["status"], "rebind_rejected")
        operation_marker.unlink()

    def test_corrupt_or_duplicate_history_and_forged_baseline_are_rejected(self) -> None:
        fx = self.fixture
        first = fx.rebind()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        proof_key = f"branch.{BRANCH}.execplanRebind-demo"
        git(fx.repo, "config", "--add", proof_key, "{")
        frontier = fx.frontier()["review_range"]
        self.assertEqual(frontier["relationship"], "unknown")
        self.assertEqual(len(frontier["rebind_errors"]), 1)
        refused = fx.rebind()
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(json.loads(refused.stdout)["status"], "rebind_rejected")

        other = RebindFixture(Path(self.temp.name) / "other")
        baseline_key = f"branch.{BRANCH}.execplanBaseline-demo"
        record = json.loads(other.config_values(baseline_key)[0])
        record["blob_ids"] = {}
        git(
            other.repo,
            "config",
            "--replace-all",
            baseline_key,
            json.dumps(record, sort_keys=True, separators=(",", ":")),
        )
        refused = other.rebind()
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(json.loads(refused.stdout)["status"], "rebind_rejected")
        self.assertEqual(other.config_values(f"branch.{BRANCH}.execplanRebind-demo"), [])

        duplicate = RebindFixture(Path(self.temp.name) / "duplicate")
        accepted = duplicate.rebind()
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        proof_key = f"branch.{BRANCH}.execplanRebind-demo"
        proof_value = duplicate.config_values(proof_key)[0]
        git(duplicate.repo, "config", "--add", proof_key, proof_value)
        self.assertEqual(duplicate.frontier()["review_range"]["relationship"], "unknown")
        refused = duplicate.rebind()
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(json.loads(refused.stdout)["status"], "rebind_rejected")

        ambiguous = RebindFixture(Path(self.temp.name) / "ambiguous")
        baseline_key = f"branch.{BRANCH}.execplanBaseline-demo"
        baseline_value = ambiguous.config_values(baseline_key)[0]
        git(ambiguous.repo, "config", "--add", baseline_key, baseline_value)
        refused = ambiguous.rebind()
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(json.loads(refused.stdout)["status"], "rebind_rejected")
        self.assertEqual(ambiguous.config_values(f"branch.{BRANCH}.execplanRebind-demo"), [])

    def test_concurrent_same_target_rebinds_append_one_proof(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()

        def run() -> subprocess.CompletedProcess[str]:
            return fx.cli(*args)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _index: run(), range(2)))
        self.assertEqual([result.returncode for result in results], [0, 0])
        statuses = {json.loads(result.stdout)["status"] for result in results}
        self.assertEqual(statuses, {"rebound", "already_rebound"})
        self.assertEqual(len(self.proof_values()), 1)


if __name__ == "__main__":
    unittest.main()
