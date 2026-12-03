#!/usr/bin/env python3
"""Cross-skill schema parity test between execplan.py validate and implement.py frontier."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
EXECPLAN_CLI = REPO_ROOT / "skills/default/exec-plans/scripts/execplan.py"
IMPLEMENT_CLI = REPO_ROOT / "skills/default/execplan-implement/scripts/implement.py"
PLAN_REL = "brain/plans/parity-demo"


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def create_plan_repo(directory: str, raw_json: str) -> Path:
    repo = Path(directory) / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "commit.gpgsign", "false")
    plan_dir = repo / PLAN_REL
    (plan_dir / "tasks").mkdir(parents=True)
    (plan_dir / "plan.md").write_text("# Parity\n\n- DEC-01: Valid anchor.\n", encoding="utf-8")
    (plan_dir / "tasks/t1.md").write_text("# T1\n", encoding="utf-8")
    (plan_dir / "plan.json").write_text(raw_json, encoding="utf-8")
    return repo


def base_plan() -> dict:
    return {
        "schema_version": 1,
        "slug": "parity-demo",
        "title": "Parity Demo",
        "milestones": [
            {
                "id": "m1",
                "title": "M1",
                "prerequisites": [],
                "required_checks": [
                    {"id": "c1", "runner": "local", "cmd": ["python3", "-c", "pass"]},
                    {"id": "man1", "runner": "manual", "description": "Approval"},
                ],
            },
            {
                "id": "m2",
                "title": "M2",
                "prerequisites": ["m1"],
                "required_checks": [],
            },
        ],
        "tasks": [
            {
                "id": "t1",
                "milestone": "m1",
                "title": "T1",
                "prerequisites": [],
                "write_scope": ["src/a.py"],
                "outputs": ["src/a.py"],
                "required_checks": [
                    {"id": "tc1", "runner": "local", "cmd": ["python3", "-c", "pass"]}
                ],
                "decision_refs": ["DEC-01"],
                "brief_file": "tasks/t1.md",
                "stop_condition": "Done",
            },
            {
                "id": "t2",
                "milestone": "m2",
                "title": "T2",
                "prerequisites": ["t1"],
                "write_scope": ["src/b.py"],
                "outputs": ["src/b.py"],
                "required_checks": [],
                "decision_refs": ["DEC-01"],
                "brief_file": None,
                "stop_condition": "Done",
            },
        ],
        "replacement": None,
    }


class TestExecPlanSchemaParity(unittest.TestCase):
    def check_case(self, raw_json: str, expected_exit: int, *, diagnostic: str | None = None) -> None:
        with tempfile.TemporaryDirectory(prefix="parity-") as tmp:
            repo = create_plan_repo(tmp, raw_json)
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "commit plan")

            r_exec = subprocess.run(
                [sys.executable, str(EXECPLAN_CLI), "validate", PLAN_REL, "--rev", "HEAD", "--json"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                timeout=15,
            )
            r_impl = subprocess.run(
                [sys.executable, str(IMPLEMENT_CLI), "--plan", PLAN_REL, "frontier"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r_exec.returncode, expected_exit, f"execplan: {r_exec.stdout}\n{r_exec.stderr}")
            self.assertEqual(r_impl.returncode, expected_exit, f"implement: {r_impl.stdout}\n{r_impl.stderr}")
            if diagnostic is not None:
                self.assertEqual(json.loads(r_exec.stdout)["errors"], [diagnostic])
                self.assertEqual(json.loads(r_impl.stdout)["errors"], [diagnostic])

    def test_invalid_id_diagnostic_in_both_clis(self):
        plan = base_plan()
        plan["tasks"][1]["id"] = "Bad_ID"
        self.check_case(json.dumps(plan), 1, diagnostic="tasks[1]: invalid id 'Bad_ID'")

    def test_parity_matrix(self):
        cases: list[tuple[str, str, int]] = []

        # 1. Valid plan -> 0
        cases.append(("valid", json.dumps(base_plan()), 0))

        # 2. Cross-milestone deadlock -> 1
        deadlock = base_plan()
        deadlock["tasks"][0]["prerequisites"] = ["t2"]
        cases.append(("cross_milestone_deadlock", json.dumps(deadlock), 1))

        # 3. Partial-segment ** glob -> 1
        bad_glob = base_plan()
        bad_glob["tasks"][0]["write_scope"] = ["src/a**b.py"]
        cases.append(("partial_starstar", json.dumps(bad_glob), 1))

        # 4. Reserved control path in write_scope -> 1
        reserved = base_plan()
        reserved["tasks"][0]["write_scope"].append(f"{PLAN_REL}/receipts/**")
        cases.append(("reserved_plan_path", json.dumps(reserved), 1))

        # 5. Replacement original overlap -> 1
        rep_bad = base_plan()
        rep_bad["replacement"] = {
            "probes": [],
            "original": ["src/a.py"],
            "candidate": {"task_id": "t1", "paths": ["src/a.py"]},
            "comparison": {"task_id": "t1"},
            "promotion": {"task_id": "t2", "approval_check_id": "man1"},
        }
        cases.append(("replacement_violation", json.dumps(rep_bad), 1))

        # 6. Duplicate JSON keys -> 2
        cases.append(("duplicate_keys", '{"schema_version": 1, "schema_version": 1}', 2))

        # 7. Unknown schema_version -> 2
        bad_sv = base_plan()
        bad_sv["schema_version"] = 99
        cases.append(("unknown_schema_version", json.dumps(bad_sv), 2))

        for name, raw, expected in cases:
            with self.subTest(case=name):
                self.check_case(raw, expected)

    def test_receipt_round_trip_between_implement_and_execplan_status(self):
        with tempfile.TemporaryDirectory(prefix="parity-rt-") as tmp:
            plan = base_plan()
            plan["milestones"] = [plan["milestones"][0]]
            plan["milestones"][0]["required_checks"].append(
                {"id": "ci1", "runner": "ci", "description": "CI run"}
            )
            plan["tasks"] = [plan["tasks"][0]]
            repo = create_plan_repo(tmp, json.dumps(plan, indent=2) + "\n")
            (repo / "src").mkdir()
            (repo / "src/a.py").write_text("x = 1\n", encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "init")

            wt = json.loads(subprocess.check_output(
                [sys.executable, str(IMPLEMENT_CLI), "--plan", PLAN_REL, "worktree", "create", "t1"],
                cwd=str(repo), text=True,
            ))
            wt_path = Path(wt["path"])
            (wt_path / "src/a.py").write_text("x = 2\n", encoding="utf-8")
            git(wt_path, "add", "src/a.py")
            git(wt_path, "commit", "-m", "t1")
            subprocess.check_call([sys.executable, str(IMPLEMENT_CLI), "--plan", PLAN_REL, "handback", "t1"], cwd=str(repo), stdout=subprocess.DEVNULL)
            subprocess.check_call([sys.executable, str(IMPLEMENT_CLI), "--plan", PLAN_REL, "merge", "t1"], cwd=str(repo), stdout=subprocess.DEVNULL)
            verify_cmd = [sys.executable, str(IMPLEMENT_CLI), "--plan", PLAN_REL, "verify-milestone", "m1"]
            tested_sha = git(repo, "rev-parse", "HEAD")

            for outcome, expected_status, pending, failed in (
                (None, "open", ["man1", "ci1"], []),
                ("fail", "open", [], ["man1", "ci1"]),
                ("pass", "met", [], []),
            ):
                with self.subTest(outcome=outcome):
                    args = verify_cmd.copy()
                    if outcome is not None:
                        # Submit in reverse declaration order.
                        for check_id in ("ci1", "man1"):
                            args.extend(("--record-json", json.dumps({
                                "id": check_id, "outcome": outcome, "tested_sha": tested_sha,
                                "ref": f"{check_id}-{outcome}", "summary": "external result",
                            })))
                    verify = subprocess.run(args, cwd=repo, capture_output=True, text=True, timeout=15)
                    self.assertEqual(verify.returncode, 1 if failed else 0, verify.stderr)
                    written = json.loads(verify.stdout)
                    self.assertTrue(written["committed"])
                    self.assertEqual(written["status"], expected_status)
                    self.assertEqual(written["pending_checks"], pending)
                    self.assertEqual(written["failed_checks"], failed)

                    st = json.loads(subprocess.check_output(
                        [sys.executable, str(EXECPLAN_CLI), "status", PLAN_REL, "--rev", "HEAD", "--json"],
                        cwd=repo, text=True, timeout=15,
                    ))
                    self.assertEqual(st["tasks"][0]["status"], "done")
                    self.assertEqual(st["malformed_receipts"], [])
                    self.assertEqual(st["milestones"][0]["status"], expected_status)
                    self.assertEqual(st["milestones"][0]["pending_checks"], pending)
                    self.assertEqual(st["milestones"][0]["failed_checks"], failed)
                    self.assertFalse(st["milestones"][0]["stale"])


if __name__ == "__main__":
    unittest.main()
