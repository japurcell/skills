from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest


SKILL_DIR = Path(__file__).resolve().parents[1]
CLI = SKILL_DIR / "scripts" / "implement.py"
PLAN = "plans/demo"
BRANCH = "execplan/integration/demo"
PROOF_KEY = f"branch.{BRANCH}.execplanRebind-demo"
TIP_KEY = f"branch.{BRANCH}.execplanRebindTip-demo"
BASELINE_KEY = f"branch.{BRANCH}.execplanBaseline-demo"
FORK_KEY = f"branch.{BRANCH}.execplanForkPoint"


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


def confirmed_rebind(review, *, target=None, head=None, fork=None, contract=None):
    target_sha = target or review["head"]
    return (
        "rebind",
        "--target-sha", target_sha,
        "--confirm-target-sha", target_sha,
        "--expect-head-sha", head or review["head"],
        "--expect-fork-sha", fork or review["fork"],
        "--expect-contract-sha", contract or review["contract_sha256"],
        "--expect-evidence-sha", review["evidence_sha256"],
    )


class RebindFixture:
    def __init__(
        self, repo: Path, *, earlier_fork: bool = False, merged: bool = False,
        linked: bool = False, dependent: bool = False,
    ):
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
        self._commit_initial_plan(linked, dependent)
        self.baseline = git(repo, "rev-parse", "HEAD")
        if not earlier_fork:
            self.fork = self.baseline
        else:
            git(repo, "config", FORK_KEY, self.fork)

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

        if linked:
            return
        receipt_dir = self.plan_path.parent / "receipts" / "tasks"
        receipt_dir.mkdir(parents=True)
        self.receipt = receipt_dir / "one.json"
        if merged:
            commands = [("handback", "one"), ("merge", "one")]
            if not dependent:
                commands.append(("verify-milestone", "m1"))
            for command in commands:
                self.require_success(*command)
            return
        self.receipt.write_text('{"prior":"evidence"}\n', encoding="utf-8")
        self.change_contract("Revised plan")

    @property
    def plan_path(self) -> Path:
        return self.repo / PLAN / "plan.json"

    def commit_plan(self, plan: dict, message: str) -> None:
        self.plan_path.write_text(json.dumps(plan))
        git(self.repo, "commit", "-am", message)

    def _commit_initial_plan(self, linked: bool, dependent: bool) -> None:
        repo = self.repo
        plan_dir = repo / PLAN
        plan_dir.mkdir(parents=True)
        (plan_dir / "plan.json").write_text(
            json.dumps(plan_data("Initial plan"), indent=2) + "\n", encoding="utf-8"
        )
        (plan_dir / "plan.md").write_text("# Initial contract\n", encoding="utf-8")
        if linked:
            plan = plan_data("Initial plan")
            plan["tasks"][0]["brief_file"] = "tasks/one.md"
            (plan_dir / "plan.json").write_text(json.dumps(plan))
            (plan_dir / "tasks").mkdir()
            (plan_dir / "tasks/content.md").write_text("original")
            (plan_dir / "tasks/one.md").symlink_to("content.md")
        if dependent:
            plan = plan_data("Dependent task")
            assertion = "assert open('src/out.py').read().strip() == 'value = 1'"
            check = dict(id="check-two", runner="local", cwd=".", timeout_seconds=30,
                         cmd=[sys.executable, "-c", assertion])
            plan["tasks"].append(dict(plan["tasks"][0], id="two", prerequisites=["one"],
                                      outputs=["other.py"], write_scope=["other.py"], required_checks=[check]))
            (plan_dir / "plan.json").write_text(json.dumps(plan))
            (repo / "other.py").write_text("pass")
        (repo / "src").mkdir()
        (repo / "src" / "out.py").write_text("value = 1\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-m", "initial plan")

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

    def require_success(self, *command: str) -> None:
        result = self.cli(*command)
        if result.returncode:
            raise AssertionError(f"{command} failed: {result.stdout}{result.stderr}")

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
        return confirmed_rebind(
            state["review_range"], target=target or git(self.repo, "rev-parse", "HEAD"),
            head=head or state["head_sha"], fork=fork, contract=contract,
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

    def assert_rebind_rejected(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "rebind_rejected")

    def proof_values(self) -> list[str]:
        return self.fixture.config_values(PROOF_KEY)

    def assert_rebound(self, fixture: RebindFixture) -> None:
        result = fixture.rebind()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def legacy(self) -> RebindFixture:
        fx = RebindFixture(Path(self.temp.name) / "legacy", merged=True, earlier_fork=True)
        plan = plan_data("Refresh measurement")
        plan["tasks"][0]["id"] = "refresh"
        for revision in range(3):
            fx.plan_path.with_suffix(".md").write_text(f"one is historical. Refresh v{revision}")
            fx.commit_plan(plan, "require new baseline")
            self.assert_rebound(fx)
        git(fx.repo, "config", "--unset-all", TIP_KEY)
        return fx

    def test_legacy_recovery_preserves_range_and_receipt(self):
        fx = self.legacy()
        before = [fx.config_values(k) for k in (BASELINE_KEY, FORK_KEY, PROOF_KEY)]
        receipt = fx.receipt.read_bytes()
        state = fx.frontier()
        review = state["review_range"]
        self.assertEqual(review["relationship"], "unknown")
        self.assertIn("rebind history length differs from its checkpoints", review["rebind_errors"])
        self.assert_rebind_rejected(fx.rebind())
        self.assertIn("legacy_preview", review)
        preview = review["legacy_preview"]
        self.assertEqual(preview["range"], f"{fx.fork}..{state['head_sha']}")
        self.assertEqual(preview["proofs"], list(map(json.loads, before[2])))
        args = (*confirmed_rebind(review), "--accept-unsigned-history")
        for _ in range(2):
            fx.require_success(*args)
        self.assertEqual(fx.config_values(TIP_KEY), [p["proof_sha256"] for p in preview["proofs"]])
        self.assertEqual(before, [fx.config_values(k) for k in (BASELINE_KEY, FORK_KEY, PROOF_KEY)])
        state = fx.frontier()
        self.assertEqual(state["review_range"]["extra_range"], fx.initial_range["extra_range"])
        self.assertEqual(state["historical_task_receipts"], {"one": git(fx.repo, "rev-parse",
                         f"HEAD:{PLAN}/receipts/tasks/one.json")})
        self.assertEqual([t["task_id"] for t in state["dispatch_ready"]], ["refresh"])
        self.assertFalse(state["closeout_ready"])
        self.assertNotEqual(fx.cli("verify-milestone", "m1").returncode, 0)
        for command in (("worktree", "create", "refresh"), ("handback", "refresh"),
                        ("merge", "refresh"), ("verify-milestone", "m1")):
            fx.require_success(*command)
        self.assertTrue(fx.frontier()["closeout_ready"])
        self.assertEqual(fx.receipt.read_bytes(), receipt)

    def test_legacy_rejects_corruption(self):
        fx = self.legacy()
        a, b, c = fx.config_values(PROOF_KEY)
        args = (*fx.rebind_args(), "--accept-unsigned-history")

        def altered(**updates):
            proof = dict(json.loads(c), **updates)
            del proof["proof_sha256"]

            def encode():
                return json.dumps(proof, sort_keys=True, separators=(",", ":"))

            proof["proof_sha256"] = hashlib.sha256(encode().encode()).hexdigest()
            return encode()

        for records in ([a, c], [b, a, c], [a, b, c + " "], [a, b, c.replace("demo", "fake")],
                        [a, b, altered(target_sha="a" * 40)], [a, b, altered(target_contract_blob_ids={})],
                        [a, b, altered(previous_proof_sha256="0" * 64)]):
            git(fx.repo, "config", "--unset-all", PROOF_KEY)
            for value in records:
                git(fx.repo, "config", "--add", PROOF_KEY, value)
            self.assertNotIn("legacy_preview", fx.frontier()["review_range"])
            self.assert_rebind_rejected(fx.cli(*fx.rebind_args(), "--accept-unsigned-history"))
            self.assertEqual(fx.config_values(TIP_KEY), [])
        git(fx.repo, "config", "--unset-all", PROOF_KEY)
        for value in (a, b):
            git(fx.repo, "config", "--add", PROOF_KEY, value)
        self.assert_rebind_rejected(fx.cli(*args))  # suffix lost after confirmation
        git(fx.repo, "config", "--add", PROOF_KEY, c)
        git(fx.repo, "config", "--add", TIP_KEY, json.loads(a)["proof_sha256"])
        self.assertNotIn("legacy_preview", fx.frontier()["review_range"])
        self.assert_rebind_rejected(fx.cli(*args))
        self.assertEqual(len(fx.config_values(TIP_KEY)), 1)

    def test_legacy_publication_guards(self):
        fx = self.legacy()
        args = (*fx.rebind_args(), "--accept-unsigned-history")
        config = fx.repo / ".git/config"
        before = config.read_bytes()
        preview = fx.cli("frontier", mode="read-only")
        self.assertIn("legacy_preview", json.loads(preview.stdout)["review_range"])
        self.assertEqual(fx.cli(*args, mode="read-only").returncode, 2)
        self.assertEqual(config.read_bytes(), before)
        dirty = fx.repo / "dirty"
        dirty.touch()
        self.assert_rebind_rejected(fx.cli(*args))
        dirty.unlink()
        lock = config.with_suffix(".lock")
        lock.write_text("other writer")
        self.assert_rebind_rejected(fx.cli(*args))
        self.assertEqual(lock.read_text(), "other writer")
        lock.unlink()
        self.check_atomic_failure(fx, args, 2)
        git(fx.repo, "commit", "--allow-empty", "-m", "advance")
        self.assert_rebind_rejected(fx.cli(*args))
        self.assertEqual(config.read_bytes(), before)
        args = (*fx.rebind_args(), "--accept-unsigned-history")
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: fx.cli(*args), range(2)))
        self.assertEqual([r.returncode for r in results], [0, 0])
        self.assertEqual(len(fx.config_values(TIP_KEY)), 3)

    def test_revision_reopens_merged_task_until_new_handback(self) -> None:
        fx = RebindFixture(Path(self.temp.name) / "merged", merged=True)
        self.assertTrue(fx.frontier()["closeout_ready"])
        original = fx.receipt.read_bytes()
        plan = json.loads(fx.plan_path.read_text())
        plan["tasks"][0]["stop_condition"] = "src/out.py sets value = 2"
        fx.commit_plan(plan, "change acceptance")
        self.assert_rebound(fx)
        self.assertEqual(original, fx.receipt.read_bytes())
        state = fx.frontier()
        self.assertFalse(state["closeout_ready"])
        self.assertEqual(state["merge_ready"], [])
        self.assertEqual(state["milestone_ready"], [])
        self.assertIn("one", [t["task_id"] for t in state["dispatch_ready"]])
        self.assertNotEqual(fx.cli("verify-milestone", "m1").returncode, 0)
        self.assertNotEqual(fx.cli("merge", "one").returncode, 0)
        self.assertEqual(fx.cli("worktree", "create", "one").returncode, 0)
        (fx.worktree / "src/out.py").write_text("value = 2\n")
        git(fx.worktree, "commit", "-am", "meet revised requirement")
        for command in (("handback", "one"), ("merge", "one"), ("verify-milestone", "m1")):
            fx.require_success(*command)
        self.assertTrue(fx.frontier()["closeout_ready"])

    def test_revision_changed_outputs_allow_one_worker_refresh(self) -> None:
        fx = RebindFixture(Path(self.temp.name) / "merged", merged=True)
        plan = json.loads(fx.plan_path.read_text())
        plan["title"] = "Unrelated title change"
        fx.commit_plan(plan, "rename plan")
        self.assert_rebound(fx)
        self.assertEqual(fx.frontier()["milestone_ready"], ["m1"])
        plan["tasks"][0]["outputs"].append("src/other.py")
        fx.commit_plan(plan, "require another output")
        self.assert_rebound(fx)
        state = fx.frontier()
        self.assertEqual(state["stale_task_receipts"], ["one"])
        self.assertEqual([t["task_id"] for t in state["dispatch_ready"]], ["one"])
        self.assertEqual(fx.cli("worktree", "create", "one").returncode, 0)
        self.assertEqual(fx.frontier()["dispatch_ready"], [])

    def test_revision_contained_link_tracks_content(self) -> None:
        fx = self.fixture
        root = fx.repo / PLAN
        plan = plan_data("Linked brief")
        plan["tasks"][0]["brief_file"] = "tasks/one.md"
        (root / "plan.json").write_text(json.dumps(plan))
        (root / "tasks").mkdir()
        target = root / "tasks/content.md"
        target.write_text("first")
        (root / "tasks/one.md").symlink_to("content.md")
        git(fx.repo, "add", ".")
        git(fx.repo, "commit", "-m", "add linked brief")
        self.assert_rebound(fx)
        target.write_text("second")
        git(fx.repo, "commit", "-am", "revise linked brief")
        self.assertEqual(fx.frontier()["review_range"]["relationship"], "unknown")
        self.assert_rebound(fx)

    def test_recovery_legacy_linked_baseline(self) -> None:
        fx = RebindFixture(Path(self.temp.name) / "legacy", linked=True)
        baseline = json.loads(fx.config_values(BASELINE_KEY)[0])
        path = f"{PLAN}/tasks/one.md"
        baseline["blob_ids"][path] = git(fx.repo, "rev-parse", f"HEAD:{path}")
        git(fx.repo, "config", BASELINE_KEY, json.dumps(baseline))
        self.assertEqual(fx.frontier()["review_range"]["relationship"], "equal")
        (fx.repo / PLAN / "tasks/content.md").write_text("changed")
        git(fx.repo, "commit", "-am", "change linked content")
        self.assertEqual(fx.frontier()["review_range"]["relationship"], "unknown")
        self.assert_rebound(fx)
        self.assertEqual(fx.frontier()["review_range"]["relationship"], "equal")
        self.assertEqual(fx.config_values(BASELINE_KEY), [json.dumps(baseline)])

    def test_recovery_rechecks_dependent_task(self) -> None:
        fx = RebindFixture(Path(self.temp.name) / "chain", merged=True, dependent=True)

        fx.require_success("worktree", "create", "two")
        fx.require_success("handback", "two")
        fx.require_success("merge", "two")
        fx.require_success("verify-milestone", "m1")
        plan = json.loads(fx.plan_path.read_text())
        plan["tasks"][0]["stop_condition"] = "value = 2"
        fx.commit_plan(plan, "change prerequisite")
        self.assert_rebound(fx)
        fx.require_success("worktree", "create", "one")
        (fx.worktree / "src/out.py").write_text("value = 2")
        git(fx.worktree, "commit", "-am", "change output")
        fx.require_success("handback", "one")
        fx.require_success("merge", "one")
        self.assertEqual(fx.frontier()["stale_task_receipts"], ["two"])
        self.assertNotEqual(fx.cli("verify-milestone", "m1").returncode, 0)
        fx.require_success("worktree", "create", "two")
        self.assertEqual(json.loads(fx.cli("handback", "two").stdout)["status"], "checks_failed")

    def test_recovery_empty_intermediate_milestone(self) -> None:
        fx = RebindFixture(Path(self.temp.name) / "milestones", merged=True, dependent=True)
        plan = json.loads(fx.plan_path.read_text())
        for number in (2, 3):
            plan["milestones"].append(dict(id=f"m{number}", title="Stage", required_checks=[],
                                           prerequisites=[f"m{number-1}"]))
        plan["tasks"][1].update(milestone="m3", prerequisites=[])
        fx.commit_plan(plan, "split milestones")
        self.assert_rebound(fx)
        for command in (("verify-milestone", "m1"), ("verify-milestone", "m2"),
                        ("worktree", "create", "two"), ("handback", "two"),
                        ("merge", "two"), ("verify-milestone", "m3")):
            fx.require_success(*command)
        plan["tasks"][0]["stop_condition"] = "new acceptance rule"
        fx.commit_plan(plan, "revise upstream task")
        self.assert_rebound(fx)
        self.assertEqual(fx.frontier()["stale_task_receipts"], ["one", "two"])

    def test_recovery_refreshes_unmerged_worker(self) -> None:
        fx = self.fixture
        git(fx.repo, "rm", str(fx.receipt.relative_to(fx.repo)))
        git(fx.repo, "commit", "-m", "no receipt")
        self.assert_rebound(fx)
        self.assertEqual(fx.cli("handback", "one").returncode, 1)
        self.assertEqual([t["task_id"] for t in fx.frontier()["dispatch_ready"]], ["one"])
        self.assertEqual(fx.cli("worktree", "create", "one").returncode, 0)
        self.assertEqual(fx.frontier()["dispatch_ready"], [])
        self.assertEqual(fx.cli("handback", "one").returncode, 0)

    def test_recovery_hidden_contract_edits(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()
        path = PLAN + "/plan.md"
        git(fx.repo, "update-index", "--assume-unchanged", path)
        (fx.repo / path).write_text("different instructions")
        self.assertEqual(git(fx.repo, "status", "--porcelain"), "")
        result = fx.cli(*args)
        self.assertEqual(result.returncode, 1)
        self.assertIn("index", json.loads(result.stdout)["reason"])
        self.assertEqual(self.proof_values(), [])

    def test_recovery_existing_config_lock_is_preserved(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()
        lock = fx.repo / ".git/config.lock"
        lock.write_text("other writer")
        result = fx.cli(*args)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(lock.read_text(), "other writer")
        self.assertEqual(self.proof_values(), [])
        self.assertIn("stale", json.loads(result.stdout)["reason"])
        lock.unlink()
        self.assertEqual(fx.cli(*args).returncode, 0)

    def test_recovery_checkpoint_failure_is_atomic(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()
        self.check_atomic_failure(fx, args, 1)
        self.assertEqual(self.proof_values(), [])
        self.assertEqual(fx.cli(*args).returncode, 0)
        self.assertEqual(len(self.proof_values()), 1)

    def check_atomic_failure(self, fx, args, fail_at):
        before = (fx.repo / ".git/config").read_bytes()
        inject = """
import runpy, subprocess, sys
original = subprocess.run
remaining = int(sys.argv.pop(1))
def fail_checkpoint(argv, **kwargs):
    if "--add" in argv and any("execplanRebindTip-" in arg for arg in argv):
        global remaining
        remaining -= 1
        if not remaining:
            return subprocess.CompletedProcess(argv, 1, b"", b"checkpoint failure")
    return original(argv, **kwargs)
subprocess.run = fail_checkpoint
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        result = subprocess.run(
            [sys.executable, "-c", inject, str(fail_at), str(CLI), "--plan", PLAN, "--branch", BRANCH, *args],
            cwd=fx.repo, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("checkpoint failure", result.stdout)
        self.assertEqual((fx.repo / ".git/config").read_bytes(), before)

    def test_revision_invalid_contract(self) -> None:
        fx = self.fixture
        root = fx.repo / PLAN
        for kind in ("escape", "tree", "missing decision", "split heading"):
            with self.subTest(kind=kind):
                plan = plan_data("Revision")
                if kind == "escape":
                    plan["tasks"][0]["brief_file"] = "tasks/one.md"
                    (root / "tasks").mkdir()
                    (root / "tasks/one.md").symlink_to("../../../src/out.py")
                elif kind == "tree":
                    (root / "plan.md").rename(root / "old.md")
                    (root / "plan.md").mkdir()
                    (root / "plan.md/child").write_text("text")
                elif kind == "split heading":
                    (root / "plan.md").write_text("#\nDEC-99 is prose\n")
                    plan["tasks"][0]["decision_refs"] = ["DEC-99"]
                else:
                    (root / "plan.md/child").unlink()
                    (root / "plan.md").rmdir()
                    (root / "old.md").rename(root / "plan.md")
                    plan["tasks"][0]["decision_refs"] = ["DEC-99"]
                (root / "plan.json").write_text(json.dumps(plan))
                git(fx.repo, "add", ".")
                git(fx.repo, "commit", "-m", kind)
                fingerprint = fx.frontier()["review_range"]["contract_sha256"]
                result = fx.rebind(contract=fingerprint or "0" * 64)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIsNone(fingerprint)
                self.assertEqual(self.proof_values(), [])

    def test_revision_stale_history(self) -> None:
        fx = self.fixture
        self.assert_rebound(fx)
        fx.change_contract("Third")
        args = fx.rebind_args()
        git(fx.repo, "config", "--unset-all", PROOF_KEY)
        self.assertEqual(fx.cli(*args).returncode, 1)
        self.assertEqual(self.proof_values(), [])
        self.assertTrue(fx.frontier()["review_range"]["rebind_errors"])

    def test_revision_documented_confirmation(self) -> None:
        fx = self.fixture
        state = fx.frontier()
        review = state["review_range"]
        doc = (SKILL_DIR / "SKILL.md").read_text()
        command = re.search(r" rebind (--target-sha [^`]+)", doc)[1]
        values = {"<HEAD>": state["head_sha"], "<fork>": review["fork"],
                  "<fingerprint>": review["contract_sha256"], "<evidence>": review.get("evidence_sha256")}
        args = ["rebind", *(values.get(a, a) for a in shlex.split(command))]
        original = fx.config_values(BASELINE_KEY)[0]
        git(fx.repo, "config", BASELINE_KEY, json.dumps(dict(json.loads(original), note="changed")))
        self.assertEqual(fx.cli(*args).returncode, 1)
        self.assertEqual(self.proof_values(), [])
        git(fx.repo, "config", BASELINE_KEY, original)
        self.assertEqual(fx.cli(*args).returncode, 0)

    def test_explicit_rebind_preserves_original_evidence_and_full_range(self) -> None:
        fx = self.fixture
        before = fx.frontier()["review_range"]
        self.assertEqual(before["relationship"], "unknown")
        self.assertIn("differs", before["reason"])
        original_baseline = fx.config_values(BASELINE_KEY)
        original_fork = fx.config_values(FORK_KEY)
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
        self.assertEqual(fx.config_values(BASELINE_KEY), original_baseline)
        self.assertEqual(fx.config_values(FORK_KEY), original_fork)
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
        baseline = json.loads(fx.config_values(BASELINE_KEY)[0])
        baseline["operator_note"] = "legacy metadata"
        git(fx.repo, "config", "--replace-all", BASELINE_KEY, json.dumps(baseline, indent=2))
        before = fx.config_values(BASELINE_KEY)
        head_before = git(fx.repo, "rev-parse", "HEAD")

        result = fx.cli(*fx.rebind_args(), mode="no-commit")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(fx.repo, "rev-parse", "HEAD"), head_before)
        self.assertEqual(fx.config_values(BASELINE_KEY), before)
        proof = json.loads(result.stdout)["proof"]
        self.assertEqual(
            json.loads(fx.config_values(PROOF_KEY)[0])[
                "baseline_record_sha256"
            ],
            proof["baseline_record_sha256"],
        )

    def test_read_only_and_missing_or_wrong_confirmation_do_not_mutate(self) -> None:
        fx = self.fixture
        args = fx.rebind_args()
        before = fx.config_values(BASELINE_KEY)

        read_only = fx.cli(*args, mode="read-only")
        self.assertEqual(read_only.returncode, 2)
        self.assertEqual(read_only.stdout, "")
        self.assertEqual(fx.config_values(BASELINE_KEY), before)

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
            *args[-2:],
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
        self.assert_rebind_rejected(wrong_confirmation)
        self.assertEqual(self.proof_values(), [])

        abbreviated = fx.cli(
            *args[:2],
            args[2][:12],
            args[3],
            args[2][:12],
            *args[5:],
        )
        self.assert_rebind_rejected(abbreviated)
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
            self.assert_rebind_rejected(result)
            self.assertEqual(self.proof_values(), [])
        self.assertEqual(len(args), 13)

    def test_head_advancing_after_confirmation_and_dirty_checkout_are_rejected(self) -> None:
        fx = self.fixture
        stale_args = fx.rebind_args()
        fx.change_contract("Advanced after confirmation")
        stale = fx.cli(*stale_args)
        self.assert_rebind_rejected(stale)
        self.assertEqual(self.proof_values(), [])

        dirty_args = fx.rebind_args()
        (fx.repo / "uncommitted.txt").write_text("not committed\n", encoding="utf-8")
        dirty = fx.cli(*dirty_args)
        self.assert_rebind_rejected(dirty)
        self.assertEqual(self.proof_values(), [])
        (fx.repo / "uncommitted.txt").unlink()
        operation_marker = fx.repo / ".git" / "CHERRY_PICK_HEAD"
        operation_marker.write_text("0" * 40 + "\n", encoding="ascii")
        in_progress = fx.cli(*dirty_args)
        self.assert_rebind_rejected(in_progress)
        operation_marker.unlink()

    def test_corrupt_or_duplicate_history_and_forged_baseline_are_rejected(self) -> None:
        fx = self.fixture
        first = fx.rebind()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        git(fx.repo, "config", "--add", PROOF_KEY, "{")
        frontier = fx.frontier()["review_range"]
        self.assertEqual(frontier["relationship"], "unknown")
        self.assertEqual(len(frontier["rebind_errors"]), 1)
        self.assert_rebind_rejected(fx.rebind())

        other = RebindFixture(Path(self.temp.name) / "other")
        record = json.loads(other.config_values(BASELINE_KEY)[0])
        record["blob_ids"] = {}
        git(
            other.repo,
            "config",
            "--replace-all",
            BASELINE_KEY,
            json.dumps(record, sort_keys=True, separators=(",", ":")),
        )
        self.assert_rebind_rejected(other.rebind())
        self.assertEqual(other.config_values(PROOF_KEY), [])

        duplicate = RebindFixture(Path(self.temp.name) / "duplicate")
        accepted = duplicate.rebind()
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        proof_value = duplicate.config_values(PROOF_KEY)[0]
        git(duplicate.repo, "config", "--add", PROOF_KEY, proof_value)
        self.assertEqual(duplicate.frontier()["review_range"]["relationship"], "unknown")
        self.assert_rebind_rejected(duplicate.rebind())

        ambiguous = RebindFixture(Path(self.temp.name) / "ambiguous")
        baseline_value = ambiguous.config_values(BASELINE_KEY)[0]
        git(ambiguous.repo, "config", "--add", BASELINE_KEY, baseline_value)
        self.assert_rebind_rejected(ambiguous.rebind())
        self.assertEqual(ambiguous.config_values(PROOF_KEY), [])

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
