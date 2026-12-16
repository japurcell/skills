#!/usr/bin/env python3
"""Unit tests for skills/default/execplan-implement/scripts/implement.py in real disposable Git repos."""

from __future__ import annotations

import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from test_rebind import RangeRebindTests, confirmed_rebind


REPO_ROOT = Path(__file__).resolve().parents[4]
CLI = REPO_ROOT / "skills/default/execplan-implement/scripts/implement.py"
AUTHOR_CLI = REPO_ROOT / "skills/default/exec-plans/scripts/execplan.py"


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def make_plan(slug: str = "demo-plan", *, with_ci: bool = False, with_replacement: bool = False) -> dict:
    m1_checks = [
        {
            "id": "m1-unit",
            "runner": "local",
            "cmd": [sys.executable, "-c", "print('m1 ok')"],
            "cwd": ".",
            "timeout_seconds": 30,
        }
    ]
    if with_ci:
        m1_checks.append({"id": "ci-linux", "runner": "ci", "description": "CI Linux"})
        m1_checks.append({"id": "owner-approval", "runner": "manual", "description": "Owner approval"})

    tasks = [
        {
            "id": "t1",
            "milestone": "m1",
            "title": "Task 1",
            "prerequisites": [],
            "write_scope": ["src/a.py", "src/sub/**"],
            "outputs": ["src/a.py"],
            "required_checks": [
                {
                    "id": "t1-check",
                    "runner": "local",
                    "cmd": [sys.executable, "-c", "print('t1 ok')"],
                    "cwd": ".",
                    "timeout_seconds": 30,
                }
            ],
            "decision_refs": ["DEC-01"],
            "brief_file": None,
            "stop_condition": "Done",
        }
    ]
    replacement = None
    if with_replacement:
        tasks = [
            {
                "id": "t1-cand",
                "milestone": "m1",
                "title": "Candidate",
                "prerequisites": [],
                "write_scope": ["src/cand.py"],
                "outputs": ["src/cand.py"],
                "required_checks": [
                    {"id": "c1", "runner": "local", "cmd": [sys.executable, "-c", "print('ok')"]}
                ],
                "decision_refs": ["DEC-01"],
                "brief_file": None,
                "stop_condition": "Done",
            },
            {
                "id": "t2-cmp",
                "milestone": "m1",
                "title": "Compare",
                "prerequisites": ["t1-cand"],
                "write_scope": ["tests/cmp.py"],
                "outputs": ["tests/cmp.py"],
                "required_checks": [
                    {"id": "cmp", "runner": "local", "cmd": [sys.executable, "-c", "print('ok')"]}
                ],
                "decision_refs": ["DEC-01"],
                "brief_file": None,
                "stop_condition": "Done",
            },
            {
                "id": "t3-promote",
                "milestone": "m2",
                "title": "Promote",
                "prerequisites": ["t2-cmp"],
                "write_scope": ["src/legacy.py"],
                "outputs": ["src/legacy.py"],
                "required_checks": [],
                "decision_refs": ["DEC-01"],
                "brief_file": None,
                "stop_condition": "Done",
            },
        ]
        replacement = {
            "probes": [],
            "original": ["src/legacy.py"],
            "candidate": {"task_id": "t1-cand", "paths": ["src/cand.py"]},
            "comparison": {"task_id": "t2-cmp"},
            "promotion": {"task_id": "t3-promote", "approval_check_id": "owner-approval"},
        }

    milestones = [
        {
            "id": "m1",
            "title": "Milestone 1",
            "prerequisites": [],
            "required_checks": m1_checks,
        }
    ]
    if with_replacement:
        milestones.append({
            "id": "m2",
            "title": "Milestone 2",
            "prerequisites": ["m1"],
            "required_checks": [],
        })

    return {
        "schema_version": 1,
        "slug": slug,
        "title": "Demo Plan",
        "milestones": milestones,
        "tasks": tasks,
        "replacement": replacement,
    }


def dirty_correction_args(base: str, correction: Path | str) -> tuple[str, ...]:
    return ("--mode", "no-commit", "verify-correction", "t1", "--base", base,
            "--worktree", str(correction))


def committed_correction_args(base: str, target: str, correction: Path) -> tuple[str, ...]:
    return ("verify-correction", "t1", "--base", base, "--target", target,
            "--worktree", str(correction))


def desktop_home_env(home: Path) -> dict[str, str]:
    return {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}


def start_execution_args(baseline: str) -> list[str]:
    return ["--plan", "brain/plans/demo-plan", "--mode", "full", "--branch",
            "execplan/integration/demo-plan", "worktree", "create", "t1", "--start-execution", baseline]


class TestImplementCLI(unittest.TestCase):
    def make_repo(self, plan: dict, plan_rel: str = "brain/plans/demo-plan") -> Path:
        tmp = tempfile.TemporaryDirectory(prefix="impl-test-")
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name) / "repo"
        repo.mkdir()
        git(repo, "init", "-b", "main")
        git(repo, "config", "user.name", "Test User")
        git(repo, "config", "user.email", "test@example.com")
        git(repo, "config", "commit.gpgsign", "false")
        pdir = repo / plan_rel
        pdir.mkdir(parents=True)
        (pdir / "plan.md").write_text("# Demo\n\n- DEC-01: Decision\n", encoding="utf-8")
        (pdir / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src/a.py").write_text("v = 0\n", encoding="utf-8")
        (repo / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-m", "initial commit")
        return repo

    def run_cli(self, repo: Path, *args: str, env: dict[str, str] | None = None) -> tuple[int, dict | None, str]:
        proc = subprocess.run(
            [sys.executable, str(CLI), *args],
            cwd=str(repo),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        payload = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc.returncode, payload, proc.stderr

    def assert_rejected(self, repo: Path, status: str, *args: str) -> dict:
        rc, report, err = self.run_cli(repo, *args)
        self.assertEqual(rc, 1, (report, err))
        self.assertEqual(report["status"], status, report)
        return report

    def require_ordinary_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as fixture:
            restricted = Path(fixture) / "restricted"
            restricted.mkdir(mode=0o500)
            self.assertFalse(
                os.access(restricted, os.W_OK),
                "Permission tests require a test account that cannot write to owner-read-only "
                "directories. Run this suite as an ordinary user.",
            )

    def test_configured_worktree_root_persists_through_closeout(self) -> None:
        repo = self.make_repo(make_plan())
        other = self.make_repo(make_plan())
        container = repo.parent.resolve() / "allowed"
        container.mkdir()
        paths = []
        for checkout in (repo, other):
            baseline = git(checkout, "rev-parse", "HEAD")
            rc, created, err = self.run_cli(
                checkout, *start_execution_args(baseline), "--worktree-root", str(container)
            )
            self.assertEqual(rc, 0, (created, err))
            paths.append(Path(created["path"]))
            self.assertTrue(paths[-1].is_relative_to(container.resolve()))
        self.assertNotEqual(*paths)
        self.assertFalse(repo.with_name("repo.worktrees").exists())

        args = ("--plan", "brain/plans/demo-plan")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["active_worktrees"][0]["path"], str(paths[0]))
        (paths[0] / "src/a.py").write_text("v = 2\n", encoding="utf-8")
        git(paths[0], "add", "src/a.py")
        git(paths[0], "commit", "-m", "Implement t1")
        self.handback_and_merge(repo, "t1", *args)
        rc, milestone, err = self.run_cli(repo, *args, "verify-milestone", "m1")
        self.assertEqual(rc, 0, (milestone, err))
        rc, closed, err = self.run_cli(repo, *args, "closeout")
        self.assertEqual(rc, 0, (closed, err))
        self.assertFalse(paths[0].exists())
        self.assertTrue(paths[1].is_dir())

    def test_worktree_root_access_failure_leaves_git_state_untouched(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        (repo.parent / "restricted").mkdir(mode=0o500)
        rc, result, err = self.run_cli(
            repo, *start_execution_args(baseline), "--worktree-root", str(repo.parent.resolve() / "restricted")
        )
        self.assertEqual(rc, 2, (result, err))
        self.assertIn("host write access", err)
        self.assertIn("--worktree-root", err)
        self.assertIn("--desktop-worktrees", err)
        self.assertEqual(git(repo, "branch", "--show-current"), "main")
        self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")

    def test_unsearchable_first_worker_root_offers_writable_alternatives(self) -> None:
        self.require_ordinary_permissions()
        for nested in (False, True):
            with self.subTest(nested=nested):
                repo = self.make_repo(make_plan())
                baseline = git(repo, "rev-parse", "HEAD")
                restricted = repo.parent.resolve() / "restricted"
                restricted.mkdir()
                destination = restricted / "nested" if nested else restricted
                restricted.chmod(0)
                try:
                    rc, result, err = self.run_cli(
                        repo, *start_execution_args(baseline), "--worktree-root", str(destination)
                    )
                finally:
                    restricted.chmod(0o700)
                self.assertEqual(rc, 2, (result, err))
                self.assertIn("host write access", err)
                self.assertIn(str(restricted), err)
                self.assertIn("--worktree-root", err)
                self.assertIn("--desktop-worktrees", err)
                self.assertEqual(git(repo, "branch", "--show-current"), "main")
                self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")
                self.assertNotIn(".worktreeroot", git(repo, "config", "--list", "--local"))

    def test_git_metadata_preflight_prevents_partial_worktree_start(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        objects = repo / ".git/objects"
        mode = stat.S_IMODE(objects.stat().st_mode)
        objects.chmod(0o500)
        try:
            rc, result, err = self.run_cli(repo, *start_execution_args(baseline))
        finally:
            objects.chmod(mode)
        self.assertEqual(rc, 2, (result, err))
        self.assertIn("host write access required for Git metadata", err)
        self.assertEqual(git(repo, "branch", "--show-current"), "main")
        self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")

    def test_ref_storage_preflight_prevents_partial_worktree_start(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        migrate = subprocess.run(
            ["git", "refs", "migrate", "--ref-format=reftable"],
            cwd=repo, text=True, capture_output=True, check=False,
        )
        if migrate.returncode == 0:
            storage = repo / ".git/reftable"
        else:
            self.assertTrue(
                "is not a git command" in migrate.stderr or "unknown subcommand" in migrate.stderr,
                migrate.stderr,
            )
            storage = repo / ".git/refs/heads/execplan/tasks"
            storage.mkdir(parents=True)
        before = git(repo, "config", "--list", "--local")
        mode = stat.S_IMODE(storage.stat().st_mode)
        storage.chmod(0o500)
        try:
            rc, result, err = self.run_cli(repo, *start_execution_args(baseline))
        finally:
            storage.chmod(mode)
        self.assertEqual(rc, 2, (result, err))
        self.assertIn("host write access required for Git metadata", err)
        self.assertIn(str(storage.resolve()), err)
        self.assertEqual(git(repo, "branch", "--show-current"), "main")
        self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")
        self.assertEqual(git(repo, "config", "--list", "--local"), before)

    def test_reflog_preflight_prevents_partial_worktree_start(self) -> None:
        self.require_ordinary_permissions()
        for reflog_rel in ("logs/HEAD", "logs/refs/heads/execplan/tasks"):
            with self.subTest(reflog=reflog_rel):
                repo = self.make_repo(make_plan())
                baseline = git(repo, "rev-parse", "HEAD")
                config_before = git(repo, "config", "--list", "--local")
                reflog = repo / ".git" / reflog_rel
                if not reflog.exists():
                    reflog.mkdir(parents=True)
                mode = stat.S_IMODE(reflog.stat().st_mode)
                reflog.chmod(mode & ~0o222)
                try:
                    rc, result, err = self.run_cli(repo, *start_execution_args(baseline))
                finally:
                    reflog.chmod(mode)
                self.assertEqual(rc, 2, (result, err))
                self.assertEqual(git(repo, "branch", "--show-current"), "main")
                self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")
                self.assertEqual(git(repo, "config", "--list", "--local"), config_before)
                self.assertIn("host write access required for Git reflog", err)

    def test_disabled_reflogs_do_not_require_new_log_directories(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        git(repo, "config", "core.logAllRefUpdates", "false")
        reflog_parent = repo / ".git/logs/refs/heads/execplan/tasks"
        reflog_parent.mkdir(parents=True)
        reflog_parent.chmod(0o500)
        try:
            rc, created, err = self.run_cli(repo, *start_execution_args(baseline))
        finally:
            reflog_parent.chmod(0o700)
        self.assertEqual(rc, 0, (created, err))
        self.assertFalse((reflog_parent / "demo-plan").exists())

    def test_no_commit_worktree_create_and_handback_need_no_object_writes(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        objects = repo / ".git/objects"
        mode = stat.S_IMODE(objects.stat().st_mode)
        args = ("--plan", "brain/plans/demo-plan", "--mode", "no-commit")
        objects.chmod(0o500)
        try:
            rc, created, err = self.run_cli(repo, *args, "worktree", "create", "t1", "--start-execution", baseline)
            self.assertEqual(rc, 0, (created, err))
            worker = Path(created["path"])
            (worker / "src/a.py").write_text("v = 2\n", encoding="utf-8")
            rc, result, err = self.run_cli(repo, *args, "handback", "t1")
            self.assertEqual(rc, 0, (result, err))
            self.assertEqual(git(worker, "rev-parse", "HEAD"), baseline)
        finally:
            objects.chmod(mode)

    def test_configuring_root_keeps_registered_legacy_worker(self) -> None:
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan")
        baseline = git(repo, "rev-parse", "HEAD")
        rc, legacy, err = self.run_cli(repo, *start_execution_args(baseline))
        self.assertEqual(rc, 0, (legacy, err))
        container = repo.parent.resolve() / "allowed"
        rc, reused, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                       "--worktree-root", str(container))
        self.assertEqual(rc, 0, (reused, err))
        self.assertEqual(reused["path"], legacy["path"])
        rc, removed, err = self.run_cli(repo, *args, "worktree", "cleanup")
        self.assertEqual(rc, 0, (removed, err))
        self.assertEqual(removed["removed_worktrees"], [legacy["path"]])
        rc, created, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, (created, err))
        self.assertTrue(Path(created["path"]).is_relative_to(container))

    def test_reusing_legacy_worker_does_not_publish_unwritable_alternate_root(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        rc, legacy, err = self.run_cli(repo, *start_execution_args(baseline))
        self.assertEqual(rc, 0, (legacy, err))
        before = git(repo, "config", "--local", "--list")
        container = repo.parent.resolve() / "restricted"
        container.mkdir()
        trap = repo.parent.resolve() / "unused-slot-target"
        trap.mkdir()
        module = self.load_implementation("execplan_implement_legacy_probe")
        slot = module._alternate_worker_path(repo.resolve(), "demo-plan", "t1", container).parent
        slot.symlink_to(trap, target_is_directory=True)
        container.chmod(0o500)
        args = ("--plan", "brain/plans/demo-plan")
        try:
            rc, result, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                           "--worktree-root", str(container))
        finally:
            container.chmod(0o700)
        self.assertEqual(rc, 2, (result, err))
        self.assertIn("host write access", err)
        self.assertIn(str(container), err)
        self.assertIn("--worktree-root", err)
        self.assertIn("--desktop-worktrees", err)
        self.assertEqual(git(repo, "config", "--local", "--list"), before)
        self.assertEqual(git(Path(legacy["path"]), "rev-parse", "HEAD"), baseline)

        trap.chmod(0o500)
        try:
            rc, reused, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                           "--worktree-root", str(container))
        finally:
            trap.chmod(0o700)
        self.assertEqual(rc, 0, (reused, err))
        self.assertEqual(reused["status"], "reused_worktree")
        self.assertEqual(reused["path"], legacy["path"])
        self.assertEqual(git(repo, "config", "--local", "--get", "execplan.demo-plan.worktreeRoot"), str(container))

    def test_desktop_worktree_layout_and_cleanup(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        fixture_home = repo.parent.resolve() / "fixture-home"
        fixture_home.mkdir()
        env = desktop_home_env(fixture_home)
        rc, created, err = self.run_cli(repo, *start_execution_args(baseline), "--desktop-worktrees", env=env)
        self.assertEqual(rc, 0, (created, err))
        container = fixture_home / ".codex/worktrees"
        worker = Path(created["path"])
        self.assertEqual(worker.parent.parent, container)
        self.assertEqual(worker.name, repo.name)
        rc, removed, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "worktree", "cleanup")
        self.assertEqual(rc, 0, (removed, err))
        self.assertEqual(removed["removed_worktrees"], [str(worker)])
        self.assertFalse(worker.parent.exists())

    def test_rejects_unsafe_worker_roots_before_start(self) -> None:
        repo = self.make_repo(make_plan()).resolve()
        baseline = git(repo, "rev-parse", "HEAD")
        linked = repo.parent / "linked"
        git(repo, "worktree", "add", "--detach", str(linked))
        symlink = repo.parent / "symlink"
        symlink.symlink_to(linked, target_is_directory=True)
        occupied = repo.parent / "file"
        occupied.touch()
        for root, diagnostic in (
            (repo / "nested", "outside the repository"),
            (repo.parent / "../escape", "absolute, canonical path"),
            (symlink, "without symlinks"),
            (linked, "overlaps a registered worktree"),
            (occupied, "host write access"),
        ):
            with self.subTest(root=root):
                rc, result, err = self.run_cli(
                    repo, *start_execution_args(baseline), "--worktree-root", str(root)
                )
                self.assertEqual(rc, 2, (result, err))
                self.assertIn(diagnostic, err)
                self.assertEqual(git(repo, "branch", "--show-current"), "main")
                self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")
                self.assertNotIn("execplan.", git(repo, "config", "--local", "--list"))

    def test_worktree_create_uses_task_from_selected_branch(self) -> None:
        repo = self.make_repo(make_plan())
        branch = "execplan/integration/demo-plan"
        git(repo, "checkout", "-b", branch)
        revised = make_plan()
        revised["tasks"][0]["id"] = "revised-task"
        plan_path = repo / "brain/plans/demo-plan/plan.json"
        plan_path.write_text(json.dumps(revised), encoding="utf-8")
        git(repo, "add", str(plan_path))
        git(repo, "commit", "-m", "Revise task on integration branch")
        git(repo, "checkout", "main")
        rc, created, err = self.run_cli(
            repo, "--plan", "brain/plans/demo-plan", "--branch", branch, "worktree", "create", "revised-task"
        )
        self.assertEqual(rc, 0, (created, err))
        self.assertEqual(created["task_id"], "revised-task")

    def test_unused_legacy_symlink_does_not_block_explicit_worker_root(self) -> None:
        repo = self.make_repo(make_plan()).resolve()
        baseline = git(repo, "rev-parse", "HEAD")
        foreign = repo.parent / "foreign"
        foreign.mkdir()
        repo.with_name("repo.worktrees").symlink_to(foreign, target_is_directory=True)
        container = repo.parent / "allowed"
        rc, listed, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, (listed, err))
        rc, created, err = self.run_cli(
            repo, *start_execution_args(baseline), "--worktree-root", str(container)
        )
        self.assertEqual(rc, 0, (created, err))
        rc, listed, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, (listed, err))
        self.assertEqual(listed["active_worktrees"][0]["path"], created["path"])
        self.assertEqual(list(foreign.iterdir()), [])

    def test_worker_root_changed_during_path_preflight_prevents_partial_start(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        foreign = repo.parent.resolve() / "foreign"
        key = "execplan.demo-plan.worktreeRoot"
        module = self.load_implementation("execplan_implement_root_changed_at_preflight")
        read_root = module._configured_worktree_root
        injected = False

        def change_after_root_selection(*args, **kwargs):
            nonlocal injected
            result = read_root(*args, **kwargs)
            if not injected:
                injected = True
                git(repo, "config", "--local", "--add", key, str(foreign))
            return result

        diagnostic = io.StringIO()
        original_cwd = Path.cwd()
        try:
            os.chdir(repo)
            with contextlib.redirect_stderr(diagnostic), mock.patch.object(
                module, "_configured_worktree_root", change_after_root_selection,
            ), mock.patch.object(module, "_require_host_write", wraps=module._require_host_write) as probes:
                rc = module.main(start_execution_args(baseline))
        finally:
            os.chdir(original_cwd)
        self.assertEqual(rc, 2, diagnostic.getvalue())
        self.assertTrue(injected)
        self.assertEqual(git(repo, "branch", "--show-current"), "main")
        self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")
        self.assertNotIn(str(foreign), str(probes.call_args_list))
        self.assertIn("refresh frontier", diagnostic.getvalue())
        self.assertEqual(git(repo, "config", "--local", "--get-all", key), str(foreign))

    def test_concurrent_worker_root_record_is_rejected_before_worker_creation(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        container = repo.parent.resolve() / "allowed"
        foreign = repo.parent.resolve() / "foreign"
        module = self.load_implementation("execplan_implement_concurrent_worker_root")
        root_key = "execplan.demo-plan.worktreeRoot"
        argv = [*start_execution_args(baseline), "--worktree-root", str(container)]
        publisher = module._publish_local_config

        def inject_before_publish(cwd, expected, additions, validate):
            git(cwd, "config", "--local", "--add", root_key, str(foreign))
            return publisher(cwd, expected, additions, validate)

        diagnostic = io.StringIO()
        original_cwd = Path.cwd()
        try:
            os.chdir(repo)
            with contextlib.redirect_stderr(diagnostic), mock.patch.object(
                module, "_publish_local_config", inject_before_publish,
            ):
                rc = module.main(argv)
        finally:
            os.chdir(original_cwd)
        self.assertEqual(rc, 2)
        self.assertIn(root_key, diagnostic.getvalue())
        for detail in (str(container), str(foreign), "frontier", "--start-execution",
                       "only if the recorded location is authorized", "reconcile with the other writer"):
            self.assertIn(detail, diagnostic.getvalue())
        self.assertFalse(container.exists())
        self.assertEqual(git(repo, "config", "--local", "--get-all", root_key).splitlines(),
                         [str(foreign)])
        args = ("--plan", "brain/plans/demo-plan")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["worktree_root"], str(foreign))
        rc, result, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                       "--worktree-root", str(container))
        self.assertEqual(rc, 2, (result, err))
        for detail in (str(container), str(foreign), "frontier",
                       "only if the recorded location is authorized", "reconcile with the other writer"):
            self.assertIn(detail, err)
        self.assertFalse(container.exists())
        self.assertFalse(foreign.exists())
        rc, created, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, (created, err))
        self.assertTrue(Path(created["path"]).is_relative_to(foreign))

    def test_duplicate_published_worker_roots_recover_without_rewriting_config(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        container = repo.parent.resolve() / "allowed"
        foreign = repo.parent.resolve() / "foreign"
        key = "execplan.demo-plan.worktreeRoot"
        module = self.load_implementation("execplan_implement_append_after_worker_root")
        publisher = module._publish_local_config

        def append_after_publish(cwd, expected, additions, validate):
            publisher(cwd, expected, additions, validate)
            git(cwd, "config", "--local", "--add", key, str(foreign))

        output, diagnostic = io.StringIO(), io.StringIO()
        original_cwd = Path.cwd()
        try:
            os.chdir(repo)
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(diagnostic), mock.patch.object(
                module, "_publish_local_config", append_after_publish,
            ):
                rc = module.main([*start_execution_args(baseline), "--worktree-root", str(container)])
        finally:
            os.chdir(original_cwd)
        self.assertEqual(rc, 0, diagnostic.getvalue())
        created = json.loads(output.getvalue())
        args = ("--plan", "brain/plans/demo-plan")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["worktree_root"], str(container))
        self.assertEqual(frontier["active_worktrees"][0]["path"], created["path"])
        rc, reused, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                       "--worktree-root", str(container))
        self.assertEqual(rc, 0, (reused, err))
        self.assertEqual(reused["status"], "reused_worktree")
        self.assertEqual(reused["path"], created["path"])

        # Older versions did not record publication evidence. Registered checkout
        # evidence can disambiguate the root, and cleanup preserves that evidence.
        git(repo, "config", "--local", "--unset", "execplan.demo-plan.publishedWorktreeRoot")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["worktree_root"], str(container))
        rc, cleaned, err = self.run_cli(repo, *args, "worktree", "cleanup")
        self.assertEqual(rc, 0, (cleaned, err))
        self.assertFalse(Path(created["path"]).exists())
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["worktree_root"], str(container))
        self.assertEqual(frontier["active_worktrees"], [])
        self.assertEqual(git(repo, "config", "--local", "--get-all", key).splitlines(),
                         [str(container), str(foreign)])

    def test_duplicate_worker_roots_without_checkout_or_publication_evidence_remain_ambiguous(self) -> None:
        repo = self.make_repo(make_plan())
        key = "execplan.demo-plan.worktreeRoot"
        values = [str(repo.parent.resolve() / name) for name in ("first", "second")]
        for value in values:
            git(repo, "config", "--local", "--add", key, value)
        args = ("--plan", "brain/plans/demo-plan")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 2, (frontier, err))
        self.assertIn("without unique checkout evidence", err)
        self.assertIn(f"git config --local --get-all {key}", err)
        self.assertEqual(git(repo, "config", "--local", "--get-all", key).splitlines(), values)

    def test_frontier_reads_root_and_publication_from_one_config_snapshot(self) -> None:
        repo = self.make_repo(make_plan())
        module = self.load_implementation("execplan_implement_root_snapshot")
        key = "execplan.demo-plan.worktreeRoot"
        pin = "execplan.demo-plan.publishedWorktreeRoot"
        root_name = os.fsdecode(b"first line\nsecond line-\xff") if os.name == "posix" else "first line\nsecond line"
        root = repo.parent.resolve() / root_name
        git(repo, "config", "--local", "execplan.Demo-plan.worktreeRoot", str(repo.resolve()))
        run_git = module._git
        published = False

        def publish_after_first_root_read(args, **kwargs):
            nonlocal published
            proc = run_git(args, **kwargs)
            if (not published and args[:3] == ["config", "--local", "--null"]
                    and "worktreeroot" in args[-1].lower()):
                published = True
                module._publish_local_config(repo, {key: [], pin: []}, [(key, str(root)), (pin, str(root))], None)
            return proc

        output, diagnostic = io.StringIO(), io.StringIO()
        original_cwd = Path.cwd()
        args = ("--plan", "brain/plans/demo-plan", "frontier")
        try:
            os.chdir(repo)
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(diagnostic), mock.patch.object(
                module, "_git", publish_after_first_root_read,
            ):
                rc = module.main(list(args))
        finally:
            os.chdir(original_cwd)
        self.assertTrue(published)
        self.assertEqual(rc, 0, diagnostic.getvalue())
        self.assertEqual(json.loads(output.getvalue())["worktree_root"], str(repo.resolve().with_name("repo.worktrees")))
        rc, frontier, err = self.run_cli(repo, *args)
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["worktree_root"], str(root))

    def test_conflicting_publication_records_name_both_config_keys(self) -> None:
        repo = self.make_repo(make_plan())
        key = "execplan.demo-plan.worktreeRoot"
        pin = "execplan.demo-plan.publishedWorktreeRoot"
        for name in ("allowed", "foreign"):
            git(repo, "config", "--local", "--add", pin, str(repo.parent.resolve() / name))
        rc, frontier, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 2, (frontier, err))
        self.assertIn(f"git config --local --get-all {key}", err)
        self.assertIn(f"git config --local --get-all {pin}", err)

    def test_overwritten_worker_root_blocks_frontier_creation_and_cleanup(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        container = repo.parent.resolve() / "allowed"
        foreign = repo.parent.resolve() / "foreign"
        key = "execplan.demo-plan.worktreeRoot"
        rc, created, err = self.run_cli(
            repo, *start_execution_args(baseline), "--worktree-root", str(container)
        )
        self.assertEqual(rc, 0, (created, err))
        args = ("--plan", "brain/plans/demo-plan")
        registered_before = git(repo, "worktree", "list", "--porcelain")
        for replacement in (foreign, repo.resolve() / "foreign"):
            git(repo, "config", "--local", key, str(replacement))
            for command in (("frontier",), ("worktree", "create", "t1"), ("worktree", "cleanup", "--force")):
                with self.subTest(command=command, replacement=replacement):
                    rc, report, err = self.run_cli(repo, *args, *command)
                    self.assertEqual(rc, 2, (report, err))
                    self.assertIn(created["path"], err)
                    self.assertIn(str(replacement), err)
                    self.assertIn(str(container), err)
                    self.assertIn("retry frontier", err)
                    self.assertEqual(git(repo, "worktree", "list", "--porcelain"), registered_before)
        git(repo, "config", "--local", key, str(container))
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        self.assertEqual(frontier["active_worktrees"][0]["path"], created["path"])

    def test_markerless_worker_root_checks_registration_and_adopts_pin_before_cleanup(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        container = repo.parent.resolve() / "allowed"
        foreign = repo.resolve() / "foreign"
        key = "execplan.demo-plan.worktreeRoot"
        pin = "execplan.demo-plan.publishedWorktreeRoot"
        rc, created, err = self.run_cli(
            repo, *start_execution_args(baseline), "--worktree-root", str(container)
        )
        self.assertEqual(rc, 0, (created, err))
        git(repo, "config", "--local", "--unset", pin)
        args = ("--plan", "brain/plans/demo-plan")
        for change in ("invalid", "missing"):
            with self.subTest(change=change):
                if change == "invalid":
                    git(repo, "config", "--local", key, str(foreign))
                else:
                    git(repo, "config", "--local", "--unset-all", key)
                rc, frontier, err = self.run_cli(repo, *args, "frontier")
                self.assertEqual(rc, 2, (frontier, err))
                self.assertIn(created["path"], err)
                expected = foreign if change == "invalid" else repo.resolve().with_name("repo.worktrees")
                self.assertIn(f"expected {expected}", err)
        git(repo, "config", "--local", key, str(container))
        rc, report, err = self.run_cli(repo, *args, "worktree", "cleanup")
        self.assertEqual(rc, 0, (report, err))
        self.assertFalse(Path(created["path"]).exists())
        self.assertIn("execplan.demo-plan.publishedworktreeroot=", git(repo, "config", "--local", "--list"))
        git(repo, "config", "--local", key, str(repo.parent.resolve() / "another-root"))
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 2, (frontier, err))
        self.assertIn(str(container), err)

    def test_legacy_only_worker_cleanup_does_not_adopt_unproven_root(self) -> None:
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        rc, created, err = self.run_cli(repo, *start_execution_args(baseline))
        self.assertEqual(rc, 0, (created, err))
        key = "execplan.demo-plan.worktreeRoot"
        container = repo.parent.resolve() / "unproven"
        git(repo, "config", "--local", key, str(container))
        args = ("--plan", "brain/plans/demo-plan")
        rc, report, err = self.run_cli(repo, *args, "worktree", "cleanup")
        self.assertEqual(rc, 0, (report, err))
        self.assertEqual(report["removed_worktrees"], [created["path"]])
        self.assertNotIn("publishedworktreeroot", git(repo, "config", "--local", "--list"))

    def test_published_worker_root_remains_pinned_after_last_worker_removed(self) -> None:
        for config_change in ("overwrite", "unset"):
            with self.subTest(config_change=config_change):
                repo = self.make_repo(make_plan())
                baseline = git(repo, "rev-parse", "HEAD")
                container = repo.parent.resolve() / "allowed"
                foreign = repo.parent.resolve() / "foreign"
                key = "execplan.demo-plan.worktreeRoot"
                rc, created, err = self.run_cli(
                    repo, *start_execution_args(baseline), "--worktree-root", str(container)
                )
                self.assertEqual(rc, 0, (created, err))
                args = ("--plan", "brain/plans/demo-plan")
                rc, cleaned, err = self.run_cli(repo, *args, "worktree", "cleanup")
                self.assertEqual(rc, 0, (cleaned, err))
                self.assertFalse(Path(created["path"]).exists())
                if config_change == "overwrite":
                    git(repo, "config", "--local", key, str(foreign))
                else:
                    git(repo, "config", "--local", "--unset-all", key)
                before = git(repo, "config", "--local", "--list")
                registrations = git(repo, "worktree", "list", "--porcelain")
                for command in (("frontier",), ("worktree", "create", "t1")):
                    with self.subTest(command=command):
                        rc, report, err = self.run_cli(repo, *args, *command)
                        self.assertEqual(rc, 2, (report, err))
                        self.assertIn(str(container), err)
                        self.assertIn("retry frontier", err)
                        self.assertEqual(git(repo, "config", "--local", "--list"), before)
                        self.assertEqual(git(repo, "worktree", "list", "--porcelain"), registrations)
                git(repo, "config", "--local", "--add", key, str(container))
                rc, frontier, err = self.run_cli(repo, *args, "frontier")
                self.assertEqual(rc, 0, (frontier, err))
                self.assertEqual(frontier["worktree_root"], str(container))

    def test_worker_root_reports_symlink_loop_resolution_error(self) -> None:
        repo = self.make_repo(make_plan()).resolve()
        baseline = git(repo, "rev-parse", "HEAD")
        loop = repo.with_name("loop")
        loop.symlink_to(loop)
        module = self.load_implementation("execplan_implement_loop_root")
        resolve = Path.resolve

        def resolve_with_older_python(path, *args, **kwargs):
            if path == loop:
                raise RuntimeError("Symlink loop")
            return resolve(path, *args, **kwargs)

        diagnostic = io.StringIO()
        original_cwd = Path.cwd()
        try:
            os.chdir(repo)
            with contextlib.redirect_stderr(diagnostic), mock.patch.object(Path, "resolve", resolve_with_older_python):
                rc = module.main([*start_execution_args(baseline), "--worktree-root", str(loop)])
        finally:
            os.chdir(original_cwd)
        self.assertEqual(rc, 2)
        self.assertIn("choose a canonical path without symlinks", diagnostic.getvalue())
        self.assertEqual(git(repo, "branch", "--show-current"), "main")

    def test_aligned_worker_reuse_does_not_require_shared_registration_or_ref_writes(self) -> None:
        self.require_ordinary_permissions()
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan", "--mode", "no-commit", "worktree", "create", "t1")
        baseline = git(repo, "rev-parse", "HEAD")
        rc, created, err = self.run_cli(repo, *args, "--start-execution", baseline)
        self.assertEqual(rc, 0, (created, err))
        log = repo / ".git/logs/refs/heads/execplan/tasks/demo-plan/t1"
        refs = repo / ".git/refs/heads/execplan/tasks/demo-plan"
        registrations = repo / ".git/worktrees"
        registrations.chmod(0o500)
        log.chmod(0o444)
        refs.chmod(0o500)
        try:
            for reset_flags in ((), ("--reset",)):
                with self.subTest(reset_flags=reset_flags):
                    rc, reused, err = self.run_cli(repo, *args, *reset_flags)
                    self.assertEqual(rc, 0, (reused, err))
                    self.assertEqual(reused["status"], "reused_worktree")
        finally:
            registrations.chmod(0o700)
            log.chmod(0o644)
            refs.chmod(0o700)

    def test_physical_worker_root_aliases_are_rejected(self) -> None:
        repo = self.make_repo(make_plan()).resolve()
        repo_alias = repo.with_name(repo.name.upper())
        if not repo_alias.exists() or not repo_alias.samefile(repo):
            self.skipTest("fixture filesystem has case-sensitive paths")
        baseline = git(repo, "rev-parse", "HEAD")
        detached = repo.with_name("detached")
        git(repo, "worktree", "add", "--detach", str(detached))
        for root, diagnostic in (
            (repo_alias, "outside the repository"),
            (repo_alias / ".git" / "nested", "outside the repository"),
            (detached.with_name("DETACHED") / "nested", "overlaps a registered worktree"),
        ):
            with self.subTest(root=root):
                rc, result, err = self.run_cli(
                    repo, *start_execution_args(baseline), "--worktree-root", str(root)
                )
                self.assertEqual(rc, 2, (result, err))
                self.assertIn(diagnostic, err)
                self.assertEqual(git(repo, "branch", "--show-current"), "main")
                self.assertEqual(git(repo, "branch", "--list", "execplan/*"), "")

    def handback_and_merge(self, repo: Path, task_id: str, *args: str) -> None:
        for command in ("handback", "merge"):
            rc, payload, err = self.run_cli(repo, *args, command, task_id)
            self.assertEqual(rc, 0, (command, task_id, payload, err))

    def make_range_repo(self) -> tuple[Path, str, str, str]:
        repo = self.make_repo(make_plan())
        base = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-b", "execplan/integration/demo-plan")
        (repo / "unrelated.txt").write_text("B unrelated work\n", encoding="utf-8")
        git(repo, "add", "unrelated.txt")
        git(repo, "commit", "-m", "B unrelated work")
        git(repo, "checkout", "main")
        git(repo, "merge", "--ff-only", "execplan/integration/demo-plan")
        (repo / "plan-tip.txt").write_text("C plan tip\n", encoding="utf-8")
        git(repo, "add", "plan-tip.txt")
        git(repo, "commit", "-m", "C plan tip")
        head = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "execplan/integration/demo-plan")
        git(repo, "merge", "--ff-only", head)
        git(repo, "config", "branch.execplan/integration/demo-plan.execplanForkPoint", base)
        git(repo, "checkout", "main")
        (repo / "main-only.txt").write_text("main advances after C\n", encoding="utf-8")
        git(repo, "add", "main-only.txt")
        git(repo, "commit", "-m", "main later tip")
        return repo, base, head, git(repo, "rev-parse", "HEAD")

    def make_correction_repo(self, check_code="print('original check')", timeout=10, *, scope=None, destination="legacy"):
        plan = make_plan(with_ci=True)
        if scope is not None:
            plan["tasks"][0]["write_scope"] = scope
        plan["tasks"][0]["required_checks"][0].update(
            cmd=[sys.executable, "-c", check_code], timeout_seconds=timeout
        )
        repo = self.make_repo(plan)
        git(repo, "config", "core.hooksPath", os.devnull)
        args = ("--plan", "brain/plans/demo-plan", "--branch", "integration")
        initial = git(repo, "rev-parse", "HEAD")
        legacy = repo.resolve().with_name("repo.worktrees")
        custom = repo.parent.resolve() / "custom"
        home = repo.parent.resolve() / "desktop-home"
        desktop = home / ".codex/worktrees"
        root_args = {"custom": ("--worktree-root", str(custom)), "desktop": ("--desktop-worktrees",)}
        env = desktop_home_env(home) if destination == "desktop" else None
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                         "--start-execution", initial, *root_args.get(destination, ()), env=env)
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"])
        (worker / "src/a.py").write_text("v = 1\n")
        git(worker, "commit", "-am", "implement")
        self.handback_and_merge(repo, "t1", *args)
        base = git(repo, "rev-parse", "HEAD")
        root = {"legacy": legacy, "custom": custom, "desktop": desktop, "outside": repo.parent.resolve()}[destination]
        correction = root / "correction"
        git(repo, "worktree", "add", "-b", "correction", str(correction), base)
        return repo, args, base, correction

    def test_verify_correction_requires_selected_physical_root(self):
        for destination in ("outside", "custom", "desktop"):
            with self.subTest(destination=destination):
                with mock.patch.object(self, "run_cli", wraps=self.run_cli) as cli:
                    repo, args, base, correction = self.make_correction_repo(destination=destination)
                if destination == "desktop":
                    desktop_env = cli.call_args_list[0].kwargs["env"]
                    self.assertEqual(desktop_env["HOME"], str(repo.parent.resolve() / "desktop-home"))
                    self.assertEqual(desktop_env["USERPROFILE"], desktop_env["HOME"])
                output = correction / "src/a.py"
                output.write_text("v = 2\n")
                rc, report, err = self.run_cli(repo, *args, *dirty_correction_args(base, correction))
                self.assertEqual(rc, 1 if destination == "outside" else 0, (report, err))
                self.assertEqual(report["status"], "invalid_correction_worktree" if destination == "outside" else "verified")
                if destination == "custom":
                    escape = correction.parent / "escape"
                    escape.symlink_to(repo.parent.resolve(), target_is_directory=True)
                    rc, report, err = self.run_cli(
                        repo, *args, *dirty_correction_args(base, escape / "custom" / "correction")
                    )
                    self.assertEqual(rc, 1, (report, err))
                    self.assertEqual(report["status"], "invalid_correction_worktree")

    def test_verify_correction_rejects_renamed_worker_in_reserved_slot(self):
        repo, args, base, _ = self.make_correction_repo(destination="custom")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, (frontier, err))
        worker = Path(frontier["active_worktrees"][0]["path"])
        git(worker, "checkout", "-b", "correction-alias", base)
        (worker / "src/a.py").write_text("v = 2\n")
        rc, report, err = self.run_cli(repo, *args, *dirty_correction_args(base, worker))
        self.assertEqual(rc, 1, (report, err))
        self.assertEqual(report["status"], "invalid_correction_worktree")

    def test_verify_milestone_rejects_tree_object_before_writing_receipt(self):
        repo, args, base, _ = self.make_correction_repo()
        tree = git(repo, "rev-parse", "HEAD^{tree}")
        record = json.dumps(dict(id="ci-linux", outcome="pass", tested_sha=tree, ref="fixture"))
        rc, report, err = self.run_cli(repo, *args, "verify-milestone", "m1", "--record-json", record)
        self.assertEqual(rc, 1, (report, err))
        self.assertEqual(report["status"], "invalid_record")
        self.assertEqual(git(repo, "rev-parse", "HEAD"), base)
        self.assertFalse((repo / "brain/plans/demo-plan/receipts/milestones/m1.json").exists())

    def test_verify_correction_requires_output_in_active_tree(self):
        repo, args, base, correction = self.make_correction_repo(scope=["src/**"])
        output = correction / "src/a.py"
        output.unlink()
        output.mkdir()
        call = dirty_correction_args(base, correction)
        report = self.assert_rejected(repo, "missing_outputs", *args, *call)
        self.assertEqual(report["checks"], [])

        (output / "unused.ignored").write_text("ignored")
        report = self.assert_rejected(repo, "missing_outputs", *args, *call)

        (output / "result.txt").write_text("result")
        rc, report, err = self.run_cli(repo, *args, *call)
        self.assertEqual(rc, 0, (report, err))
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["checks"][0]["outcome"], "pass")

    def test_verify_correction_rejects_hidden_integration_index_flags(self):
        repo, args, base, correction = self.make_correction_repo()
        (correction / "src/a.py").write_text("v = 2\n")
        call = dirty_correction_args(base, correction)
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                git(repo, "update-index", f"--{flag}", ".gitignore")
                (repo / ".gitignore").write_text("invisible change\n")
                self.assertEqual(git(repo, "status", "--porcelain"), "")
                report = self.assert_rejected(repo, "unsupported_index_flags", *args, *call)
                self.assertEqual(report["checks"], [])
                (repo / ".gitignore").write_text("*.ignored\n")
                git(repo, "update-index", f"--no-{flag}", ".gitignore")

    @unittest.skipIf(os.name == "nt", "POSIX checkout modes")
    def test_verify_correction_rejects_hidden_integration_mode_change(self):
        repo, args, base, correction = self.make_correction_repo()
        (correction / "src/a.py").write_text("v = 2\n")
        git(repo, "config", "core.fileMode", "false")
        (repo / ".gitignore").chmod(0o755)
        self.assertEqual(git(repo, "status", "--porcelain"), "")
        report = self.assert_rejected(repo, "integration_changed", *args, *dirty_correction_args(base, correction))
        self.assertEqual(report["changed_paths"], [".gitignore"])
        self.assertEqual(report["checks"], [])

    def test_verify_milestone_incomplete_replacement_without_approval(self):
        for null in (False, True):
            with self.subTest(null=null):
                plan = make_plan(with_replacement=True)
                promotion = plan["replacement"]["promotion"]
                if null:
                    promotion["approval_check_id"] = None
                else:
                    del promotion["approval_check_id"]
                repo = self.make_repo(plan)
                args = ("--plan", "brain/plans/demo-plan")
                for tid, rel in (("t1-cand", "src/cand.py"), ("t2-cmp", "tests/cmp.py")):
                    rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", tid)
                    self.assertEqual(rc, 0, err)
                    root = Path(worktree["path"])
                    output = root / rel
                    output.parent.mkdir(exist_ok=True)
                    output.write_text("ok = True\n")
                    git(root, "add", rel)
                    git(root, "commit", "-m", tid)
                    self.handback_and_merge(repo, tid, *args)
                self.assertEqual(self.run_cli(repo, *args, "verify-milestone", "m1")[0], 0)
                rc, report, err = self.run_cli(repo, *args, "verify-milestone", "m2")
                self.assertEqual(rc, 1, err)
                self.assertEqual(report["status"], "incomplete_tasks")

    def test_frontier_validates_local_exit_and_accepts_null_external_summary(self):
        repo, args, base, _ = self.make_correction_repo()
        record = json.dumps(dict(id="ci-linux", outcome="fail", tested_sha=base, ref="fixture"))
        self.assertEqual(self.run_cli(repo, *args, "verify-milestone", "m1",
                                      "--record-json", record)[0], 1)
        receipt = repo / "brain/plans/demo-plan/receipts/milestones/m1.json"
        data = json.loads(receipt.read_text())
        data["checks"][1]["summary"] = None
        receipt.write_text(json.dumps(data))
        git(repo, "commit", "-am", "absent external summary")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["milestones_failed"], [
            {"milestone_id": "m1", "tested_sha": base, "failed_checks": ["ci-linux"]}
        ])

        data["checks"][0]["outcome"] = "fail"
        data["failed_checks"].insert(0, "m1-unit")
        receipt.write_text(json.dumps(data))
        git(repo, "commit", "-am", "contradict local exit")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["milestones_failed"], [])
        self.assertTrue(any("local check failure contradicts exit evidence" in msg
                            for msg in frontier["blockers"]))

    @unittest.skipIf(os.name == "nt", "requires checkout symlink support")
    def test_verify_correction_requires_committed_symlink_materialization(self):
        for disabled in ("correction", "integration", None):
            with self.subTest(disabled=disabled):
                repo, args, base, correction = self.make_correction_repo()
                content = correction / "src/sub/content"
                content.parent.mkdir()
                content.write_text("payload")
                link = content.with_name("alias")
                link.symlink_to("content")
                git(correction, "add", "src/sub")
                git(correction, "commit", "-m", "in-scope link")
                target = git(correction, "rev-parse", "HEAD")
                git(repo, "config", "extensions.worktreeConfig", "true")
                if disabled == "correction":
                    self.checkout_link_as_file(correction, link, "content")
                elif disabled == "integration":
                    git(repo, "config", "--worktree", "core.symlinks", "false")
                    self.assertTrue(link.is_symlink())
                self.assertEqual(git(correction, "status", "--porcelain"), "")
                rc, report, err = self.run_cli(repo, *args, *committed_correction_args(base, target, correction))
                if disabled is None:
                    self.assertEqual(rc, 0, (report, err))
                    self.assertEqual(report["status"], "verified")
                    self.assertEqual(link.read_text(), "payload")
                else:
                    self.assertEqual(rc, 1, (report, err))
                    self.assertEqual(report["status"], "unsupported_symlink_materialization")
                    self.assertEqual(report["checks"], [])
                    self.assertEqual(report["paths"], ["src/sub/alias"])

    def checkout_link_as_file(self, correction, link, expected):
        git(correction, "config", "--worktree", "core.symlinks", "false")
        link.unlink()
        git(correction, "checkout-index", "-f", "--", link.relative_to(correction).as_posix())
        self.assertFalse(link.is_symlink())
        self.assertEqual(link.read_text(), expected)

    def make_affected_correction_link(self, case):
        repo, args, _, correction = self.make_correction_repo(scope=["src/**"])
        if case == "placeholder":
            (repo / "src/alias").symlink_to("new")
            git(repo, "add", "src/alias")
            git(repo, "commit", "-m", "track dangling alias")
        elif case == "deletion":
            (repo / "src/shadow").write_text("formerly tracked")
            git(repo, "add", "src/shadow")
            git(repo, "commit", "-m", "track target before deletion")
        base = git(repo, "rev-parse", "HEAD")
        git(correction, "merge", "--ff-only", base)
        link = correction / "src/alias"
        if case == "placeholder":
            (correction / "src/new").write_text("tracked target")
            git(correction, "add", "src/new")
        elif case == "deletion":
            git(correction, "rm", "src/shadow")
            link.symlink_to("shadow")
            git(correction, "add", "src/alias")
        else:
            (repo / "src/shadow.ignored").write_text("ignored integration content")
            link.symlink_to("shadow.ignored")
            git(correction, "add", "src/alias")
        git(correction, "commit", "-m", "correction")
        target = git(correction, "rev-parse", "HEAD")
        if case == "placeholder":
            git(repo, "config", "extensions.worktreeConfig", "true")
            self.checkout_link_as_file(correction, link, "new")
        self.assertEqual(git(repo, "status", "--porcelain"), "")
        self.assertEqual(git(correction, "status", "--porcelain"), "")
        return repo, args, base, correction, target

    @unittest.skipIf(os.name == "nt", "requires checkout symlink support")
    def test_verify_correction_checks_affected_links_in_both_checkouts(self):
        for case in ("placeholder", "ignored", "deletion"):
            with self.subTest(case=case):
                repo, args, base, correction, target = self.make_affected_correction_link(case)
                rc, report, err = self.run_cli(repo, *args, *committed_correction_args(base, target, correction))
                self.assertEqual(rc, 0 if case == "deletion" else 1, (report, err))
                if case == "placeholder":
                    self.assertEqual(report["status"], "unsupported_symlink_materialization")
                    self.assertEqual(report["paths"], ["src/alias"])
                elif case == "ignored":
                    self.assertEqual(report["status"], "symlink_violation")
                    self.assertTrue(any("shadow.ignored" in text for text in report["violations"]))
                else:
                    self.assertEqual(report["status"], "verified")
                    self.assertEqual(report["checks"][0]["outcome"], "pass")
                if case != "deletion":
                    self.assertEqual(report["checks"], [])

    def make_verified_milestone(self):
        repo, args, base, _ = self.make_correction_repo()
        records = []
        for check_id in ("ci-linux", "owner-approval"):
            records.extend(("--record-json", json.dumps(dict(id=check_id, outcome="pass",
                                                              tested_sha=base, ref="fixture"))))
        self.assertEqual(self.run_cli(repo, *args, "verify-milestone", "m1", *records)[0], 0)
        receipt = repo / "brain/plans/demo-plan/receipts/milestones/m1.json"
        return repo, args, base, receipt

    def test_milestone_met_receipt_requires_pass_log_and_commit_object(self):
        repo, args, base, receipt = self.make_verified_milestone()
        original = receipt.read_bytes()
        git(repo, "tag", "-a", "tested-alias", "-m", "tag pointing to tested commit", base)
        tag = git(repo, "rev-parse", "refs/tags/tested-alias")
        self.assertNotEqual(tag, base)
        self.assertEqual(git(repo, "cat-file", "-t", tag), "tag")

        for label in ("missing-log", "nonnull-log", "tag", "valid"):
            with self.subTest(label=label):
                data = json.loads(original)
                if label == "missing-log":
                    del data["checks"][0]["log_path"]
                elif label == "nonnull-log":
                    data["checks"][0]["log_path"] = "/off-repo/failed-check.log"
                elif label == "tag":
                    data["tested_sha"] = tag
                receipt.write_text(json.dumps(data))
                git(repo, "commit", "-am", label)
                rc, frontier, err = self.run_cli(repo, *args, "--mode", "read-only", "frontier")
                self.assertEqual(rc, 0, err)
                self.assertEqual(frontier["closeout_ready"], label == "valid", frontier)
                rc, report, err = self.run_cli(repo, *args, "--mode", "read-only", "closeout")
                self.assertEqual(rc, 0 if label == "valid" else 1, (report, err))
                if label != "valid":
                    blocker = "tested_sha" if label == "tag" else "passing local check"
                    self.assertTrue(any(blocker in msg for msg in frontier["blockers"]))
                    self.assertEqual(report["status"], "closeout_blocked")

    def test_frontier_rejects_met_receipt_without_recorded_at(self):
        repo, args, _, receipt = self.make_verified_milestone()
        data = json.loads(receipt.read_text())
        del data["recorded_at"]
        receipt.write_text(json.dumps(data))
        git(repo, "commit", "-am", "remove timestamp")
        rc, result, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertFalse(result["closeout_ready"])
        self.assertTrue(any("recorded_at" in msg for msg in result["blockers"]))

    @unittest.skipIf(os.name == "nt", "POSIX checkout modes")
    def test_verify_correction_detects_mode_change_when_git_ignores_it(self):
        code = ("from pathlib import Path; p = Path('.gitignore'); "
                "p.chmod(0o755) if Path('src/a.py').read_text().startswith('v = 2') else None")
        repo, args, base, correction = self.make_correction_repo(code)
        git(repo, "config", "core.fileMode", "false")
        (correction / "src/a.py").write_text("v = 2\n")
        call = dirty_correction_args(base, correction)
        result = self.assert_rejected(repo, "scope_violation", *args, *call)
        self.assertEqual(result["checks"][0]["outcome"], "pass")
        self.assertEqual(stat.S_IMODE((correction / ".gitignore").stat().st_mode), 0o755)
        self.assertEqual(git(correction, "status", "--porcelain"), "M src/a.py")
        result = self.assert_rejected(repo, "scope_violation", *args, *call)
        self.assertIn(".gitignore", result["unauthorized_paths"])

    def make_equivalent_receipt_history(self):
        repo, args, base, _ = self.make_correction_repo()
        git(repo, "checkout", "-b", "receipt-source")
        git(repo, "commit", "--allow-empty", "-m", "source branch marker")
        tested = git(repo, "rev-parse", "HEAD")
        source_args = (*args[:-1], "receipt-source")

        def record(cid, outcome):
            return json.dumps(dict(id=cid, outcome=outcome, tested_sha=tested, ref="fixture"))

        rc, report, err = self.run_cli(repo, *source_args, "verify-milestone", "m1",
                                       "--record-json", record("ci-linux", "fail"))
        self.assertEqual(rc, 1, (report, err))
        self.assertEqual(report["pending_checks"], ["owner-approval"])
        open_commit = git(repo, "rev-parse", "HEAD")
        rc, report, err = self.run_cli(repo, *source_args, "verify-milestone", "m1",
                                       "--record-json", record("ci-linux", "pass"),
                                       "--record-json", record("owner-approval", "pass"))
        self.assertEqual(rc, 0, (report, err))
        self.assertEqual(report["status"], "met")
        completed_commit = git(repo, "rev-parse", "HEAD")

        git(repo, "checkout", "integration")
        self.assertEqual(git(repo, "rev-parse", "HEAD"), base)
        git(repo, "commit", "--allow-empty", "-m", "independent integration marker")
        self.assertEqual(git(repo, "rev-parse", "HEAD^{tree}"), git(repo, "rev-parse", tested + "^{tree}"))
        self.assertEqual(subprocess.run(["git", "merge-base", "--is-ancestor", tested, "HEAD"],
                                        cwd=repo).returncode, 1)
        git(repo, "cherry-pick", open_commit)
        return repo, args, tested, completed_commit

    def test_frontier_reports_cherry_picked_open_evidence_without_relaxing_closeout(self):
        repo, args, tested, completed_commit = self.make_equivalent_receipt_history()
        rc, report, err = self.run_cli(repo, *args, "--mode", "read-only", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(report["milestones_failed"], [
            {"milestone_id": "m1", "tested_sha": tested, "failed_checks": ["ci-linux"]}
        ])
        self.assertEqual(report["milestones_pending_external"], [
            {"milestone_id": "m1", "pending_checks": ["owner-approval"]}
        ])
        self.assertFalse(report["closeout_ready"])

        git(repo, "cherry-pick", completed_commit)
        rc, report, err = self.run_cli(repo, *args, "--mode", "read-only", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertFalse(report["closeout_ready"])
        self.assertIn("m1", report["milestone_ready"])
        self.assertTrue(any("is not an ancestor of HEAD" in blocker for blocker in report["blockers"]))

    def make_tagged_task_receipt(self, field):
        repo, args, _, correction = self.make_correction_repo()
        path = repo / "brain/plans/demo-plan/receipts/tasks/t1.json"
        receipt = json.loads(path.read_text())
        oid = receipt[field]
        git(repo, "tag", "-a", "task-receipt-pin", "-m", "tag pointing to a receipt commit", oid)
        tag = git(repo, "rev-parse", "refs/tags/task-receipt-pin")
        self.assertNotEqual(tag, oid)
        self.assertEqual(git(repo, "cat-file", "-t", tag), "tag")
        receipt[field] = tag
        path.write_text(json.dumps(receipt))
        git(repo, "commit", "-am", "substitute tag object for receipt pin")
        base = git(repo, "rev-parse", "HEAD")
        git(correction, "merge", "--ff-only", base)
        (correction / "src/a.py").write_text("v = 2\n")
        return repo, args, base, correction

    def test_verify_correction_requires_commit_objects_in_original_receipt(self):
        for field in ("tested_sha", "base_sha"):
            with self.subTest(field=field):
                repo, args, base, correction = self.make_tagged_task_receipt(field)
                report = self.assert_rejected(repo, "invalid_merged_task_receipt", *args, *dirty_correction_args(base, correction))
                self.assertEqual(report["checks"], [])

    def make_dirty_symlink_deletion(self):
        repo, args, _, correction = self.make_correction_repo(scope=["src/**"])
        alias = repo / "src/alias"
        alias.symlink_to("a.py")
        git(repo, "add", "src/alias")
        git(repo, "commit", "-m", "add unreferenced alias")
        base = git(repo, "rev-parse", "HEAD")
        git(correction, "merge", "--ff-only", base)
        (correction / "src/alias").unlink()
        return repo, args, base, correction

    @unittest.skipIf(os.name == "nt", "requires checkout symlink support")
    def test_verify_correction_allows_dirty_removal_of_existing_symlink(self):
        repo, args, base, correction = self.make_dirty_symlink_deletion()
        call = dirty_correction_args(base, correction)
        for staged in (False, True):
            with self.subTest(staged=staged):
                if staged:
                    git(correction, "add", "src/alias")
                rc, report, err = self.run_cli(repo, *args, *call)
                self.assertEqual(rc, 0, (report, err))
                self.assertEqual(report["changed_paths"], ["src/alias"])
                self.assertEqual(report["checks"][0]["outcome"], "pass")
                self.assertTrue((correction / "src/a.py").is_file())

        (correction / "src/alias").symlink_to("a.py")
        report = self.assert_rejected(repo, "unsupported_dirty_symlink_change", *args, *call)
        self.assertEqual(report["checks"], [])

    def test_frontier_reports_failed_and_pending_milestone_checks(self):
        repo, args, base, _ = self.make_correction_repo()
        def record(cid, outcome):
            return json.dumps(dict(id=cid, outcome=outcome, tested_sha=base, ref="fixture", summary="result"))
        rc, report, err = self.run_cli(repo, *args, "verify-milestone", "m1",
                                       "--record-json", record("ci-linux", "fail"))
        self.assertEqual(rc, 1, (report, err))
        rc, report, err = self.run_cli(repo, *args, "--mode", "read-only", "frontier")
        self.assertEqual(rc, 0, err)
        expected = [{"milestone_id": "m1", "tested_sha": base, "failed_checks": ["ci-linux"]}]
        self.assertEqual(report["milestones_failed"], expected)
        self.assertEqual(report["milestones_pending_external"],
                         [{"milestone_id": "m1", "pending_checks": ["owner-approval"]}])
        self.assertNotIn("m1", report["milestone_ready"])

        self.assertEqual(self.run_cli(repo, *args, "verify-milestone", "m1",
                                      "--record-json", record("owner-approval", "pass"))[0], 1)
        _, report, _ = self.run_cli(repo, *args, "frontier")
        self.assertEqual(report["milestones_failed"], expected)
        self.assertEqual(report["milestones_pending_external"], [])
        self.assertIn("m1", report["milestone_ready"])

        receipt = repo / "brain/plans/demo-plan/receipts/milestones/m1.json"
        data = json.loads(receipt.read_text())
        data["checks"][1]["outcome"] = "failed"
        receipt.write_text(json.dumps(data))
        git(repo, "commit", "-am", "historical spelling")
        _, report, _ = self.run_cli(repo, *args, "frontier")
        self.assertEqual(report["milestones_failed"], expected)

        rc, report, err = self.run_cli(repo, *args, "verify-milestone", "m1")
        self.assertEqual(rc, 1, (report, err))
        self.assertEqual(report["failed_checks"], ["ci-linux"])
        self.assertEqual(report["status"], "open")

        original = data.copy()
        data["failed_checks"] = []
        receipt.write_text(json.dumps(data))
        git(repo, "commit", "-am", "inconsistent summary")
        _, report, _ = self.run_cli(repo, *args, "frontier")
        self.assertEqual(report["milestones_failed"], [])
        self.assertTrue(any("failed_checks" in blocker for blocker in report["blockers"]))

        receipt.write_text(json.dumps(original))
        (repo / "src/a.py").write_text("v = 3\n")
        git(repo, "commit", "-am", "advance code")
        _, report, _ = self.run_cli(repo, *args, "frontier")
        self.assertEqual(report["milestones_failed"], [])
        self.assertEqual(report["milestones_pending_external"], [])
        self.assertIn("m1", report["milestone_ready"])

    def test_verify_correction_checks_both_dirty_layers_and_preserves_receipt(self):
        repo, args, base, correction = self.make_correction_repo(
            "from pathlib import Path; p = Path.cwd(); "
            "marker = p.parent / ('marker-' + p.name); marker.touch()"
        )
        call = ("verify-correction", "t1", "--base", base, "--worktree", str(correction))
        marker = correction.parent / "marker-correction"
        file = correction / "src/a.py"
        file.write_text("v = 2\n")
        receipt_rel = "brain/plans/demo-plan/receipts/tasks/t1.json"
        receipt = (repo / receipt_rel).read_bytes()
        ignored = correction / ".gitignore"
        ignored.write_text("violation\n")
        git(correction, "add", ".gitignore")
        ignored.write_bytes((repo / ".gitignore").read_bytes())
        rc, report, err = self.run_cli(repo, *args, "--mode", "read-only", *call)
        self.assertEqual(rc, 2, (report, err))
        self.assertIsNone(report)
        self.assertFalse(marker.exists())
        rc, report, err = self.run_cli(repo, *args, "--mode", "no-commit", *call)
        self.assertEqual(rc, 1, (report, err))
        self.assertIn(".gitignore", report["changed_paths"])
        self.assertFalse(marker.exists())

        git(correction, "restore", "--staged", ".gitignore")
        rc, report, err = self.run_cli(repo, *args, "--mode", "no-commit", *call)
        self.assertEqual(rc, 0, (report, err))
        self.assertTrue(report["dirty"])
        self.assertIsNone(report["tested_sha"])
        self.assertEqual(report["changed_paths"], ["src/a.py"])
        self.assertEqual(report["checks"][0]["id"], "t1-check")
        self.assertTrue(marker.exists())

        git(correction, "commit", "-am", "correction")
        target = git(correction, "rev-parse", "HEAD")
        rc, report, err = self.run_cli(repo, *args, *call, "--target", target)
        self.assertEqual(rc, 0, (report, err))
        self.assertFalse(report["dirty"])
        self.assertEqual(report["tested_sha"], target)
        self.assertEqual((repo / receipt_rel).read_bytes(), receipt)
        self.assertEqual((correction / receipt_rel).read_bytes(), receipt)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), base)

    def test_verify_correction_rejects_content_changed_by_check(self):
        code = ("from pathlib import Path; p = Path('src/a.py'); "
                "p.write_text('v = 3\\n') if p.read_text().startswith('v = 2') else None")
        repo, args, base, correction = self.make_correction_repo(code)
        file = correction / "src/a.py"
        file.write_text("v = 2\n")
        report = self.assert_rejected(repo, "correction_changed", *args, *dirty_correction_args(base, correction))
        self.assertEqual(file.read_text(), "v = 3\n")

    def test_verify_correction_invalid_paths_pins_and_outputs(self):
        repo, args, base, correction = self.make_correction_repo()
        file = correction / "src/a.py"
        file.write_text("v = 2\n")
        call = dirty_correction_args(base, correction)
        worker = git(repo, "worktree", "list", "--porcelain").splitlines()
        normal_root = next(row.removeprefix("worktree ") for row in worker
                           if row.startswith("worktree ") and row.endswith("/demo-plan/t1"))
        foreign = self.make_repo(make_plan()).resolve()
        for other in (repo.resolve(), correction / "src", foreign, Path(normal_root)):
            with self.subTest(other=other):
                report = self.assert_rejected(repo, "invalid_correction_worktree", *args, *dirty_correction_args(base, other))
                self.assertEqual(report["checks"], [])

        git(Path(normal_root), "branch", "-m", "renamed-normal-task")
        report = self.assert_rejected(repo, "invalid_correction_worktree", *args, *dirty_correction_args(base, normal_root))

        alias = correction.parent / "alias"
        alias.symlink_to(correction, target_is_directory=True)
        for spelling in (alias, alias / ".." / correction.name):
            report = self.assert_rejected(repo, "invalid_correction_worktree", *args, *dirty_correction_args(base, spelling))

        receipt = correction / "brain/plans/demo-plan/receipts/tasks/t1.json"
        original = receipt.read_bytes()
        receipt.write_bytes(original + b"\n")
        report = self.assert_rejected(repo, "scope_violation", *args, *call)
        self.assertEqual(report["checks"], [])
        receipt.write_bytes(original)

        file.unlink()
        report = self.assert_rejected(repo, "missing_outputs", *args, *call)
        self.assertEqual(report["checks"], [])

        file.write_text("v = 2\n")
        git(correction, "commit", "-am", "move correction head")
        report = self.assert_rejected(repo, "wrong_correction_head", *args, *call)
        git(repo, "commit", "--allow-empty", "-m", "move integration head")
        report = self.assert_rejected(repo, "stale_base", *args, *call)

    def test_verify_correction_preserves_check_failure_logs_and_allows_retry(self):
        code = ("from pathlib import Path; import time, sys; "
                "value = Path('src/a.py').read_text().strip(); "
                "time.sleep(10 if value == 'v = 2' else 0); sys.exit(value == 'v = 3')")
        repo, args, base, correction = self.make_correction_repo(code, timeout=1)
        call = dirty_correction_args(base, correction)
        file = correction / "src/a.py"
        for value, timed_out in ((2, True), (3, False)):
            with self.subTest(value=value):
                file.write_text(f"v = {value}\n")
                report = self.assert_rejected(repo, "checks_failed", *args, *call)
                check = report["checks"][0]
                self.assertEqual(check["timed_out"], timed_out)
                path = Path(check["log_path"])
                self.assertTrue(path.is_file())
                self.assertNotIn(correction, path.parents)
                if os.name != "nt":
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                self.addCleanup(path.unlink)
        file.write_text("v = 4\n")
        rc, report, err = self.run_cli(repo, *args, *call)
        self.assertEqual(rc, 0, (report, err))
        self.assertEqual(report["status"], "verified")

    def test_frontier_selects_ready_milestone_before_blocked_or_external(self):
        plan = make_plan(with_ci=True)
        plan["milestones"].insert(0, {"id": "m2", "title": "Dependent", "prerequisites": ["m1"], "required_checks": []})
        plan["milestones"].append({"id": "m3", "title": "Independent", "prerequisites": [], "required_checks": []})
        plan["tasks"].append(dict(plan["tasks"][0], id="t2", milestone="m2", write_scope=["src/b.py"], outputs=["src/b.py"]))
        plan["tasks"].append(dict(plan["tasks"][0], id="t3", milestone="m3", write_scope=["src/c.py"], outputs=["src/c.py"]))
        repo = self.make_repo(plan)
        args = ("--plan", "brain/plans/demo-plan")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["active_milestone"], "m1")
        self.assertEqual(self.run_cli(repo, *args, "worktree", "create", "t1")[0], 0)
        self.handback_and_merge(repo, "t1", *args)
        rc, verification, err = self.run_cli(repo, *args, "verify-milestone", "m1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(verification["status"], "open")
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["active_milestone"], "m3")
        self.assertIn("t3", [task["task_id"] for task in frontier["dispatch_ready"]])

    def test_feature_branch_fork_point_survives_resume(self):
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan")
        git(repo, "checkout", "-b", "feature/existing")
        base = git(repo, "rev-parse", "HEAD")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["integration_fork_point"], base)
        worker = Path(worktree["path"])
        (worker / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        git(worker, "commit", "-am", "implement task")
        self.handback_and_merge(repo, "t1", *args)
        self.assertNotEqual(git(repo, "rev-parse", "HEAD"), base)
        self.assertEqual(self.run_cli(repo, *args, "worktree", "create", "t1")[0], 0)
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["integration_fork_point"], base)

    def test_fresh_execution_pins_selected_branch_and_reports_older_fork(self):
        repo, fork, baseline, main_tip = self.make_range_repo()
        before = git(repo, "rev-list", "--all", "--count")
        rc, result, err = self.run_cli(repo, *start_execution_args(baseline))
        self.assertEqual(rc, 0, err)
        self.assertEqual(result["status"], "created")
        self.assertEqual(result["base_sha"], baseline)
        self.assertEqual(git(repo, "branch", "--show-current"), "execplan/integration/demo-plan")
        self.assertEqual(git(repo, "rev-parse", "HEAD"), baseline)
        self.assertEqual(git(repo, "rev-parse", "main"), main_tip)
        info = result["review_range"]
        self.assertEqual(info["branch"], "execplan/integration/demo-plan")
        self.assertEqual(info["head"], baseline)
        self.assertEqual(info["fork"], fork)
        self.assertEqual(info["baseline"], baseline)
        self.assertEqual(info["relationship"], "older_fork")
        self.assertEqual(info["extra_range"], f"{fork}..{baseline}")
        self.assertEqual(info["changed_file_count"], 2)
        self.assertEqual(info["reason"], "range evidence verified")
        key = "branch.execplan/integration/demo-plan.execplanBaseline-demo-plan"
        record = json.loads(git(repo, "config", "--local", "--get", key))
        self.assertEqual(record, {
            "branch": "execplan/integration/demo-plan",
            "plan_path": "brain/plans/demo-plan",
            "slug": "demo-plan",
            "initial_sha": baseline,
            "blob_ids": {
                "brain/plans/demo-plan/plan.json": git(repo, "rev-parse", f"{baseline}:brain/plans/demo-plan/plan.json"),
                "brain/plans/demo-plan/plan.md": git(repo, "rev-parse", f"{baseline}:brain/plans/demo-plan/plan.md"),
            },
        })
        self.assertEqual(git(repo, "rev-list", "--all", "--count"), before)

    def test_fresh_start_rejects_bad_tip_duplicate_fork_and_resume_without_mutation(self):
        for failure in ("bad_tip", "duplicate_fork", "malformed_multiline_fork", "worker_exists", "conflicting_baseline"):
            with self.subTest(failure=failure):
                repo, _fork, baseline, _main_tip = self.make_range_repo()
                if failure == "duplicate_fork":
                    git(repo, "config", "--add", "branch.execplan/integration/demo-plan.execplanForkPoint", baseline)
                elif failure == "malformed_multiline_fork":
                    git(repo, "config", "branch.execplan/integration/demo-plan.execplanForkPoint", "not-a-sha\nsecond-line")
                elif failure == "worker_exists":
                    git(repo, "branch", "execplan/tasks/demo-plan/t1", baseline)
                elif failure == "conflicting_baseline":
                    git(repo, "config", "branch.execplan/integration/demo-plan.execplanBaseline-demo-plan", "malformed")
                args = [
                    "--plan", "brain/plans/demo-plan", "--mode", "full", "--branch",
                    "execplan/integration/demo-plan", "worktree", "create", "t1",
                    "--start-execution", "f" * 40 if failure == "bad_tip" else baseline,
                ]
                before_head = git(repo, "rev-parse", "HEAD")
                before_branches = git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
                before_config = git(repo, "config", "--local", "--list")
                rc, result, err = self.run_cli(repo, *args)
                self.assertEqual(rc, 1, err)
                self.assertEqual(result["status"], "start_rejected")
                self.assertEqual(git(repo, "rev-parse", "HEAD"), before_head)
                self.assertEqual(git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"), before_branches)
                self.assertEqual(git(repo, "config", "--local", "--list"), before_config)
                self.assertFalse((repo.parent / f"{repo.name}.worktrees").exists())

    def assert_start_rejected(self, repo, target):
        rc, result, err = self.run_cli(
            repo, "--plan", "brain/plans/demo-plan", "--branch", "execplan/integration/demo-plan",
            "worktree", "create", "t1", "--start-execution", target,
        )
        self.assertEqual(rc, 1, err)
        self.assertEqual(result["status"], "start_rejected")
        return result

    def test_fresh_start_rejects_changed_plan_prose_without_switching_or_config(self):
        repo = self.make_repo(make_plan())
        source = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-b", "execplan/integration/demo-plan")
        p = repo / "brain/plans/demo-plan/plan.md"
        p.write_text(p.read_text(encoding="utf-8") + "\nDifferent prose.\n", encoding="utf-8")
        git(repo, "add", str(p.relative_to(repo)))
        git(repo, "commit", "-m", "different plan prose")
        target = git(repo, "rev-parse", "HEAD")
        git(repo, "config", "branch.execplan/integration/demo-plan.execplanForkPoint", source)
        git(repo, "checkout", "main")
        before = git(repo, "rev-parse", "HEAD")
        config = git(repo, "config", "--local", "--list")
        result = self.assert_start_rejected(repo, target)
        self.assertIn("contract", result["reason"])
        self.assertEqual(git(repo, "rev-parse", "HEAD"), before)
        self.assertEqual(git(repo, "branch", "--show-current"), "main")
        self.assertEqual(git(repo, "config", "--local", "--list"), config)

    def test_fresh_start_can_create_new_main_branch_in_no_commit_mode(self):
        repo = self.make_repo(make_plan())
        baseline = git(repo, "rev-parse", "HEAD")
        rc, result, err = self.run_cli(
            repo, "--plan", "brain/plans/demo-plan", "--mode", "no-commit",
            "--branch", "execplan/integration/demo-plan", "worktree", "create", "t1",
            "--start-execution", baseline,
        )
        self.assertEqual(rc, 0, err)
        self.assertEqual(result["review_range"]["relationship"], "equal")
        self.assertEqual(git(repo, "rev-parse", "execplan/integration/demo-plan"), baseline)
        worker = Path(result["path"])
        (worker / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        self.assertEqual(self.run_cli(repo, "--plan", "brain/plans/demo-plan", "--mode", "no-commit",
                                      "handback", "t1")[0], 0)
        self.assertEqual(git(repo, "rev-parse", "execplan/tasks/demo-plan/t1"), baseline)

    def test_fresh_contract_includes_referenced_brief_blob(self):
        plan = make_plan()
        plan["tasks"][0]["brief_file"] = "tasks/t1.md"
        repo = self.make_repo(plan)
        pdir = repo / "brain/plans/demo-plan/tasks"
        pdir.mkdir()
        (pdir / "t1.md").write_text("original brief\n", encoding="utf-8")
        git(repo, "add", "brain/plans/demo-plan/tasks/t1.md")
        git(repo, "commit", "-m", "add task brief")
        source = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-b", "execplan/integration/demo-plan")
        (pdir / "t1.md").write_text("changed brief, same JSON\n", encoding="utf-8")
        git(repo, "add", "brain/plans/demo-plan/tasks/t1.md")
        git(repo, "commit", "-m", "change only task brief")
        target = git(repo, "rev-parse", "HEAD")
        git(repo, "config", "branch.execplan/integration/demo-plan.execplanForkPoint", source)
        git(repo, "checkout", "main")
        before = git(repo, "rev-parse", "HEAD")
        self.assert_start_rejected(repo, target)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), before)

    def test_clone_without_local_baseline_keeps_range_unknown(self):
        repo, _fork, baseline, _main_tip = self.make_range_repo()
        rc, result, err = self.run_cli(repo, *start_execution_args(baseline))
        self.assertEqual(rc, 0, err)
        clone = repo.parent / "clone"
        subprocess.run(["git", "clone", "--quiet", str(repo), str(clone)], check=True, capture_output=True)
        git(clone, "checkout", "-q", "execplan/integration/demo-plan")
        rc, frontier, err = self.run_cli(clone, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "unknown")

    def test_global_fork_config_is_not_used_as_local_range_evidence(self):
        repo, _fork, baseline, _main_tip = self.make_range_repo()
        rc, _created, err = self.run_cli(repo, *start_execution_args(baseline))
        self.assertEqual(rc, 0, err)
        git(repo, "config", "--local", "--unset-all",
            "branch.execplan/integration/demo-plan.execplanForkPoint")
        global_config = repo.parent / "global.gitconfig"
        global_config.write_text(
            '[branch "execplan/integration/demo-plan"]\n'
            f"\texecplanForkPoint = {baseline}\n", encoding="utf-8")
        env = os.environ.copy()
        env["GIT_CONFIG_GLOBAL"] = str(global_config)
        rc, frontier, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier", env=env)
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "unknown")

    def test_review_range_reports_divergence_and_shallow_history_as_unknown(self):
        repo, fork, baseline, _main_tip = self.make_range_repo()
        branch = "execplan/integration/demo-plan"
        key = f"branch.{branch}.execplanBaseline-demo-plan"
        blobs = {path: git(repo, "rev-parse", f"{baseline}:{path}") for path in
                 ("brain/plans/demo-plan/plan.json", "brain/plans/demo-plan/plan.md")}
        record = json.dumps({"branch": branch, "plan_path": "brain/plans/demo-plan", "slug": "demo-plan",
                             "initial_sha": baseline, "blob_ids": blobs}, separators=(",", ":"))
        git(repo, "config", key, record)
        git(repo, "checkout", branch)
        git(repo, "checkout", "-b", "fork/divergent", fork)
        (repo / "fork.txt").write_text("divergent\n", encoding="utf-8")
        git(repo, "add", "fork.txt")
        git(repo, "commit", "-m", "divergent fork")
        divergent = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", branch)
        git(repo, "config", f"branch.{branch}.execplanForkPoint", divergent)
        rc, frontier, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "divergent")

        shallow = repo.parent / "shallow"
        url = f"file://{repo}"
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--branch", branch,
                        url, str(shallow)], check=True, capture_output=True)
        git(shallow, "config", key, record)
        git(shallow, "config", f"branch.{branch}.execplanForkPoint", baseline)
        rc, frontier, err = self.run_cli(shallow, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "unknown")
        self.assertIn("shallow", frontier["review_range"]["reason"])

    def test_fork_after_baseline_must_share_history_with_head(self):
        repo, _fork, baseline, sibling_fork = self.make_range_repo()
        branch = "execplan/integration/demo-plan"
        args = ("--plan", "brain/plans/demo-plan", "--branch", branch)
        rc, _, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                  "--start-execution", baseline)
        self.assertEqual(rc, 0, err)
        git(repo, "commit", "--allow-empty", "-m", "Advance integration independently")
        git(repo, "config", f"branch.{branch}.execplanForkPoint", sibling_fork)
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "divergent")

        git(repo, "merge", "--no-edit", sibling_fork)
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "newer_fork")

    def load_implementation(self, name):
        spec = importlib.util.spec_from_file_location(name, CLI)
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def run_with_config_hook(self, repo, module, argv, hook):
        output = io.StringIO()
        original_cwd = Path.cwd()
        try:
            os.chdir(repo)
            with mock.patch.object(module, "_git_config_set", side_effect=hook), contextlib.redirect_stdout(output):
                rc = module.main(argv)
        finally:
            os.chdir(original_cwd)
        return rc, output

    def test_interrupted_fork_write_reports_leftovers_and_identical_retry_recovers(self):
        repo, _fork, baseline, _main_tip = self.make_range_repo()
        git(repo, "config", "--local", "--unset-all",
            "branch.execplan/integration/demo-plan.execplanForkPoint")
        module = self.load_implementation("execplan_implement_interrupted")
        original = module._git_config_set

        def fail_fork(cwd: Path, key: str, value: str, *, append: bool = False) -> None:
            if key.endswith("execplanForkPoint"):
                raise module.UsageError("injected interrupted fork write")
            original(cwd, key, value, append=append)

        argv = start_execution_args(baseline)
        rc, output = self.run_with_config_hook(repo, module, argv, fail_fork)
        result = json.loads(output.getvalue())
        self.assertEqual(rc, 1)
        self.assertEqual(result["status"], "start_interrupted")
        self.assertEqual(result["branch"], "execplan/integration/demo-plan")
        self.assertEqual(result["head_sha"], baseline)
        self.assertEqual(result["baseline_values"] and len(result["baseline_values"]), 1)
        self.assertEqual(result["fork_values"], [])
        rc, recovered, err = self.run_cli(repo, *argv)
        self.assertEqual(rc, 0, err)
        self.assertEqual(recovered["review_range"]["baseline"], baseline)

    def test_external_branch_move_during_creation_is_reported_with_worker_leftover(self):
        repo, _fork, baseline, main_tip = self.make_range_repo()
        git(repo, "config", "--local", "--unset-all",
            "branch.execplan/integration/demo-plan.execplanForkPoint")
        module = self.load_implementation("execplan_implement_moving_tip")
        original = module._git_config_set
        moved = False

        def move_after_fork(cwd: Path, key: str, value: str, *, append: bool = False) -> None:
            nonlocal moved
            original(cwd, key, value, append=append)
            if key.endswith("execplanForkPoint") and not moved:
                module._git(["update-ref", "refs/heads/execplan/integration/demo-plan", main_tip], cwd=cwd, check=True)
                moved = True

        argv = start_execution_args(baseline)
        rc, output = self.run_with_config_hook(repo, module, argv, move_after_fork)
        result = json.loads(output.getvalue())
        self.assertEqual(rc, 1)
        self.assertEqual(result["status"], "integration_changed")
        self.assertEqual(result["head_sha"], main_tip)
        self.assertEqual(result["expected_head_sha"], baseline)
        self.assertEqual(result["worker_branch"], "execplan/tasks/demo-plan/t1")
        self.assertTrue(Path(result["worker_worktree"]).is_dir())


    def test_fresh_start_preserves_metadata_written_by_another_process(self):
        for suffix, foreign in (
            ("execplanBaseline-demo-plan", '{"owner":"another process"}'),
            ("execplanForkPoint", "f" * 40),
        ):
            with self.subTest(key=suffix):
                repo, _fork, baseline, _main_tip = self.make_range_repo()
                prefix = "branch.execplan/integration/demo-plan."
                git(repo, "config", "--local", "--unset-all", prefix + "execplanForkPoint")
                module = self.load_implementation("execplan_implement_concurrent_metadata")
                original = module._git_config_set

                def inject_concurrent_value(cwd: Path, key: str, value: str, **kwargs) -> None:
                    if key == prefix + suffix:
                        git(cwd, "config", "--local", "--add", key, foreign)
                    original(cwd, key, value, **kwargs)

                argv = start_execution_args(baseline)
                rc, output = self.run_with_config_hook(repo, module, argv, inject_concurrent_value)

                self.assertIn(foreign, git(repo, "config", "--local", "--get-all", prefix + suffix).splitlines())
                self.assertEqual(rc, 1)
                result = json.loads(output.getvalue())
                self.assertEqual(result["status"], "start_interrupted")
                field = "baseline_values" if suffix.startswith("execplanBaseline") else "fork_values"
                self.assertIn(foreign, result[field])
                self.assertFalse((repo.parent / f"{repo.name}.worktrees").exists())

    def test_frontier_range_is_read_only_and_classifies_rewrite_or_missing_history(self):
        repo, fork, baseline, _main_tip = self.make_range_repo()
        key = "branch.execplan/integration/demo-plan.execplanBaseline-demo-plan"
        plan = json.loads(git(repo, "show", f"{baseline}:brain/plans/demo-plan/plan.json"))
        blobs = {
            path: git(repo, "rev-parse", f"{baseline}:{path}")
            for path in ("brain/plans/demo-plan/plan.json", "brain/plans/demo-plan/plan.md")
        }
        record = {"branch": "execplan/integration/demo-plan", "plan_path": "brain/plans/demo-plan",
                  "slug": "demo-plan", "initial_sha": baseline, "blob_ids": blobs}
        git(repo, "config", key, json.dumps(record, separators=(",", ":"), sort_keys=True))
        git(repo, "checkout", "execplan/integration/demo-plan")
        before = git(repo, "status", "--porcelain")
        rc, frontier, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "older_fork")
        self.assertEqual(frontier["review_range"]["extra_range"], f"{fork}..{baseline}")
        self.assertEqual(git(repo, "status", "--porcelain"), before)

        missing = "f" * 40
        git(repo, "config", "--replace-all", "branch.execplan/integration/demo-plan.execplanForkPoint", missing)
        rc, frontier, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "unknown")
        self.assertEqual(frontier["review_range"]["changed_file_count"], None)
        self.assertIn("unavailable", frontier["review_range"]["reason"])

        git(repo, "checkout", "--orphan", "rewrite-test")
        git(repo, "rm", "-rf", ".")
        plan_dir = repo / "brain/plans/demo-plan"
        plan_dir.mkdir(parents=True)
        for rel in ("plan.json", "plan.md"):
            blob = subprocess.check_output(["git", "show", f"{baseline}:brain/plans/demo-plan/{rel}"], cwd=repo)
            (plan_dir / rel).write_bytes(blob)
        git(repo, "add", "brain/plans/demo-plan")
        git(repo, "commit", "-m", "rewritten history with same plan contract")
        rewritten = git(repo, "rev-parse", "HEAD")
        git(repo, "branch", "-f", "execplan/integration/demo-plan", rewritten)
        git(repo, "checkout", "-f", "execplan/integration/demo-plan")
        git(repo, "config", "--replace-all", "branch.execplan/integration/demo-plan.execplanForkPoint", baseline)
        rc, frontier, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(frontier["review_range"]["relationship"], "unknown")
        self.assertIn("no longer an ancestor", frontier["review_range"]["reason"])

    def test_review_range_remains_pinned_after_merge_for_older_and_equal_forks(self):
        for equal_fork in (False, True):
            with self.subTest(equal_fork=equal_fork):
                repo, fork, baseline, _main_tip = self.make_range_repo()
                if equal_fork:
                    git(repo, "config", "--replace-all",
                        "branch.execplan/integration/demo-plan.execplanForkPoint", baseline)
                args = ("--plan", "brain/plans/demo-plan", "--mode", "full", "--branch",
                        "execplan/integration/demo-plan")
                rc, created, err = self.run_cli(repo, *args, "worktree", "create", "t1",
                                                "--start-execution", baseline)
                self.assertEqual(rc, 0, err)
                initial = created["review_range"]
                wt = Path(created["path"])
                (wt / "src/a.py").write_text("v = 1\n", encoding="utf-8")
                git(wt, "commit", "-am", "D task commit")
                self.handback_and_merge(repo, "t1", *args)
                rc, frontier, err = self.run_cli(repo, *args, "frontier")
                self.assertEqual(rc, 0, err)
                after = frontier["review_range"]
                self.assertNotEqual(after["head"], baseline)
                self.assertEqual(after["baseline"], baseline)
                if equal_fork:
                    self.assertEqual(initial["relationship"], "equal")
                    self.assertEqual(after["relationship"], "equal")
                    self.assertEqual(after["changed_file_count"], 0)
                else:
                    self.assertEqual(initial["relationship"], "older_fork")
                    self.assertEqual(after["relationship"], "older_fork")
                    self.assertEqual(after["extra_range"], f"{fork}..{baseline}")
                    self.assertEqual(after["changed_file_count"], 2)

    def test_invalid_replacement_candidate_fields_report_plan_errors(self):
        for field, value, expected in (
            ("outputs", [{"path": "src/cand.py"}], "invalid output path"),
            ("write_scope", 1, "write_scope must be a non-empty list"),
        ):
            with self.subTest(field=field):
                plan = make_plan(with_ci=True, with_replacement=True)
                plan["tasks"][0][field] = value
                repo = self.make_repo(plan)
                rc, result, err = self.run_cli(repo, "--plan", "brain/plans/demo-plan", "frontier")
                self.assertEqual(rc, 1, err)
                self.assertEqual(result["status"], "invalid_plan")
                self.assertTrue(any(expected in message for message in result["errors"]))

    def test_merge_detects_untracked_files_when_git_config_hides_them(self):
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"])
        (worker / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        git(worker, "add", "src/a.py")
        git(worker, "commit", "-m", "implement task")
        self.assertEqual(self.run_cli(repo, *args, "handback", "t1")[0], 0)

        git(repo, "config", "status.showUntrackedFiles", "no")
        (repo / "notes.txt").write_text("untracked notes\n", encoding="utf-8")
        head = git(repo, "rev-parse", "HEAD")
        rc, result, err = self.run_cli(repo, *args, "merge", "t1")
        self.assertEqual(rc, 1, err)
        self.assertEqual(result["status"], "dirty_integration")
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)
        self.assertEqual(git(repo, "status", "--short", "--untracked-files=all"), "?? notes.txt")

    def test_read_only_frontier_does_not_refresh_git_index(self):
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"])
        index = worker / git(worker, "rev-parse", "--git-path", "index")
        before = index.read_bytes()
        os.utime(worker / "src/a.py", (1, 1))

        rc, result, err = self.run_cli(repo, *args, "--mode", "read-only", "frontier")
        self.assertEqual(rc, 0, err)
        self.assertFalse(result["active_worktrees"][0]["dirty"])
        self.assertEqual(index.read_bytes(), before)

    def test_integration_mutations_require_an_integration_branch(self):
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan")
        for command in (
            ("--branch", "main", "worktree", "create", "t1"),
            ("merge", "t1"),
            ("verify-milestone", "m1"),
        ):
            with self.subTest(command=command):
                rc, result, err = self.run_cli(repo, *args, *command)
                self.assertEqual(rc, 1, err)
                self.assertEqual(result["status"], "wrong_integration_branch")

    def test_merge_requires_the_workers_recorded_integration_branch(self):
        repo = self.make_repo(make_plan())
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        integration_branch = worktree["integration_branch"]
        git(repo, "checkout", "-b", "other-integration")
        head = git(repo, "rev-parse", "HEAD")

        rc, result, err = self.run_cli(repo, *args, "merge", "t1")
        self.assertEqual(rc, 1, err)
        self.assertEqual(result["status"], "wrong_integration_branch")
        self.assertEqual(result["expected"], integration_branch)
        self.assertEqual(result["actual"], "other-integration")
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)
        self.assertEqual(git(repo, "status", "--porcelain"), "")

        git(repo, "checkout", integration_branch)
        worker = Path(worktree["path"])
        (worker / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        git(worker, "commit", "-am", "implement task")
        self.assertEqual(self.run_cli(repo, *args, "handback", "t1")[0], 0)
        rc, result, err = self.run_cli(repo, *args, "merge", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(result["status"], "merged")

    def test_rebind_new_promotion_gate_requires_fresh_approval(self):
        plan = make_plan(with_replacement=True)
        promotion = plan["replacement"]["promotion"]
        promotion.pop("approval_check_id")
        repo = self.make_repo(plan)
        for path in ("src/cand.py", "tests/cmp.py", "src/legacy.py"):
            (repo / path).parent.mkdir(exist_ok=True)
            (repo / path).write_text("pass")
        git(repo, "add", ".")
        git(repo, "commit", "-m", "provide outputs")
        args = ("--plan", "brain/plans/demo-plan", "--branch", "execplan/integration/demo-plan")

        def run(*command):
            rc, data, err = self.run_cli(repo, *args, *command)
            self.assertEqual(rc, 0, (data, err))
            return data

        start = ("--start-execution", git(repo, "rev-parse", "HEAD"))
        for task in plan["tasks"]:
            tid = task["id"]
            run("worktree", "create", tid, *start)
            start = ()
            run("handback", tid)
            run("merge", tid)
            if tid == "t2-cmp":
                run("verify-milestone", "m1")
        run("verify-milestone", "m2")
        promotion["approval_check_id"] = "owner-approval"
        plan["milestones"][1]["required_checks"].append(
            dict(id="owner-approval", runner="manual", description="Owner approval"))
        (repo / "brain/plans/demo-plan/plan.json").write_text(json.dumps(plan))
        git(repo, "commit", "-am", "require approval before promotion")
        review = run("frontier")["review_range"]
        run(*confirmed_rebind(review))
        run("verify-milestone", "m1")
        state = run("frontier")
        self.assertEqual(state["stale_task_receipts"], ["t3-promote"])
        self.assertIn("owner-approval", str(state["blocked_tasks"]))
        self.assertNotIn("m2", state["milestone_ready"])
        evidence = dict(id="owner-approval", outcome="pass", tested_sha=state["head_sha"],
                        ref="fixture:approval", summary="Approved")
        run("verify-milestone", "m2", "--record-json", json.dumps(evidence))
        self.assertIn("t3-promote", [task["task_id"] for task in run("frontier")["dispatch_ready"]])
        run("worktree", "create", "t3-promote")
        run("handback", "t3-promote")
        run("merge", "t3-promote")
        self.assertEqual(run("verify-milestone", "m2")["pending_checks"], ["owner-approval"])
        evidence.update(tested_sha=git(repo, "rev-parse", "HEAD"), ref="fixture:final-approval")
        self.assertEqual(run("verify-milestone", "m2", "--record-json", json.dumps(evidence))["status"], "met")

    def test_changed_task_outputs_invalidate_downstream_readiness(self):
        plan = make_plan()
        follow_up = {
            **plan["tasks"][0], "id": "t2", "prerequisites": ["t1"],
            "write_scope": ["src/b.py"], "outputs": ["src/b.py"],
        }
        plan["tasks"].append(follow_up)
        repo = self.make_repo(plan)
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"])
        (worker / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        git(worker, "commit", "-am", "implement task")
        self.handback_and_merge(repo, "t1", *args)
        rc, frontier, err = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertIn("t2", [task["task_id"] for task in frontier["dispatch_ready"]])

        plan["tasks"][0]["outputs"].append("src/sub/new-output.py")
        (repo / "brain/plans/demo-plan/plan.json").write_text(json.dumps(plan), encoding="utf-8")
        git(repo, "commit", "-am", "add a required task output")

        rc, result, err = self.run_cli(repo, *args, "worktree", "create", "t2")
        self.assertEqual(rc, 1, err)
        self.assertEqual(result["status"], "not_ready")
        self.assertIn("t1", repr(result["blockers"]))

    def test_merge_preserves_exact_targets_in_an_in_scope_symlink_chain(self):
        plan = make_plan()
        plan["tasks"][0]["write_scope"] += ["src/link", "src/alias", "src/target[ ]"]
        plan["tasks"][0]["required_checks"][0].update(
            cwd="src",
            cmd=[sys.executable, "-c", "from pathlib import Path; assert Path('link').read_text()"],
        )
        repo = self.make_repo(plan)
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"])
        (worker / "src/target ").write_text("target contents\n", encoding="utf-8")
        (worker / "src/alias").symlink_to("target ")
        (worker / "src/link").symlink_to("alias")
        git(worker, "add", "src")
        git(worker, "commit", "-m", "add in-scope alias")
        self.assertEqual(self.run_cli(repo, *args, "handback", "t1")[0], 0)

        rc, result, err = self.run_cli(repo, *args, "merge", "t1")
        self.assertEqual(rc, 0, (result, err))
        self.assertEqual(result["status"], "merged")
        self.assertEqual((repo / "src/link").read_text(encoding="utf-8"), "target contents\n")

    def test_merge_allows_in_scope_symlink_to_uncreated_runtime_output(self):
        plan = make_plan()
        plan["tasks"][0]["write_scope"] += ["src/latest", "src/runtime/**"]
        plan["tasks"][0]["required_checks"][0]["cmd"] = [sys.executable, "-c", "print('    ')"]
        repo = self.make_repo(plan)
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"])
        (worker / "src/latest").symlink_to("runtime/output")
        git(worker, "add", "src/latest")
        git(worker, "commit", "-m", "link to generated output")
        rc, receipt, err = self.run_cli(repo, *args, "handback", "t1")
        self.assertEqual(rc, 0, err)
        rc, result, err = self.run_cli(repo, *args, "merge", "t1")
        self.assertEqual(rc, 0, (result, err))
        self.assertEqual(result["status"], "merged")
        self.assertEqual(os.readlink(repo / "src/latest"), "runtime/output")
        self.assertFalse((repo / "src/latest").exists())
        self.assertTrue(receipt["checks"][0]["summary"].strip())

    def test_happy_path_end_to_end_from_main(self):
        repo = self.make_repo(make_plan())
        plan_rel = "brain/plans/demo-plan"

        # frontier works with --plan after subcommand too
        rc, data, err = self.run_cli(repo, "frontier", "--plan", f"./{plan_rel}/")
        self.assertEqual(rc, 0, err)
        self.assertTrue(data["needs_integration_branch"])
        self.assertEqual([t["task_id"] for t in data["dispatch_ready"]], ["t1"])

        # worktree create switches off main to execplan/integration/demo-plan and creates nested worktree
        rc, wt, err = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(wt["integration_branch"], "execplan/integration/demo-plan")
        self.assertEqual(wt["branch"], "execplan/tasks/demo-plan/t1")
        wt_path = Path(wt["path"])
        self.assertTrue(wt_path.is_dir())
        self.assertEqual(wt_path.parent.name, "demo-plan")
        self.assertEqual(wt_path.parent.parent.name, "repo.worktrees")

        # Worker commits code inside worktree
        (wt_path / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        git(wt_path, "add", "src/a.py")
        git(wt_path, "commit", "-m", "feat: implement t1")

        # Handback invoked from main_repo_root still executes strictly inside worker_worktree_root
        rc, hb, err = self.run_cli(repo, "--plan", plan_rel, "handback", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(hb["status"], "handed_back")
        self.assertTrue(hb["committed"])

        # Idempotent second handback
        rc, hb2, err = self.run_cli(repo, "--plan", plan_rel, "handback", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(hb2["status"], "already_handed_back")

        # Merge into integration and publish the completed tree with exact parents.
        first_parent = git(repo, "rev-parse", "HEAD")
        second_parent = git(wt_path, "rev-parse", "HEAD")
        rc, mg, err = self.run_cli(repo, "--plan", plan_rel, "merge", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(mg["status"], "merged")
        self.assertEqual(git(repo, "show", "-s", "--format=%P", mg["merge_sha"]), f"{first_parent} {second_parent}")
        self.assertEqual(git(repo, "rev-parse", "HEAD^{tree}"), git(wt_path, "rev-parse", "HEAD^{tree}"))
        self.assertFalse((repo / ".git/MERGE_HEAD").exists())

        # Idempotent second merge
        rc, mg2, err = self.run_cli(repo, "--plan", plan_rel, "merge", "t1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(mg2["status"], "already_merged")

        # Verify milestone
        rc, vm, err = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1")
        self.assertEqual(rc, 0, err)
        self.assertEqual(vm["status"], "met")
        self.assertTrue(vm["committed"])

        # Sibling accomplishment-report.md tolerated by closeout
        (repo / plan_rel / "accomplishment-report.md").write_text("# Report\n", encoding="utf-8")
        git(repo, "add", f"{plan_rel}/accomplishment-report.md")
        git(repo, "commit", "-m", "docs: add accomplishment report")

        # Closeout succeeds and removes worker worktree & branch while preserving integration branch
        rc, cl, err = self.run_cli(repo, "--plan", plan_rel, "closeout")
        self.assertEqual(rc, 0, err)
        self.assertEqual(cl["status"], "closed")
        self.assertFalse(wt_path.exists())
        branches = git(repo, "branch", "--list")
        self.assertIn("execplan/integration/demo-plan", branches)
        self.assertNotIn("execplan/tasks/demo-plan/t1", branches)

    def test_clean_merge_rename_scope_escape_aborts_merge(self):
        repo = self.make_repo(make_plan())
        plan_rel = "brain/plans/demo-plan"

        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        wt_path = Path(wt["path"])

        # Worker edits src/a.py and hands back
        (wt_path / "src/a.py").write_text("v = 2\n", encoding="utf-8")
        git(wt_path, "add", "src/a.py")
        git(wt_path, "commit", "-m", "edit a")
        rc, _, _ = self.run_cli(repo, "--plan", plan_rel, "handback", "t1")
        self.assertEqual(rc, 0)

        # Integration renames src/a.py -> src/renamed_outside_scope.py
        git(repo, "mv", "src/a.py", "src/renamed_outside_scope.py")
        git(repo, "commit", "-m", "rename a on integration")

        # Git clean-merges the worker edit into src/renamed_outside_scope.py, which is outside write_scope!
        rc, mg, _ = self.run_cli(repo, "--plan", plan_rel, "merge", "t1")
        self.assertEqual(rc, 1)
        self.assertEqual(mg["status"], "scope_violation_on_merge")
        self.assertIn("src/renamed_outside_scope.py", mg["unauthorized_paths"])
        # Integration worktree must be left spotless
        self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_code_tree_equivalence_record_json_and_stale_ci_reset(self):
        repo = self.make_repo(make_plan(with_ci=True))
        plan_rel = "brain/plans/demo-plan"

        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        wt_path = Path(wt["path"])
        (wt_path / "src/a.py").write_text("v = 1\n", encoding="utf-8")
        git(wt_path, "add", "src/a.py")
        git(wt_path, "commit", "-m", "t1 work")
        self.handback_and_merge(repo, "t1", "--plan", plan_rel)

        # First verify-milestone runs local check, leaves ci + manual pending
        rc, vm1, _ = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1")
        self.assertEqual(rc, 0)
        self.assertEqual(vm1["status"], "open")
        self.assertEqual(sorted(vm1["pending_checks"]), ["ci-linux", "owner-approval"])
        tested_sha = vm1["tested_sha"]

        # Wrong tested_sha in --record-json is rejected
        bad_rec = json.dumps({
            "id": "ci-linux",
            "outcome": "pass",
            "tested_sha": "0" * 40,
            "ref": "run-1",
            "summary": "wrong sha",
        })
        rc, vm_bad, _ = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1", "--record-json", bad_rec)
        self.assertEqual(rc, 1)
        self.assertEqual(vm_bad["status"], "stale_record_sha")

        malformed = {
            "id": ["ci-linux"], "outcome": "pass", "tested_sha": tested_sha, "ref": "run-1", "summary": None,
        }
        rc, result, err = self.run_cli(
            repo, "--plan", plan_rel, "verify-milestone", "m1", "--record-json", json.dumps(malformed),
        )
        self.assertEqual(rc, 1, err)
        self.assertEqual(result["status"], "invalid_record")
        self.assertIn("id must be a valid check ID", result["error"])

        # Valid --record-json for both external checks reuses local check and marks milestone met
        rec_ci = json.dumps({
            "id": "ci-linux",
            "outcome": "pass",
            "tested_sha": tested_sha,
            "ref": "gh-run-123",
        })
        rec_man = json.dumps({
            "id": "owner-approval",
            "outcome": "pass",
            "tested_sha": tested_sha,
            "ref": "approved-by-adam",
            "summary": "  ",
        })
        rc, vm2, _ = self.run_cli(
            repo, "--plan", plan_rel, "verify-milestone", "m1",
            "--record-json", rec_ci,
            "--record-json", rec_man,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(vm2["status"], "met")
        self.assertTrue(vm2["reused_local"])
        receipt = json.loads((repo / vm2["receipt_path"]).read_text(encoding="utf-8"))
        for check in receipt["checks"]:
            self.assertTrue(check["summary"].strip())

        # Closeout succeeds (milestone receipt commit did not self-invalidate)
        rc, cl1, _ = self.run_cli(repo, "--plan", plan_rel, "closeout", "--keep-worktrees")
        self.assertEqual(rc, 0)
        self.assertEqual(cl1["status"], "closed")

        # Post-review code edit invalidates closeout and resets CI/manual to pending on re-verify
        (repo / "src/a.py").write_text("v = 99\n", encoding="utf-8")
        git(repo, "add", "src/a.py")
        git(repo, "commit", "-m", "fix: post-review edit")
        rc, cl2, _ = self.run_cli(repo, "--plan", plan_rel, "closeout")
        self.assertEqual(rc, 1)
        self.assertEqual(cl2["status"], "closeout_blocked")

        rc, vm3, _ = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1")
        self.assertEqual(rc, 0)
        self.assertEqual(vm3["status"], "open")
        self.assertFalse(vm3["reused_local"])
        self.assertEqual(sorted(vm3["pending_checks"]), ["ci-linux", "owner-approval"])

    def test_modes_read_only_and_no_commit(self):
        repo = self.make_repo(make_plan())
        plan_rel = "brain/plans/demo-plan"

        # read-only blocks all mutations with exit 2
        for cmd in (
            ("worktree", "create", "t1"),
            ("worktree", "cleanup"),
            ("handback", "t1"),
            ("merge", "t1"),
            ("verify-milestone", "m1"),
        ):
            rc, data, err = self.run_cli(repo, "--plan", plan_rel, "--mode", "read-only", *cmd)
            self.assertEqual(rc, 2, f"expected exit 2 for {cmd}")
            self.assertIsNone(data)
            self.assertIn("read-only", err)

        # no-commit: worktree create allowed, dirty handback writes unstaged receipt with tested_sha=null
        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "--mode", "no-commit", "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        wt_path = Path(wt["path"])
        (wt_path / "src/a.py").write_text("dirty = True\n", encoding="utf-8")
        rc, hb, _ = self.run_cli(repo, "--plan", plan_rel, "--mode", "no-commit", "handback", "t1")
        self.assertEqual(rc, 0)
        self.assertIsNone(hb["tested_sha"])
        self.assertFalse(hb["committed"])

        # merge refuses uncommitted tip
        rc, mg_refuse, _ = self.run_cli(repo, "--plan", plan_rel, "--mode", "no-commit", "merge", "t1")
        self.assertEqual(rc, 1)
        self.assertEqual(mg_refuse["status"], "uncommitted_receipt")

        # Commit worker work + full handback, then merge in no-commit leaves staged merge without committing
        git(wt_path, "add", "src/a.py")
        git(wt_path, "commit", "-m", "commit work")
        (wt_path / f"{plan_rel}/receipts/tasks/t1.json").unlink()
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "handback", "t1")[0], 0)

        rc, mg_nc, _ = self.run_cli(repo, "--plan", plan_rel, "--mode", "no-commit", "merge", "t1")
        self.assertEqual(rc, 0)
        self.assertEqual(mg_nc["status"], "staged_merge")

        # verify-milestone refuses pending MERGE_HEAD
        rc, vm_pend, _ = self.run_cli(repo, "--plan", plan_rel, "--mode", "no-commit", "verify-milestone", "m1")
        self.assertEqual(rc, 1)
        self.assertEqual(vm_pend["status"], "pending_merge")

    def test_failing_check_writes_no_repo_receipt_and_private_log_and_kills_grandchild(self):
        plan = make_plan()
        directory = tempfile.TemporaryDirectory(prefix="impl-timeout-")
        self.addCleanup(directory.cleanup)
        ready = Path(directory.name) / "child-ready"
        delayed = Path(directory.name) / "child-finished"
        child = (
            "import sys, time; from pathlib import Path; "
            "Path(sys.argv[1]).touch(); time.sleep(3); Path(sys.argv[2]).touch()"
        )
        launch = (
            "import subprocess, sys, time; "
            "subprocess.Popen([sys.executable, '-c', *sys.argv[1:]]); time.sleep(5)"
        )
        plan["tasks"][0]["required_checks"] = [
            {
                "id": "hang",
                "runner": "local",
                "cmd": [sys.executable, "-c", launch, child, str(ready), str(delayed)],
                "cwd": ".",
                "timeout_seconds": 1,
            }
        ]
        repo = self.make_repo(plan)
        plan_rel = "brain/plans/demo-plan"

        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        wt_path = Path(wt["path"])

        t0 = time.monotonic()
        rc, hb, _ = self.run_cli(repo, "--plan", plan_rel, "handback", "t1")
        elapsed = time.monotonic() - t0
        self.assertEqual(rc, 1)
        self.assertEqual(hb["status"], "checks_failed")
        self.assertTrue(hb["checks"][0]["timed_out"])
        self.assertLess(elapsed, 10)
        self.assertTrue(ready.is_file(), "the grandchild must start before the timeout")
        # Even a surviving grandchild exits by itself and can only write to this
        # disposable directory. Give it enough time to reach its delayed write.
        time.sleep(max(0, 4 - elapsed))
        self.assertFalse(delayed.exists(), "the grandchild survived the timed-out check")
        # Must write NOTHING inside repo tree
        self.assertEqual(git(wt_path, "status", "--porcelain"), "")
        log_path = Path(hb["checks"][0]["log_path"])
        self.addCleanup(log_path.parent.rmdir)
        self.addCleanup(log_path.unlink)
        self.assertTrue(log_path.is_file())
        self.assertEqual(stat.S_IMODE(log_path.stat().st_mode), 0o600)

    @staticmethod
    def isolated_implementation():
        spec = importlib.util.spec_from_file_location("execplan_implement", CLI)
        implement = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(implement)
        return implement

    def test_windows_check_job_owns_the_tree_before_launch_and_after_wrapper_exit(self):
        import ctypes

        implement = self.isolated_implementation()
        api = mock.Mock()
        api.CreateJobObjectW.return_value = 123
        api.OpenProcess.return_value = 456
        completed = subprocess.TimeoutExpired(["check"], 2)
        proc = mock.Mock(pid=42, returncode=0)
        proc.communicate.side_effect = [completed, (b"check output\n", None)]

        def set_limits(handle, info_class, data, size):
            self.assertEqual(handle, 123)
            self.assertEqual(info_class, 9)
            limits = data._obj
            self.assertEqual(limits.basic.flags, 0x00002000)
            self.assertEqual(size, ctypes.sizeof(limits))
            return True

        api.SetInformationJobObject.side_effect = set_limits
        with mock.patch.object(ctypes, "WinDLL", return_value=api, create=True):
            with mock.patch.object(ctypes, "WinError", return_value=OSError("Windows error"), create=True):
                job = implement._WindowsCheckJob()
        with mock.patch.object(implement.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, create=True):
            with mock.patch.object(implement.subprocess, "Popen", return_value=proc) as launch:
                observed = implement._start_windows_check(["synthetic-check"], REPO_ROOT, job)
                self.assertIs(observed, proc)
        self.assertEqual(launch.call_args.args[0][-2:], [str(REPO_ROOT), "synthetic-check"])
        self.assertNotIn("cwd", launch.call_args.kwargs)
        self.assertEqual(launch.call_args.kwargs["stdin"], subprocess.PIPE)
        self.assertEqual(launch.call_args.kwargs["creationflags"], 512)
        self.assertIn("cwd=sys.argv[1], stdin=subprocess.DEVNULL", implement._WINDOWS_CHECK_WRAPPER)
        api.AssignProcessToJobObject.assert_called_once_with(123, 456)
        api.CloseHandle.assert_called_once_with(456)
        proc.communicate.assert_not_called()

        # The supervisor exited but inherited pipes remain open. Closing its
        # job still terminates descendants, independently of the supervisor PID.
        with mock.patch.object(implement.signal, "CTRL_BREAK_EVENT", 1, create=True):
            output = implement._finish_timed_out_check(proc, job)
        self.assertEqual(output, b"check output\n")
        self.assertEqual(proc.communicate.call_args_list, [mock.call(timeout=2), mock.call(timeout=2)])
        self.assertEqual(api.CloseHandle.call_args_list, [mock.call(456), mock.call(123)])
        job.close()
        self.assertEqual(api.CloseHandle.call_count, 2)

    @unittest.skipUnless(os.name == "posix", "POSIX process-group timeout cleanup")
    def test_posix_timeout_kills_the_group_before_communicating(self):
        implement = self.isolated_implementation()
        cleanup = mock.Mock()
        proc = cleanup.proc
        proc.pid = 42
        proc.communicate.return_value = (b"partial output", None)
        with mock.patch.object(implement.os, "killpg", cleanup.killpg, create=True):
            with mock.patch.object(implement, "sleep", cleanup.sleep, create=True):
                output = implement._finish_timed_out_check(proc, None)
        self.assertEqual(output, b"partial output")
        self.assertEqual(cleanup.mock_calls, [
            mock.call.killpg(42, implement.signal.SIGTERM),
            mock.call.sleep(2),
            mock.call.killpg(42, implement.signal.SIGKILL),
            mock.call.proc.communicate(timeout=2),
        ])

    def test_unavailable_check_reports_failure_with_private_log(self):
        for command, cwd in [(["/nonexistent/execplan-check"], "."), ([sys.executable, "-V"], "missing-dir")]:
            with self.subTest(command=command, cwd=cwd):
                plan = make_plan()
                plan["tasks"][0]["required_checks"][0].update(cmd=command, cwd=cwd)
                repo = self.make_repo(plan)
                args = ("--plan", "brain/plans/demo-plan")
                rc, worktree, _ = self.run_cli(repo, *args, "worktree", "create", "t1")
                self.assertEqual(rc, 0)
                rc, result, stderr = self.run_cli(repo, *args, "handback", "t1")
                self.assertEqual(rc, 1)
                self.assertNotIn("Traceback", stderr)
                self.assertEqual(result["status"], "checks_failed")
                log = Path(result["checks"][0]["log_path"])
                self.addCleanup(log.parent.rmdir)
                self.addCleanup(log.unlink)
                self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(log.parent.stat().st_mode), 0o700)
                self.assertIn("Could not start check", log.read_text(encoding="utf-8"))
                self.assertEqual(git(Path(worktree["path"]), "status", "--porcelain"), "")

    def test_failing_check_uses_external_log_with_in_tree_temp_directory(self):
        plan = make_plan()
        plan["tasks"][0]["required_checks"][0]["cmd"] = [sys.executable, "-c", "raise SystemExit(1)"]
        repo = self.make_repo(plan)
        args = ("--plan", "brain/plans/demo-plan")
        rc, worktree, err = self.run_cli(repo, *args, "worktree", "create", "t1")
        self.assertEqual(rc, 0, err)
        worker = Path(worktree["path"]).resolve()
        in_tree_temp = worker / "tmp.ignored"
        in_tree_temp.mkdir()
        env = {**os.environ, "TMPDIR": str(in_tree_temp)}
        rc, result, err = self.run_cli(repo, *args, "handback", "t1", env=env)
        self.assertEqual(rc, 1, err)
        self.assertEqual(result["status"], "checks_failed", result)
        log = Path(result["checks"][0]["log_path"]).resolve()
        self.addCleanup(log.parent.rmdir)
        self.addCleanup(log.unlink)
        self.assertFalse(log.is_relative_to(worker))
        self.assertFalse(log.is_relative_to(repo.resolve()))
        self.assertEqual(git(worker, "status", "--porcelain"), "")

    def test_checks_that_modify_committed_files_cannot_issue_passing_receipts(self):
        mutate = [sys.executable, "-c", "from pathlib import Path; Path('src/a.py').write_text('v = 1\\n')"]
        for phase in ("handback", "verify-milestone"):
            with self.subTest(phase=phase):
                plan = make_plan()
                owner = plan["tasks"][0] if phase == "handback" else plan["milestones"][0]
                owner["required_checks"][0]["cmd"] = mutate
                repo = self.make_repo(plan)
                plan_rel = "brain/plans/demo-plan"
                args = ("--plan", plan_rel)
                rc, worktree, _ = self.run_cli(repo, *args, "worktree", "create", "t1")
                self.assertEqual(rc, 0)
                if phase == "handback":
                    command = ("handback", "t1")
                    root = Path(worktree["path"])
                    receipt = root / plan_rel / "receipts/tasks/t1.json"
                else:
                    self.handback_and_merge(repo, "t1", *args)
                    command = ("verify-milestone", "m1")
                    root = repo
                    receipt = root / plan_rel / "receipts/milestones/m1.json"
                head = git(root, "rev-parse", "HEAD")
                rc, result, stderr = self.run_cli(repo, *args, *command)
                self.assertEqual(rc, 1, (result, stderr))
                self.assertEqual(result["status"], "checks_failed")
                log = Path(result["checks"][0]["log_path"])
                self.addCleanup(log.parent.rmdir)
                self.addCleanup(log.unlink)
                self.assertIn("changed the checkout", log.read_text(encoding="utf-8"))
                self.assertEqual(git(root, "rev-parse", "HEAD"), head)
                self.assertFalse(receipt.exists())

    def test_worktree_reuse_diverged_reset_and_ignored_preservation(self):
        repo = self.make_repo(make_plan())
        plan_rel = "brain/plans/demo-plan"
        # Switch to custom non-main branch first
        git(repo, "checkout", "-b", "feature/custom")
        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        self.assertEqual(wt["integration_branch"], "feature/custom")
        wt_path = Path(wt["path"])

        # Advance integration; clean 0-ahead worktree fast-forwards
        (repo / "README.md").write_text("hi\n", encoding="utf-8")
        git(repo, "add", "README.md")
        git(repo, "commit", "-m", "advance integration")
        rc, wt2, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        self.assertEqual(wt2["status"], "reused_worktree")

        # Dirty worktree + ignored file -> diverged without --reset, reset preserves ignored file
        (wt_path / "keep.ignored").write_text("precious\n", encoding="utf-8")
        (wt_path / "dirty.txt").write_text("dirty\n", encoding="utf-8")
        rc, wt3, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 1)
        self.assertEqual(wt3["status"], "worktree_exists_diverged")

        (repo / ".gitignore").write_text("other.ignored\n", encoding="utf-8")
        git(repo, "commit", "-am", "update integration ignore rules")
        rc, wt4, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1", "--reset")
        self.assertEqual(rc, 0)
        self.assertEqual(wt4["status"], "reset_worktree")
        self.assertEqual((wt_path / "keep.ignored").read_text(encoding="utf-8"), "precious\n")
        self.assertFalse((wt_path / "dirty.txt").exists())

    def test_symlink_escape_and_post_tested_tamper_and_replacement_approval_gate(self):
        repo = self.make_repo(make_plan(with_ci=True, with_replacement=True))
        plan_rel = "brain/plans/demo-plan"

        # Promotion task t3-promote cannot be created before prerequisites & approval
        rc, blocked, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3-promote")
        self.assertEqual(rc, 1)
        self.assertEqual(blocked["status"], "not_ready")

        # Symlink escape in t1-cand
        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1-cand")
        self.assertEqual(rc, 0)
        wt_path = Path(wt["path"])
        (wt_path / "src/cand.py").symlink_to("/etc/passwd")
        git(wt_path, "add", "src/cand.py")
        git(wt_path, "commit", "-m", "add escaping symlink")
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "handback", "t1-cand")[0], 0)
        rc, mg, _ = self.run_cli(repo, "--plan", plan_rel, "merge", "t1-cand")
        self.assertEqual(rc, 1)
        self.assertEqual(mg["status"], "symlink_violation")

        # Fix symlink, handback, then tamper after tested_sha
        (wt_path / "src/cand.py").unlink()
        (wt_path / "src/cand.py").write_text("ok = True\n", encoding="utf-8")
        git(wt_path, "add", "src/cand.py")
        git(wt_path, "commit", "-m", "real file")
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "handback", "t1-cand")[0], 0)
        (wt_path / "src/cand.py").write_text("tampered = True\n", encoding="utf-8")
        git(wt_path, "add", "src/cand.py")
        git(wt_path, "commit", "-m", "tamper after receipt")
        rc, mg2, _ = self.run_cli(repo, "--plan", plan_rel, "merge", "t1-cand")
        self.assertEqual(rc, 1)
        self.assertEqual(mg2["status"], "post_tested_tamper")

    def test_crash_recovery_handback_and_concurrent_lock(self):
        repo = self.make_repo(make_plan())
        plan_rel = "brain/plans/demo-plan"
        rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)
        wt_path = Path(wt["path"])
        (wt_path / "src/a.py").write_text("v = 5\n", encoding="utf-8")
        git(wt_path, "add", "src/a.py")
        git(wt_path, "commit", "-m", "work")
        wt_head = git(wt_path, "rev-parse", "HEAD")
        base_sha = git(wt_path, "merge-base", wt_head, "execplan/integration/demo-plan")

        # Simulate crash after writing passing receipt before commit
        rec_path = wt_path / plan_rel / "receipts/tasks/t1.json"
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        rec_path.write_text(
            json.dumps({
                "schema_version": 1,
                "kind": "task",
                "task_id": "t1",
                "base_sha": base_sha,
                "tested_sha": wt_head,
                "dirty": False,
                "outputs": ["src/a.py"],
                "checks": [
                    {
                        "id": "t1-check",
                        "runner": "local",
                        "cmd": [sys.executable, "-c", "print('t1 ok')"],
                        "exit_code": 0,
                        "timed_out": False,
                        "outcome": "pass",
                        "summary": "t1 ok",
                        "log_path": None,
                    }
                ],
                "outcome": "pass",
                "recorded_at": "2026-12-02T00:00:00Z",
            }),
            encoding="utf-8",
        )
        rc, hb, _ = self.run_cli(repo, "--plan", plan_rel, "handback", "t1")
        self.assertEqual(rc, 0)
        self.assertEqual(hb["status"], "recovered_handback")

        # Concurrent merge calls serialize cleanly via advisory lock
        results: list[tuple[int, dict | None]] = []

        def _worker():
            r, d, _ = self.run_cli(repo, "--plan", plan_rel, "merge", "t1")
            results.append((r, d))

        th1 = threading.Thread(target=_worker)
        th2 = threading.Thread(target=_worker)
        th1.start()
        th2.start()
        th1.join()
        th2.join()
        statuses = sorted(d["status"] for _, d in results if d)
        self.assertEqual(statuses, ["already_merged", "merged"])

    def test_multi_terminal_dag_progression_and_diverged_orphan_branch(self):
        plan = {
            "schema_version": 1,
            "slug": "dag-plan",
            "title": "Multi-Terminal DAG Plan",
            "milestones": [
                {"id": "m1", "title": "Base", "prerequisites": [], "required_checks": []},
                {"id": "m2", "title": "Branch A", "prerequisites": ["m1"], "required_checks": []},
                {"id": "m3", "title": "Branch B", "prerequisites": ["m1"], "required_checks": []},
            ],
            "tasks": [
                {
                    "id": "t1", "milestone": "m1", "title": "Base task", "prerequisites": [],
                    "write_scope": ["src/a.py"], "outputs": ["src/a.py"], "required_checks": [],
                    "decision_refs": ["DEC-01"], "brief_file": None, "stop_condition": "Done",
                },
                {
                    "id": "t2", "milestone": "m2", "title": "Branch A task", "prerequisites": ["t1"],
                    "write_scope": ["src/b.py"], "outputs": ["src/b.py"], "required_checks": [],
                    "decision_refs": ["DEC-01"], "brief_file": None, "stop_condition": "Done",
                },
                {
                    "id": "t3", "milestone": "m3", "title": "Branch B task", "prerequisites": ["t1"],
                    "write_scope": ["src/c.py"], "outputs": ["src/c.py"], "required_checks": [],
                    "decision_refs": ["DEC-01"], "brief_file": None, "stop_condition": "Done",
                },
            ],
            "replacement": None,
        }
        repo = self.make_repo(plan)
        plan_rel = "brain/plans/demo-plan"

        rc, wt1, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t1")
        self.assertEqual(rc, 0)

        # verify-milestone m2 blocked before m1 is met
        rc, vm_blocked, _ = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2")
        self.assertEqual(rc, 1)
        self.assertEqual(vm_blocked["status"], "prerequisite_milestone_open")

        # Complete t1 and verify m1
        (Path(wt1["path"]) / "src/a.py").write_text("a = 1\n", encoding="utf-8")
        git(Path(wt1["path"]), "add", "src/a.py")
        git(Path(wt1["path"]), "commit", "-m", "t1")
        self.handback_and_merge(repo, "t1", "--plan", plan_rel)
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1")[0], 0)

        # A review fix in m1's scope requires re-verification before dependent work.
        (repo / "src/a.py").write_text("a = 2\n", encoding="utf-8")
        git(repo, "commit", "-am", "review fix in m1 scope")
        rc, blocked, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t2")
        self.assertEqual((rc, blocked["status"]), (1, "not_ready"))
        rc, blocked, _ = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2")
        self.assertEqual((rc, blocked["status"]), (1, "prerequisite_milestone_open"))
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1")[0], 0)

        # Complete t2 and merge; frontier must keep m1 met and report m2 in milestone_ready
        rc, wt2, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t2")
        self.assertEqual(rc, 0)
        (Path(wt2["path"]) / "src/b.py").write_text("b = 1\n", encoding="utf-8")
        git(Path(wt2["path"]), "add", "src/b.py")
        git(Path(wt2["path"]), "commit", "-m", "t2")
        self.handback_and_merge(repo, "t2", "--plan", plan_rel)

        rc, fr, _ = self.run_cli(repo, "--plan", plan_rel, "frontier")
        self.assertEqual(rc, 0)
        self.assertIn("m2", fr["milestone_ready"])
        self.assertNotIn("m1", fr["milestone_ready"])
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2")[0], 0)

        # Complete t3 -> merges code after m2 was verified -> closeout must require m2 re-verify as terminal milestone
        rc, wt3, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3")
        self.assertEqual(rc, 0)
        (Path(wt3["path"]) / "src/c.py").write_text("c = 1\n", encoding="utf-8")
        git(Path(wt3["path"]), "add", "src/c.py")
        git(Path(wt3["path"]), "commit", "-m", "t3")
        # Test diverged orphan branch (remove worktree dir, keep ahead branch)
        git(repo, "worktree", "remove", wt3["path"])
        rc, div, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3")
        self.assertEqual(rc, 1)
        self.assertEqual(div["status"], "worktree_exists_diverged")
        # Reset restores worktree cleanly
        rc, wt3_reset, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3", "--reset")
        self.assertEqual(rc, 0)
        (Path(wt3_reset["path"]) / "src/c.py").write_text("c = 2\n", encoding="utf-8")
        git(Path(wt3_reset["path"]), "add", "src/c.py")
        git(Path(wt3_reset["path"]), "commit", "-m", "t3 final")
        self.handback_and_merge(repo, "t3", "--plan", plan_rel)
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m3")[0], 0)

        # Terminal milestone m2 is no longer code-tree-equivalent to HEAD -> closeout blocks until re-verified
        rc, cl_blk, _ = self.run_cli(repo, "--plan", plan_rel, "closeout")
        self.assertEqual(rc, 1)
        self.assertEqual(cl_blk["status"], "closeout_blocked")
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2")[0], 0)
        rc, cl_ok, _ = self.run_cli(repo, "--plan", plan_rel, "closeout")
        self.assertEqual(rc, 0)
        self.assertEqual(cl_ok["status"], "closed")

    def test_stale_milestone_blocks_transitive_dependents(self):
        plan = make_plan()
        for number in (2, 3):
            mid = f"m{number}"
            output = f"src/task{number}.py"
            plan["milestones"].append(dict(id=mid, title=mid, prerequisites=[f"m{number - 1}"], required_checks=[]))
            plan["tasks"].append(dict(plan["tasks"][0], id=f"t{number}", milestone=mid,
                                      write_scope=[output], outputs=[output], required_checks=[]))
        repo = self.make_repo(plan)
        args = ("--plan", "brain/plans/demo-plan")
        for number in (1, 2):
            tid = f"t{number}"
            rc, worktree, _ = self.run_cli(repo, *args, "worktree", "create", tid)
            self.assertEqual(rc, 0)
            if number == 2:
                root = Path(worktree["path"])
                (root / "src/task2.py").write_text("value = 2\n", encoding="utf-8")
                git(root, "add", "src/task2.py")
                git(root, "commit", "-m", "finish t2")
            self.handback_and_merge(repo, tid, *args)
            self.assertEqual(self.run_cli(repo, *args, "verify-milestone", f"m{number}")[0], 0)
        (repo / "src/a.py").write_text("v = 3\n", encoding="utf-8")
        git(repo, "commit", "-am", "review fix in m1 scope")
        rc, frontier, _ = self.run_cli(repo, *args, "frontier")
        self.assertEqual(rc, 0)
        self.assertEqual(frontier["milestone_ready"], ["m1"])
        self.assertFalse(frontier["dispatch_ready"])
        rc, blocked, _ = self.run_cli(repo, *args, "worktree", "create", "t3")
        self.assertEqual((rc, blocked["status"]), (1, "not_ready"))
        rc, blocked, _ = self.run_cli(repo, *args, "verify-milestone", "m3")
        self.assertEqual((rc, blocked["status"]), (1, "prerequisite_milestone_open"))
        self.assertEqual(self.run_cli(repo, *args, "verify-milestone", "m1")[0], 0)
        self.assertEqual(self.run_cli(repo, *args, "worktree", "create", "t3")[0], 0)

    def test_review_regressions_ownership_branch_approval_closeout_and_symlink(self):
        # 1. Pre-promotion manual approval on promotion's own milestone + array-order-independent frontier
        plan = {
            "schema_version": 1,
            "slug": "rev-plan",
            "title": "Review Regression Plan",
            "milestones": [
                # Dependent m2 intentionally listed BEFORE prerequisite m1
                {
                    "id": "m2", "title": "M2", "prerequisites": ["m1"],
                    "required_checks": [
                        {"id": "prom-approve", "runner": "manual", "description": "Owner approval"},
                        {"id": "promotion-unit", "runner": "local", "cmd": [sys.executable, "-c", "pass"]},
                        {"id": "security-signoff", "runner": "manual", "description": "Security sign-off"},
                    ],
                },
                {"id": "m1", "title": "M1", "prerequisites": [], "required_checks": []},
            ],
            "tasks": [
                {
                    "id": "t1-cand", "milestone": "m1", "title": "Cand", "prerequisites": [],
                    "write_scope": ["src/cand.py"], "outputs": ["src/cand.py"], "required_checks": [],
                    "decision_refs": ["DEC-01"], "brief_file": None, "stop_condition": "Done",
                },
                {
                    "id": "t2-cmp", "milestone": "m1", "title": "Cmp", "prerequisites": ["t1-cand"],
                    "write_scope": ["tests/cmp.py"], "outputs": ["tests/cmp.py"],
                    "required_checks": [{"id": "c", "runner": "local", "cmd": [sys.executable, "-c", "pass"]}],
                    "decision_refs": ["DEC-01"], "brief_file": None, "stop_condition": "Done",
                },
                {
                    "id": "t3-prom", "milestone": "m2", "title": "Promote", "prerequisites": ["t2-cmp"],
                    "write_scope": ["src/a.py"], "outputs": ["src/a.py"], "required_checks": [],
                    "decision_refs": ["DEC-01"], "brief_file": None, "stop_condition": "Done",
                },
            ],
            "replacement": {
                "probes": [],
                "original": ["src/a.py"],
                "candidate": {"task_id": "t1-cand", "paths": ["src/cand.py"]},
                "comparison": {"task_id": "t2-cmp"},
                "promotion": {"task_id": "t3-prom", "approval_check_id": "prom-approve"},
            },
        }
        repo = self.make_repo(plan)
        plan_rel = "brain/plans/demo-plan"

        # Complete t1-cand, t2-cmp, verify m1
        for tid, rel in (("t1-cand", "src/cand.py"), ("t2-cmp", "tests/cmp.py")):
            rc, wt, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", tid)
            self.assertEqual(rc, 0)
            p = Path(wt["path"]) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("ok = True\n", encoding="utf-8")
            git(Path(wt["path"]), "add", rel)
            git(Path(wt["path"]), "commit", "-m", tid)
            self.handback_and_merge(repo, tid, "--plan", plan_rel)
        self.assertEqual(self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m1")[0], 0)

        # Wrong --branch on merge/verify-milestone/closeout is rejected
        rc, wb, _ = self.run_cli(repo, "--plan", plan_rel, "--branch", "other", "verify-milestone", "m1")
        self.assertEqual(rc, 1)
        self.assertEqual(wb["status"], "wrong_integration_branch")

        # t3-prom is blocked until prom-approve is recorded on m2
        rc, blk, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3-prom")
        self.assertEqual(rc, 1)
        self.assertEqual(blk["status"], "not_ready")

        # A denial is visible even though the promotion task cannot merge yet.
        head = git(repo, "rev-parse", "HEAD")
        denial = json.dumps({"id": "prom-approve", "outcome": "fail", "tested_sha": head,
                             "ref": "denied-1", "summary": "denied"})
        rc, report, err = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2",
                                       "--record-json", denial)
        self.assertEqual(rc, 1, (report, err))
        rc, report, err = self.run_cli(repo, "--plan", plan_rel, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(report["milestones_failed"], [
            {"milestone_id": "m2", "tested_sha": head, "failed_checks": ["prom-approve"]}
        ])
        self.assertEqual(report["milestones_pending_external"], [
            {"milestone_id": "m2", "pending_checks": ["security-signoff"]}
        ])
        self.assertNotIn("m2", report["milestone_ready"])
        self.assertNotIn("t3-prom", [entry["task_id"] for entry in report["dispatch_ready"]])

        receipt_path = repo / plan_rel / "receipts/milestones/m2.json"
        original = receipt_path.read_bytes()
        invalid = json.loads(original)
        next(check for check in invalid["checks"] if check["id"] == "promotion-unit")["timed_out"] = True
        receipt_path.write_text(json.dumps(invalid))
        git(repo, "commit", "-am", "contradict pending local evidence")
        rc, report, err = self.run_cli(repo, "--plan", plan_rel, "frontier")
        self.assertEqual(rc, 0, err)
        self.assertEqual(report["milestones_failed"], [])
        self.assertEqual(report["milestones_pending_external"], [])
        receipt_path.write_bytes(original)
        git(repo, "commit", "-am", "restore genuine denial receipt")

        # Record pre-promotion manual approval on m2 while t3-prom is still unmerged
        head = git(repo, "rev-parse", "HEAD")
        rec = json.dumps({"id": "prom-approve", "outcome": "pass", "tested_sha": head, "ref": "ok-1", "summary": "approved"})
        rc, vm_pre, _ = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2", "--record-json", rec)
        self.assertEqual(rc, 0)
        self.assertEqual(vm_pre["status"], "open")
        self.assertEqual(vm_pre["pending_checks"], ["promotion-unit", "security-signoff"])
        author_status = json.loads(subprocess.check_output(
            [sys.executable, str(AUTHOR_CLI), "status", plan_rel, "--rev", "HEAD", "--json"],
            cwd=repo, text=True, timeout=15,
        ))
        self.assertEqual(author_status["malformed_receipts"], [])
        self.assertEqual(author_status["milestones"][0]["status"], "open")
        self.assertEqual(author_status["milestones"][0]["pending_checks"], ["promotion-unit", "security-signoff"])

        # Now t3-prom is unblocked! Also test foreign directory at worktree path is refused, not reset
        wt_conflict_path = repo.parent / f"{repo.name}.worktrees" / "rev-plan" / "t3-prom"
        wt_conflict_path.mkdir(parents=True)
        (wt_conflict_path / "foreign.txt").write_text("do not delete\n", encoding="utf-8")
        rc, conf, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3-prom", "--reset")
        self.assertEqual(rc, 1)
        self.assertEqual(conf["status"], "worktree_path_conflict")
        self.assertTrue((wt_conflict_path / "foreign.txt").is_file())
        (wt_conflict_path / "foreign.txt").unlink()
        wt_conflict_path.rmdir()

        # Create real t3-prom worktree, test symlink receipt dir refusal on handback
        rc, wt3, _ = self.run_cli(repo, "--plan", plan_rel, "worktree", "create", "t3-prom")
        self.assertEqual(rc, 0)
        wt3_path = Path(wt3["path"])
        (wt3_path / "src/a.py").write_text("v = 2\n", encoding="utf-8")
        git(wt3_path, "add", "src/a.py")
        git(wt3_path, "commit", "-m", "promote")
        outside_dir = repo.parent / "outside-receipts"
        outside_dir.mkdir()
        sym_target = wt3_path / plan_rel / "receipts/tasks/t3-prom.json"
        sym_target.symlink_to(outside_dir / "escape.json")
        rc_sym, _, err_sym = self.run_cli(repo, "--plan", plan_rel, "--mode", "no-commit", "handback", "t3-prom")
        self.assertEqual(rc_sym, 2)
        self.assertIn("symlink", err_sym)
        sym_target.unlink()

        # Finish t3-prom, check array-order-independent frontier reports m2 ready, verify m2
        self.handback_and_merge(repo, "t3-prom", "--plan", plan_rel)
        rc, fr, _ = self.run_cli(repo, "--plan", plan_rel, "frontier")
        self.assertEqual(rc, 0)
        self.assertIn("m2", fr["milestone_ready"])
        head2 = git(repo, "rev-parse", "HEAD")
        rec2 = json.dumps({"id": "prom-approve", "outcome": "pass", "tested_sha": head2, "ref": "ok-2", "summary": "approved"})
        signoff = json.dumps({"id": "security-signoff", "outcome": "pass", "tested_sha": head2,
                              "ref": "security-ok"})
        rc, result, err = self.run_cli(repo, "--plan", plan_rel, "verify-milestone", "m2",
                                       "--record-json", rec2, "--record-json", signoff)
        self.assertEqual(rc, 0, (result, err))
        self.assertEqual(result["status"], "met")

        # Deleting a task receipt must block closeout (not be masked by code-tree equivalence)
        git(repo, "rm", f"{plan_rel}/receipts/tasks/t3-prom.json")
        git(repo, "commit", "-m", "delete task receipt")
        rc, cl_blk, _ = self.run_cli(repo, "--plan", plan_rel, "closeout")
        self.assertEqual(rc, 1)
        self.assertEqual(cl_blk["status"], "closeout_blocked")


if __name__ == "__main__":
    unittest.main()
