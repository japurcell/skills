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


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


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
    def check_case(self, raw_json: str, expected_exit: int) -> None:
        with tempfile.TemporaryDirectory(prefix="parity-") as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-b", "main")
            git(repo, "config", "user.name", "Test")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "commit.gpgsign", "false")
            plan_rel = "brain/plans/parity-demo"
            pdir = repo / plan_rel
            (pdir / "tasks").mkdir(parents=True)
            (pdir / "plan.md").write_text("# Parity\n\n- DEC-01: Valid anchor.\n", encoding="utf-8")
            (pdir / "tasks/t1.md").write_text("# T1\n", encoding="utf-8")
            (pdir / "plan.json").write_text(raw_json, encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "commit plan")

            r_exec = subprocess.run(
                [sys.executable, str(EXECPLAN_CLI), "validate", plan_rel, "--rev", "HEAD", "--json"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                timeout=15,
            )
            r_impl = subprocess.run(
                [sys.executable, str(IMPLEMENT_CLI), "--plan", plan_rel, "frontier"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r_exec.returncode, expected_exit, f"execplan: {r_exec.stdout}\n{r_exec.stderr}")
            self.assertEqual(r_impl.returncode, expected_exit, f"implement: {r_impl.stdout}\n{r_impl.stderr}")
            self.assertEqual(r_exec.returncode, r_impl.returncode)

    def test_parity_matrix(self):
        cases: list[tuple[str, str, int]] = []

        # 1. Valid plan -> 0
        cases.append(("valid", json.dumps(base_plan()), 0))

        # 2. Cross-milestone deadlock -> 1
        deadlock = base_plan()
        deadlock["tasks"][0]["prerequisites"] = ["t2"]
        cases.append(("cross_milestone_deadlock", json.dumps(deadlock), 1))

        # 3. Invalid ID -> 1
        bad_id = base_plan()
        bad_id["tasks"][0]["id"] = "Bad_ID"
        cases.append(("invalid_id", json.dumps(bad_id), 1))

        # 4. Partial-segment ** glob -> 1
        bad_glob = base_plan()
        bad_glob["tasks"][0]["write_scope"] = ["src/a**b.py"]
        cases.append(("partial_starstar", json.dumps(bad_glob), 1))

        # 5. Reserved control path in write_scope -> 1
        reserved = base_plan()
        reserved["tasks"][0]["write_scope"].append("brain/plans/parity-demo/receipts/**")
        cases.append(("reserved_plan_path", json.dumps(reserved), 1))

        # 6. Replacement original overlap -> 1
        rep_bad = base_plan()
        rep_bad["replacement"] = {
            "probes": [],
            "original": ["src/a.py"],
            "candidate": {"task_id": "t1", "paths": ["src/a.py"]},
            "comparison": {"task_id": "t1"},
            "promotion": {"task_id": "t2", "approval_check_id": "man1"},
        }
        cases.append(("replacement_violation", json.dumps(rep_bad), 1))

        # 7. Duplicate JSON keys -> 2
        cases.append(("duplicate_keys", '{"schema_version": 1, "schema_version": 1}', 2))

        # 8. Unknown schema_version -> 2
        bad_sv = base_plan()
        bad_sv["schema_version"] = 99
        cases.append(("unknown_schema_version", json.dumps(bad_sv), 2))

        for name, raw, expected in cases:
            with self.subTest(case=name):
                self.check_case(raw, expected)

    def test_receipt_round_trip_between_implement_and_execplan_status(self):
        with tempfile.TemporaryDirectory(prefix="parity-rt-") as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-b", "main")
            git(repo, "config", "user.name", "Test")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "commit.gpgsign", "false")
            plan_rel = "brain/plans/parity-demo"
            plan = base_plan()
            plan["milestones"] = [
                {"id": "m1", "title": "M1", "prerequisites": [], "required_checks": []}
            ]
            plan["tasks"] = [plan["tasks"][0]]
            pdir = repo / plan_rel
            (pdir / "tasks").mkdir(parents=True)
            (pdir / "plan.md").write_text("# Parity\n\n- DEC-01: Valid anchor.\n", encoding="utf-8")
            (pdir / "tasks/t1.md").write_text("# T1\n", encoding="utf-8")
            (pdir / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
            (repo / "src").mkdir()
            (repo / "src/a.py").write_text("x = 1\n", encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "init")

            wt = json.loads(subprocess.check_output(
                [sys.executable, str(IMPLEMENT_CLI), "--plan", plan_rel, "worktree", "create", "t1"],
                cwd=str(repo), text=True,
            ))
            wt_path = Path(wt["path"])
            (wt_path / "src/a.py").write_text("x = 2\n", encoding="utf-8")
            git(wt_path, "add", "src/a.py")
            git(wt_path, "commit", "-m", "t1")
            subprocess.check_call([sys.executable, str(IMPLEMENT_CLI), "--plan", plan_rel, "handback", "t1"], cwd=str(repo), stdout=subprocess.DEVNULL)
            subprocess.check_call([sys.executable, str(IMPLEMENT_CLI), "--plan", plan_rel, "merge", "t1"], cwd=str(repo), stdout=subprocess.DEVNULL)
            subprocess.check_call([sys.executable, str(IMPLEMENT_CLI), "--plan", plan_rel, "verify-milestone", "m1"], cwd=str(repo), stdout=subprocess.DEVNULL)

            st = json.loads(subprocess.check_output(
                [sys.executable, str(EXECPLAN_CLI), "status", plan_rel, "--rev", "HEAD", "--json"],
                cwd=str(repo), text=True,
            ))
            self.assertEqual(st["tasks"][0]["status"], "done")
            self.assertEqual(st["milestones"][0]["status"], "met")
            self.assertFalse(st["milestones"][0]["stale"])
            self.assertEqual(st["malformed_receipts"], [])


if __name__ == "__main__":
    unittest.main()
