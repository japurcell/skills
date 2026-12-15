#!/usr/bin/env python3
"""Unit tests for skills/default/exec-plans/scripts/execplan.py via its public CLI."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[4]
CLI = REPO_ROOT / "skills/default/exec-plans/scripts/execplan.py"
CLI_SPEC = importlib.util.spec_from_file_location("execplan_cli", CLI)
CLI_MODULE = importlib.util.module_from_spec(CLI_SPEC)
CLI_SPEC.loader.exec_module(CLI_MODULE)


def make_valid_plan(slug: str = "demo-plan") -> dict:
    return {
        "schema_version": 1,
        "slug": slug,
        "title": "Demo Plan",
        "milestones": [
            {
                "id": "m1",
                "title": "Milestone 1",
                "prerequisites": [],
                "required_checks": [
                    {
                        "id": "m1-unit",
                        "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "cwd": ".",
                        "timeout_seconds": 60,
                    },
                    {
                        "id": "m1-ci",
                        "runner": "ci",
                        "description": "CI Linux build",
                    },
                    {
                        "id": "m1-approve",
                        "runner": "manual",
                        "description": "Owner approval",
                    },
                ],
            }
        ],
        "tasks": [
            {
                "id": "t1",
                "milestone": "m1",
                "title": "Task 1",
                "prerequisites": [],
                "write_scope": ["src/a.py", "tests/test_a.py"],
                "outputs": ["src/a.py", "tests/test_a.py"],
                "required_checks": [
                    {
                        "id": "t1-unit",
                        "runner": "local",
                        "cmd": ["python3", "-c", "print('t1')"],
                        "cwd": ".",
                        "timeout_seconds": 60,
                    }
                ],
                "decision_refs": ["DEC-01"],
                "brief_file": "tasks/t1.md",
                "stop_condition": "Stop with passing tests.",
            }
        ],
        "replacement": None,
    }


def make_plan_md() -> str:
    return "# Demo Plan\n\n## Decision Log\n\n- DEC-01: Use modular layout.\n\n### DEC-02: Secondary decision\n"


def make_task_receipt(plan: dict, task_id: str, tested_sha: str) -> dict:
    task = next(task for task in plan["tasks"] if task["id"] == task_id)
    return {
        "schema_version": 1,
        "kind": "task",
        "task_id": task_id,
        "base_sha": tested_sha,
        "tested_sha": tested_sha,
        "dirty": False,
        "outputs": task["outputs"],
        "checks": [
            {
                "id": check["id"],
                "runner": "local",
                "cmd": check["cmd"],
                "exit_code": 0,
                "timed_out": False,
                "outcome": "pass",
                "summary": "passed",
                "log_path": None,
            }
            for check in task["required_checks"]
        ],
        "outcome": "pass",
        "recorded_at": "2026-12-02T00:00:00Z",
    }


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def init_git_repo(root: Path) -> None:
    git(root, "init", "-b", "main")
    git(root, "config", "user.name", "Test User")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "commit.gpgsign", "false")
    git(root, "config", "core.hooksPath", str(root / "no-hooks"))


class TestExecPlanCLI(unittest.TestCase):
    def run_cli(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI), *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def make_plan_dir(self, root: Path, rel: str = "brain/plans/demo-plan", plan: dict | None = None) -> Path:
        pdir = root / rel
        (pdir / "tasks").mkdir(parents=True, exist_ok=True)
        (pdir / "receipts/tasks").mkdir(parents=True, exist_ok=True)
        (pdir / "receipts/milestones").mkdir(parents=True, exist_ok=True)
        (pdir / "plan.md").write_text(make_plan_md(), encoding="utf-8")
        (pdir / "tasks/t1.md").write_text("# t1\n", encoding="utf-8")
        (pdir / "plan.json").write_text(
            json.dumps(plan if plan is not None else make_valid_plan(), indent=2) + "\n",
            encoding="utf-8",
        )
        return pdir

    def test_help_and_allow_abbrev_false(self):
        res = self.run_cli("--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("init", res.stdout)
        self.assertIn("validate", res.stdout)
        self.assertIn("status", res.stdout)
        self.assertEqual(res.stderr, "")

        # Abbreviated flag must fail with exit 2
        with tempfile.TemporaryDirectory() as tmp:
            res2 = self.run_cli("validate", tmp, "--js")
            self.assertEqual(res2.returncode, 2)
            self.assertEqual(res2.stdout, "")

    def test_init_scaffolds_valid_skeleton_and_force_preserves_tasks_and_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = root / "brain/plans/my-feature"
            res = self.run_cli("init", str(pdir), "--title", "My Feature Plan", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((pdir / "plan.md").is_file())
            self.assertTrue((pdir / "plan.json").is_file())
            self.assertTrue((pdir / "tasks").is_dir())
            self.assertTrue((pdir / "receipts/tasks").is_dir())
            self.assertTrue((pdir / "receipts/milestones").is_dir())

            # Scaffolded plan must immediately validate
            val = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(val.returncode, 0, val.stdout + val.stderr)
            payload = json.loads(val.stdout)
            self.assertTrue(payload["valid"])
            self.assertEqual(payload["slug"], "my-feature")

            # Second init without --force refuses
            res_refuse = self.run_cli("init", str(pdir), "--title", "Overwrite", cwd=root)
            self.assertEqual(res_refuse.returncode, 1)

            # --force overwrites plan.md/plan.json while preserving tasks/ and receipts/
            (pdir / "tasks/keep.md").write_text("keep me\n", encoding="utf-8")
            (pdir / "receipts/tasks/t1.json").write_text("{}", encoding="utf-8")
            res_force = self.run_cli("init", str(pdir), "--title", "Updated Title", "--force", cwd=root)
            self.assertEqual(res_force.returncode, 0, res_force.stderr)
            self.assertEqual((pdir / "tasks/keep.md").read_text(encoding="utf-8"), "keep me\n")
            self.assertEqual((pdir / "receipts/tasks/t1.json").read_text(encoding="utf-8"), "{}")
            self.assertIn("Updated Title", (pdir / "plan.md").read_text(encoding="utf-8"))

    def test_windows_scaffold_fallback_replaces_regular_file_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = self.make_plan_dir(root)
            target = pdir / "plan.md"
            CLI_MODULE._atomic_write_scaffold_windows(pdir, "plan.md", "# Replaced\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "# Replaced\n")
            self.assertFalse(any(p.name.startswith(".plan.md.") for p in pdir.iterdir()))

    def test_valid_plan_and_sibling_accomplishment_report_tolerance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = self.make_plan_dir(root)
            (pdir / "accomplishment-report.md").write_text("# Report\n", encoding="utf-8")
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["valid"])

    def test_duplicate_json_keys_and_unknown_schema_version_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = self.make_plan_dir(root)
            (pdir / "plan.json").write_text('{"schema_version": 1, "schema_version": 1}', encoding="utf-8")
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stdout, "")
            self.assertIn("duplicate JSON key", res.stderr)

            bad_ver = make_valid_plan()
            bad_ver["schema_version"] = 2
            (pdir / "plan.json").write_text(json.dumps(bad_ver), encoding="utf-8")
            res2 = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res2.returncode, 2)
            self.assertEqual(res2.stdout, "")
            self.assertIn("schema_version", res2.stderr)

    def test_cross_milestone_deadlock_and_check_runner_and_globs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            plan["milestones"].append({
                "id": "m2",
                "title": "Milestone 2",
                "prerequisites": ["m1"],
                "required_checks": [],
            })
            t2 = copy.deepcopy(plan["tasks"][0])
            t2["id"] = "t2"
            t2["milestone"] = "m2"
            t2["brief_file"] = None
            plan["tasks"].append(t2)
            # Deadlock: m1 task t1 depends on m2 task t2 (m2 depends on m1)
            plan["tasks"][0]["prerequisites"] = ["t2"]
            pdir = self.make_plan_dir(root, plan=plan)
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 1)
            errs = " ".join(json.loads(res.stdout)["errors"])
            self.assertIn("not a prerequisite milestone", errs)

            # Task with ci runner forbidden
            plan2 = make_valid_plan()
            plan2["tasks"][0]["required_checks"].append({
                "id": "bad-ci",
                "runner": "ci",
                "description": "not allowed on tasks",
            })
            (pdir / "plan.json").write_text(json.dumps(plan2), encoding="utf-8")
            res2 = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res2.returncode, 1)
            self.assertIn("only allowed on milestones", " ".join(json.loads(res2.stdout)["errors"]))

            # Partial-segment **, .. traversal, reserved plan-dir write_scope, output outside scope
            plan3 = make_valid_plan()
            plan3["tasks"][0]["write_scope"] = ["src/a**b.py", "../escape.py", "brain/plans/demo-plan/plan.json"]
            plan3["tasks"][0]["outputs"] = ["src/not_in_scope.py"]
            (pdir / "plan.json").write_text(json.dumps(plan3), encoding="utf-8")
            res3 = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res3.returncode, 1)
            errs3 = " ".join(json.loads(res3.stdout)["errors"])
            self.assertIn("a**b.py", errs3)
            self.assertIn("../escape.py", errs3)
            self.assertIn("reserved plan control path", errs3)

    def test_dec_anchors_and_brief_file_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            plan["tasks"][0]["decision_refs"] = ["DEC-99"]
            pdir = self.make_plan_dir(root, plan=plan)
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 1)
            self.assertIn("DEC-99", " ".join(json.loads(res.stdout)["errors"]))

            # Symlink escape in brief_file
            plan2 = make_valid_plan()
            (pdir / "plan.json").write_text(json.dumps(plan2), encoding="utf-8")
            outside = root / "outside.md"
            outside.write_text("# outside\n", encoding="utf-8")
            (pdir / "tasks/t1.md").unlink()
            (pdir / "tasks/t1.md").symlink_to(outside)
            res2 = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res2.returncode, 1)
            self.assertIn("escapes", " ".join(json.loads(res2.stdout)["errors"]))

    def test_brief_symlink_chain_resolves_to_regular_file_on_disk_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            plan = make_valid_plan()
            plan["tasks"][0]["brief_file"] = "tasks/alias-two.md"
            pdir = self.make_plan_dir(root, plan=plan)
            (pdir / "tasks/subdir").mkdir()
            (pdir / "tasks/subdir/keep.md").write_text("# keep\n", encoding="utf-8")
            (pdir / "tasks/alias-one.md").symlink_to("subdir/../t1.md")
            (pdir / "tasks/alias-two.md").symlink_to("alias-one.md")
            disk = self.run_cli("validate", "brain/plans/demo-plan", "--json", cwd=root)
            self.assertEqual(disk.returncode, 0, disk.stdout + disk.stderr)
            git(root, "add", "-A")
            git(root, "commit", "-m", "add plan with task brief links")
            rev = self.run_cli("validate", "brain/plans/demo-plan", "--rev", "HEAD", "--json", cwd=root)
            self.assertEqual(rev.returncode, 0, rev.stdout + rev.stderr)

    def test_replacement_slot_isolation_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            plan["tasks"] = [
                {
                    "id": "t0-probe",
                    "milestone": "m1",
                    "title": "Probe",
                    "prerequisites": [],
                    "write_scope": ["notes/probe.md"],
                    "outputs": ["notes/probe.md"],
                    "required_checks": [],
                    "decision_refs": ["DEC-01"],
                    "brief_file": None,
                    "stop_condition": "Done",
                },
                {
                    "id": "t1-cand",
                    "milestone": "m1",
                    "title": "Candidate",
                    "prerequisites": ["t0-probe"],
                    "write_scope": ["src/new.py"],
                    "outputs": ["src/new.py"],
                    "required_checks": [],
                    "decision_refs": ["DEC-01"],
                    "brief_file": None,
                    "stop_condition": "Done",
                },
                {
                    "id": "t2-cmp",
                    "milestone": "m1",
                    "title": "Compare",
                    "prerequisites": ["t1-cand"],
                    "write_scope": ["tests/test_cmp.py"],
                    "outputs": ["tests/test_cmp.py"],
                    "required_checks": [
                        {"id": "cmp", "runner": "local", "cmd": ["python3", "-c", "pass"]}
                    ],
                    "decision_refs": ["DEC-01"],
                    "brief_file": None,
                    "stop_condition": "Done",
                },
                {
                    "id": "t3-promote",
                    "milestone": "m1",
                    "title": "Promote",
                    "prerequisites": ["t2-cmp"],
                    "write_scope": ["src/legacy/**"],
                    "outputs": ["src/legacy/dispatch.py"],
                    "required_checks": [],
                    "decision_refs": ["DEC-01"],
                    "brief_file": None,
                    "stop_condition": "Done",
                },
            ]
            plan["replacement"] = {
                "probes": ["t0-probe"],
                "original": ["src/legacy"],
                "candidate": {"task_id": "t1-cand", "paths": ["src/new.py"]},
                "comparison": {"task_id": "t2-cmp"},
                "promotion": {"task_id": "t3-promote", "approval_check_id": "m1-approve"},
            }
            pdir = self.make_plan_dir(root, plan=plan)
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Violate original isolation via directory-prefix overlap in candidate
            bad = copy.deepcopy(plan)
            bad["tasks"][1]["write_scope"].append("src/legacy/helper.py")
            (pdir / "plan.json").write_text(json.dumps(bad), encoding="utf-8")
            res2 = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res2.returncode, 1)
            self.assertIn("overlaps replacement.original", " ".join(json.loads(res2.stdout)["errors"]))

    def test_rev_head_ignores_dirty_working_tree_and_status_tracks_staleness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            pdir = self.make_plan_dir(root)
            (root / "src").mkdir()
            (root / "src/a.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-m", "init plan")
            sha1 = git(root, "rev-parse", "HEAD")
            task_receipt = make_task_receipt(make_valid_plan(), "t1", sha1)
            (pdir / "receipts/tasks/t1.json").write_text(json.dumps(task_receipt), encoding="utf-8")

            # Dirty the working tree with broken JSON; --rev HEAD must still pass
            (pdir / "plan.json").write_text("{broken", encoding="utf-8")
            res_rev = self.run_cli("validate", "brain/plans/demo-plan", "--rev", "HEAD", "--json", cwd=root)
            self.assertEqual(res_rev.returncode, 0, res_rev.stdout + res_rev.stderr)

            # Restore plan.json and add a milestone receipt for sha1 + an orphaned receipt
            git(root, "checkout", "--", "brain/plans/demo-plan/plan.json")
            m_receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": sha1,
                "task_receipts": {"t1": sha1},
                "checks": [
                    {
                        "id": "m1-unit",
                        "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "outcome": "pass",
                        "exit_code": 0,
                        "timed_out": False,
                        "summary": "passed",
                        "log_path": None,
                    },
                    {
                        "id": "m1-ci", "runner": "ci", "outcome": "pass",
                        "tested_sha": sha1, "ref": "ci-run", "summary": "passed",
                    },
                    {
                        "id": "m1-approve", "runner": "manual", "outcome": "pass",
                        "tested_sha": sha1, "ref": "owner-approval", "summary": "approved",
                    },
                ],
                "status": "met",
                "pending_checks": [],
                "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(m_receipt), encoding="utf-8")
            (pdir / "receipts/tasks/orphan.json").write_text("{}", encoding="utf-8")

            # At sha1, milestone is NOT stale
            st1 = self.run_cli("status", "brain/plans/demo-plan", "--json", cwd=root)
            self.assertEqual(st1.returncode, 0, st1.stderr)
            d1 = json.loads(st1.stdout)
            self.assertFalse(d1["milestones"][0]["stale"])
            self.assertEqual(d1["milestones"][0]["status"], "met")
            self.assertIn("receipts/tasks/orphan.json", d1["orphaned_receipts"])

            # Mutate code -> milestone becomes stale
            (root / "src/a.py").write_text("x = 2\n", encoding="utf-8")
            git(root, "add", "src/a.py")
            git(root, "commit", "-m", "change code")
            st2 = self.run_cli("status", "brain/plans/demo-plan", "--json", cwd=root)
            self.assertEqual(st2.returncode, 0, st2.stderr)
            d2 = json.loads(st2.stdout)
            self.assertTrue(d2["milestones"][0]["stale"])
            self.assertFalse((pdir / "STATUS.md").exists())

    def test_linked_checkout_uses_its_own_head_and_live_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp)
            primary = outside / "primary"
            primary.mkdir()
            init_git_repo(primary)
            rel = "brain/plans/shared"
            self.make_plan_dir(primary, rel, make_valid_plan("primary-plan"))
            git(primary, "add", "-A")
            git(primary, "commit", "-m", "Primary plan")
            primary_head = git(primary, "rev-parse", "HEAD")
            linked = outside / "linked"
            git(primary, "worktree", "add", "--detach", str(linked), primary_head)
            plan = make_valid_plan("linked-plan")
            plan["title"] = "Linked plan"
            pdir = self.make_plan_dir(linked, rel, plan)
            git(linked, "add", "-A")
            git(linked, "commit", "-m", "Linked plan")
            tested = git(linked, "rev-parse", "HEAD")
            task_receipt = make_task_receipt(plan, "t1", tested)
            (pdir / "receipts/tasks/t1.json").write_text(json.dumps(task_receipt), encoding="utf-8")
            milestone_receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": tested,
                "task_receipts": {"t1": tested},
                "checks": [
                    {
                        "id": "m1-unit", "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "outcome": "pass", "exit_code": 0,
                        "timed_out": False, "summary": "passed", "log_path": None,
                    },
                    {
                        "id": "m1-ci", "runner": "ci", "outcome": "pass",
                        "tested_sha": tested, "ref": "ci-run", "summary": "passed",
                    },
                    {
                        "id": "m1-approve", "runner": "manual", "outcome": "pass",
                        "tested_sha": tested, "ref": "approval", "summary": "approved",
                    },
                ],
                "status": "met",
                "pending_checks": [],
                "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(
                json.dumps(milestone_receipt), encoding="utf-8"
            )
            git(linked, "add", "-A")
            git(linked, "commit", "-m", "Record verification")
            linked_head = git(linked, "rev-parse", "HEAD")
            self.assertNotEqual(primary_head, linked_head)
            plan["slug"] = "live-plan"
            (pdir / "plan.json").write_text(json.dumps(plan), encoding="utf-8")

            for label, cwd, path, revision, slug, expected_rev in (
                ("symbolic", pdir.parent, "shared", "HEAD", "linked-plan", linked_head),
                ("explicit linked", outside, str(pdir), linked_head, "linked-plan", linked_head),
                ("explicit primary", linked, rel, primary_head, "primary-plan", primary_head),
                ("live", linked, rel, None, "live-plan", None),
            ):
                for command in ("validate", "status"):
                    with self.subTest(label=label, command=command):
                        flags = ["--rev", revision] if revision else []
                        result = self.run_cli(command, path, *flags, "--json", cwd=cwd)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        payload = json.loads(result.stdout)
                        self.assertEqual(payload["rev"], expected_rev)
                        self.assertEqual(payload["slug"], slug)
                        self.assertEqual(payload["plan_dir"], rel)
                        if command == "status":
                            self.assertEqual(payload["git_head"], expected_rev or linked_head)
                            if slug == "primary-plan":
                                self.assertEqual(payload["tasks"][0]["status"], "pending")
                            else:
                                self.assertEqual(payload["tasks"][0]["status"], "done")
                                self.assertFalse(payload["milestones"][0]["stale"])
                                self.assertEqual(payload["milestones"][0]["status"], "met")

            (linked / "changed.txt").write_text("changed\n", encoding="utf-8")
            git(linked, "add", "changed.txt")
            git(linked, "commit", "-m", "Change verified tree")
            result = self.run_cli("status", rel, "--rev", "HEAD", "--json", cwd=linked)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(json.loads(result.stdout)["milestones"][0]["stale"])

    def test_missing_historical_plan_uses_absolute_paths_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp)
            caller = outside / "unrelated"
            caller.mkdir()
            init_git_repo(caller)
            git(caller, "commit", "--allow-empty", "-m", "Unrelated repository")
            primary = outside / "primary"
            primary.mkdir()
            init_git_repo(primary)
            git(primary, "commit", "--allow-empty", "-m", "No plan")
            linked = outside / "linked"
            git(primary, "worktree", "add", "-b", "linked", str(linked))
            rel = "brain/plans/historical"
            pdir = self.make_plan_dir(linked, rel)
            git(linked, "add", "-A")
            git(linked, "commit", "-m", "Historical plan")
            historical = git(linked, "rev-parse", "HEAD")
            git(linked, "rm", "-r", rel)
            git(linked, "commit", "-m", "Remove historical plan")
            for directory in ("receipts/tasks", "receipts/milestones", "receipts", "."):
                (pdir / directory).rmdir()
            self.assertFalse(pdir.exists())
            for command in ("validate", "status"):
                with self.subTest(command=command):
                    result = self.run_cli(command, str(pdir), "--rev", historical, "--json", cwd=caller)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(json.loads(result.stdout)["rev"], historical)

                    for rev, message in (("HEAD", "not found"), ("bad-ref", "invalid Git revision")):
                        result = self.run_cli(command, str(pdir), "--rev", rev, "--json", cwd=caller)
                        self.assertEqual(result.returncode, 2)
                        self.assertEqual(result.stdout, "")
                        self.assertIn(message, result.stderr)

    def test_bare_and_non_git_revision_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp)
            bare = outside / "bare.git"
            git(outside, "init", "--bare", str(bare))
            for command in ("validate", "status"):
                for parent, message in (
                    (bare, "bare Git repositories are not supported"),
                    (outside, "--rev requires a Git repository"),
                ):
                    with self.subTest(command=command, parent=parent):
                        result = self.run_cli(command, str(parent / "missing"), "--rev", "HEAD",
                                              "--json", cwd=outside)
                        self.assertEqual(result.returncode, 2)
                        self.assertEqual(result.stdout, "")
                        self.assertIn(message, result.stderr)

    def test_status_works_outside_git_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = self.make_plan_dir(root)
            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertIsNone(data["git_head"])
            self.assertEqual(data["tasks"][0]["status"], "pending")

    def test_status_reports_valid_no_commit_pass_receipt_as_dirty_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            pdir = self.make_plan_dir(root, plan=plan)
            receipt = make_task_receipt(plan, "t1", "a" * 40)
            receipt["tested_sha"] = None
            receipt["dirty"] = True
            (pdir / "receipts/tasks/t1.json").write_text(json.dumps(receipt), encoding="utf-8")

            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            task = data["tasks"][0]
            self.assertEqual(task["status"], "done")
            self.assertIsNone(task["tested_sha"])
            self.assertTrue(task["dirty"])
            self.assertEqual(data["malformed_receipts"], [])
            self.assertEqual(data["milestones"][0]["status"], "open")

    def test_disk_validation_does_not_require_empty_tasks_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            plan["tasks"][0]["brief_file"] = None
            pdir = self.make_plan_dir(root, plan=plan)
            (pdir / "tasks/t1.md").unlink()
            (pdir / "tasks").rmdir()
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["valid"])

    def make_milestone_evidence_fixtures(self, root: Path) -> dict[str, list[str]]:
        init_git_repo(root)
        cases = (
            "valid-control", "external-tree", "external-tag", "milestone-tree",
            "milestone-tag", "pending-timeout", "missing-pass-log", "non-null-pass-log",
        )
        for case in cases:
            self.make_plan_dir(root, f"brain/plans/{case}", make_valid_plan(case))
        git(root, "add", "-A")
        git(root, "commit", "-m", "Commit plans")
        sha = git(root, "rev-parse", "HEAD")
        tree = git(root, "rev-parse", "HEAD^{tree}")
        git(root, "-c", "tag.gpgsign=false", "tag", "-a", "evidence-tag", "-m", "Annotated fixture")
        tag = git(root, "rev-parse", "refs/tags/evidence-tag")
        malformed = "receipts/milestones/m1.json"
        expected = {}
        for case in cases:
            pdir = root / "brain/plans" / case
            (pdir / "receipts/tasks/t1.json").write_text(
                json.dumps(make_task_receipt(make_valid_plan(case), "t1", sha)), encoding="utf-8"
            )
            local = {
                "id": "m1-unit", "runner": "local", "outcome": "pass",
                "cmd": ["python3", "-c", "print('m1')"],
                "exit_code": 0, "timed_out": False, "summary": "passed", "log_path": None,
            }
            ci = {"id": "m1-ci", "runner": "ci", "outcome": "pass", "tested_sha": sha, "ref": "ci-run"}
            approve = {
                "id": "m1-approve", "runner": "manual", "outcome": "pass",
                "tested_sha": sha, "ref": "approval",
            }
            receipt = {
                "schema_version": 1, "kind": "milestone", "milestone_id": "m1",
                "tested_sha": sha, "task_receipts": {"t1": sha}, "checks": [local, ci, approve],
                "status": "met", "pending_checks": [], "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            if case.startswith("external-"):
                ci["tested_sha"] = tree if case.endswith("-tree") else tag
            elif case.startswith("milestone-"):
                object_id = tree if case.endswith("-tree") else tag
                receipt["tested_sha"] = ci["tested_sha"] = approve["tested_sha"] = object_id
            elif case == "pending-timeout":
                local.update(outcome="pending", exit_code=None, timed_out=True, summary=None)
                receipt.update(status="open", pending_checks=["m1-unit"])
            elif case == "missing-pass-log":
                del local["log_path"]
            elif case == "non-null-pass-log":
                local["log_path"] = "local.log"
            (pdir / malformed).write_text(json.dumps(receipt), encoding="utf-8")
            expected[case] = [] if case == "valid-control" else [malformed]
        git(root, "add", "-A")
        git(root, "commit", "-m", "Record milestone evidence fixtures")
        return expected

    def test_status_rejects_invalid_milestone_object_and_local_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = self.make_milestone_evidence_fixtures(root)
            for case, malformed in expected.items():
                for rev in ([], ["--rev", "HEAD"]):
                    with self.subTest(case=case, rev=rev):
                        result = self.run_cli("status", f"brain/plans/{case}", "--json", *rev, cwd=root)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        payload = json.loads(result.stdout)
                        self.assertEqual(payload["malformed_receipts"], malformed)
                        self.assertEqual(payload["milestones"][0]["status"], "malformed" if malformed else "met")

    def test_status_round_trips_pending_and_failed_implement_receipt_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = self.make_plan_dir(root)
            sha = "a" * 40
            receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": sha,
                "task_receipts": {},
                "checks": [
                    {
                        "id": "m1-unit",
                        "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "outcome": "pending",
                        "exit_code": None,
                        "timed_out": False,
                        "summary": None,
                        "log_path": None,
                    },
                    {
                        "id": "m1-ci",
                        "runner": "ci",
                        "outcome": "fail",
                        "tested_sha": sha,
                        "ref": "run-123",
                        "summary": "failed",
                    },
                    {
                        "id": "m1-approve",
                        "runner": "manual",
                        "outcome": "pending",
                        "tested_sha": None,
                        "ref": None,
                        "summary": None,
                    },
                ],
                "status": "open",
                "pending_checks": ["m1-approve", "m1-unit"],
                "failed_checks": ["m1-ci"],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["milestones"][0]["status"], "open")
            self.assertEqual(data["milestones"][0]["pending_checks"], ["m1-unit", "m1-approve"])
            self.assertEqual(data["milestones"][0]["failed_checks"], ["m1-ci"])
            self.assertEqual(data["malformed_receipts"], [])

    def test_status_accepts_v1_local_whitespace_and_optional_external_summaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            pdir = self.make_plan_dir(root, plan=plan)
            sha = "a" * 40
            task_receipt = make_task_receipt(plan, "t1", sha)
            (pdir / "receipts/tasks/t1.json").write_text(json.dumps(task_receipt), encoding="utf-8")
            receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": sha,
                "task_receipts": {"t1": sha},
                "checks": [
                    {
                        "id": "m1-unit", "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "outcome": "pass", "exit_code": 0,
                        "timed_out": False, "summary": "   ", "log_path": None,
                    },
                    {
                        "id": "m1-ci", "runner": "ci", "outcome": "pass",
                        "tested_sha": sha, "ref": "ci-run", "summary": None,
                    },
                    {
                        "id": "m1-approve", "runner": "manual", "outcome": "pass",
                        "tested_sha": sha, "ref": "approved",
                    },
                ],
                "status": "met",
                "pending_checks": [],
                "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["milestones"][0]["status"], "met")
            self.assertEqual(data["malformed_receipts"], [])

            receipt["task_receipts"]["t1"] = "b" * 40
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            mismatch = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(mismatch.returncode, 0, mismatch.stderr)
            self.assertIn("receipts/milestones/m1.json", json.loads(mismatch.stdout)["malformed_receipts"])

    def test_status_rejects_external_check_from_non_equivalent_code_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            plan = make_valid_plan()
            pdir = self.make_plan_dir(root, plan=plan)
            (root / "src").mkdir()
            (root / "src/a.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-m", "initial plan")
            sha1 = git(root, "rev-parse", "HEAD")
            (root / "src/a.py").write_text("x = 2\n", encoding="utf-8")
            git(root, "add", "src/a.py")
            git(root, "commit", "-m", "change checked code")
            sha2 = git(root, "rev-parse", "HEAD")
            task_receipt = make_task_receipt(plan, "t1", sha1)
            (pdir / "receipts/tasks/t1.json").write_text(json.dumps(task_receipt), encoding="utf-8")
            receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": sha2,
                "task_receipts": {"t1": sha1},
                "checks": [
                    {
                        "id": "m1-unit", "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "outcome": "pass", "exit_code": 0,
                        "timed_out": False, "summary": "passed", "log_path": None,
                    },
                    {
                        "id": "m1-ci", "runner": "ci", "outcome": "pass",
                        "tested_sha": sha1, "ref": "old-run", "summary": "passed",
                    },
                    {
                        "id": "m1-approve", "runner": "manual", "outcome": "pass",
                        "tested_sha": sha2, "ref": "approved", "summary": "approved",
                    },
                ],
                "status": "met",
                "pending_checks": [],
                "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertNotEqual(data["milestones"][0]["status"], "met")
            self.assertIn("receipts/milestones/m1.json", data["malformed_receipts"])

    def test_open_pre_promotion_receipt_with_no_remaining_checks_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            promotion = copy.deepcopy(plan["tasks"][0])
            promotion["id"] = "t2-promotion"
            promotion["title"] = "Unmerged promotion task"
            promotion["write_scope"] = ["src/promotion.py"]
            promotion["outputs"] = ["src/promotion.py"]
            promotion["prerequisites"] = ["t1"]
            promotion["brief_file"] = None
            plan["tasks"].append(promotion)
            pdir = self.make_plan_dir(root, plan=plan)
            sha = "a" * 40
            receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": sha,
                "task_receipts": {"t1": "b" * 40},
                "checks": [
                    {
                        "id": "m1-unit", "runner": "local",
                        "cmd": ["python3", "-c", "print('m1')"],
                        "outcome": "pass", "exit_code": 0,
                        "timed_out": False, "summary": "passed", "log_path": None,
                    },
                    {
                        "id": "m1-ci", "runner": "ci", "outcome": "pass",
                        "tested_sha": sha, "ref": "ci-run", "summary": "passed",
                    },
                    {
                        "id": "m1-approve", "runner": "manual", "outcome": "pass",
                        "tested_sha": sha, "ref": "approved", "summary": "approved",
                    },
                ],
                "status": "open",
                "pending_checks": [],
                "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            task_receipt = make_task_receipt(plan, "t1", "b" * 40)
            (pdir / "receipts/tasks/t1.json").write_text(json.dumps(task_receipt), encoding="utf-8")
            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["milestones"][0]["status"], "open")
            self.assertEqual(data["malformed_receipts"], [])

    def test_revision_status_ignores_nested_receipt_with_declared_basename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            pdir = self.make_plan_dir(root)
            nested = pdir / "receipts/milestones/archive/m1.json"
            nested.parent.mkdir(parents=True)
            nested.write_text("{}", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-m", "add nested receipt")
            res = self.run_cli("status", "brain/plans/demo-plan", "--rev", "HEAD", "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["milestones"][0]["status"], "open")
            self.assertIn("receipts/milestones/archive/m1.json", data["orphaned_receipts"])

    def test_status_does_not_report_milestone_met_without_declared_check_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdir = self.make_plan_dir(root)
            receipt = {
                "schema_version": 1,
                "kind": "milestone",
                "milestone_id": "m1",
                "tested_sha": "a" * 40,
                "task_receipts": {},
                "checks": [],
                "status": "met",
                "pending_checks": [],
                "failed_checks": [],
                "recorded_at": "2026-12-02T00:00:00Z",
            }
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            res = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertNotEqual(data["milestones"][0]["status"], "met")
            self.assertIn("receipts/milestones/m1.json", data["malformed_receipts"])

            receipt["checks"] = [{"id": "m1-unit", "runner": "local", "outcome": []}]
            (pdir / "receipts/milestones/m1.json").write_text(json.dumps(receipt), encoding="utf-8")
            malformed = self.run_cli("status", str(pdir), "--json", cwd=root)
            self.assertEqual(malformed.returncode, 0, malformed.stderr)
            self.assertIn("receipts/milestones/m1.json", json.loads(malformed.stdout)["malformed_receipts"])

    def test_malformed_replacement_paths_return_validation_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            plan["tasks"][0]["write_scope"] = None
            plan["tasks"][0]["outputs"] = [["unhashable"]]
            plan["replacement"] = {
                "probes": [],
                "original": ["src/old.py"],
                "candidate": {"task_id": "t1", "paths": ["src/new.py"]},
                "comparison": {"task_id": "t1"},
                "promotion": {"task_id": "t1", "approval_check_id": None},
            }
            pdir = self.make_plan_dir(root, plan=plan)
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 1)
            self.assertNotIn("Traceback", res.stderr)
            self.assertFalse(json.loads(res.stdout)["valid"])

    def test_malformed_null_tasks_returns_structured_error_not_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = make_valid_plan()
            plan["tasks"] = None
            pdir = self.make_plan_dir(root, plan=plan)
            res = self.run_cli("validate", str(pdir), "--json", cwd=root)
            self.assertEqual(res.returncode, 1)
            self.assertNotIn("Traceback", res.stderr)
            self.assertFalse(json.loads(res.stdout)["valid"])

    def test_malformed_decision_refs_report_errors_on_disk_and_at_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            plan = make_valid_plan()
            plan["tasks"][0]["decision_refs"] = None
            pdir = self.make_plan_dir(root, plan=plan)
            git(root, "add", ".")
            git(root, "commit", "-m", "draft plan")
            for revision in [(), ("--rev", "HEAD")]:
                with self.subTest(revision=revision):
                    res = self.run_cli("validate", str(pdir), "--json", *revision, cwd=root)
                    self.assertNotIn("Traceback", res.stderr)
                    self.assertEqual(res.returncode, 1)
                    result = json.loads(res.stdout)
                    self.assertFalse(result["valid"])
                    self.assertTrue(any("decision_refs" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
