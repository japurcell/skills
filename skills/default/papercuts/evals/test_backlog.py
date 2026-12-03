#!/usr/bin/env python3
"""Public CLI tests for the papercuts backlog resolver."""

import json
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "backlog.py"


class BacklogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=SCRIPT.parents[4])
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.home.mkdir()
        self.config = self.home / "config"
        self.env = {**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.config)}
        self.settings = self.config / "papercuts" / "settings.json"

    def run_cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=env or self.env, text=True, capture_output=True, timeout=10,
        )

    def result(self, proc, code):
        self.assertEqual(proc.returncode, code, proc.stderr)
        self.assertEqual(proc.stderr, "")
        return json.loads(proc.stdout)

    def candidate(self, relative):
        root = self.home / relative
        (root / ".git").mkdir(parents=True)
        (root / "skills" / "default").mkdir(parents=True)
        path = root / "brain" / "todos.md"
        path.parent.mkdir(parents=True)
        path.write_text("# Todos\n", encoding="utf-8")
        return path.resolve()

    def save_raw(self, text):
        self.settings.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.settings.write_text(text, encoding="utf-8")

    def test_concurrent_proposals_conflict_and_regeneration_preserves_ids(self):
        target = self.home / "todos.md"
        initial = b"\xef\xbb\xbf# Todos\r\n\r\n<!-- next-id: 1 -->\r\n"
        target.write_bytes(initial)
        target.chmod(0o640)
        snapshot = self.result(self.run_cli("snapshot", "--path", str(target)), 0)
        self.assertEqual(snapshot["text"].encode("utf-8"), initial)
        proposals = []
        for label in ("first", "second"):
            proposal = self.home / (label + ".md")
            proposal.write_bytes(initial.replace(b"next-id: 1", b"next-id: 2")
                                 + f"- [ ] 1 {label}\r\n".encode())
            proposals.append(proposal)
        processes = [subprocess.Popen(
            [sys.executable, str(SCRIPT), "apply", "--path", str(target),
             "--expected-sha256", snapshot["sha256"], "--replacement", str(proposal),
             "--mode", "write"], env=self.env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True) for proposal in proposals]
        results = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(stderr, "")
            results.append((process.returncode, json.loads(stdout)))
        self.assertEqual(sorted((code, result["status"]) for code, result in results),
                         [(0, "written"), (1, "conflict")])
        winner = next(i for i, (code, _) in enumerate(results) if code == 0)
        loser = 1 - winner
        current = self.result(self.run_cli("snapshot", "--path", str(target)), 0)
        self.assertEqual(results[loser][1]["sha256"], current["sha256"])
        replacement = current["text"].replace("next-id: 2", "next-id: 3")
        replacement += f"- [ ] 2 {('first', 'second')[loser]}\r\n"
        proposals[loser].write_bytes(replacement.encode("utf-8"))
        args = ("apply", "--path", str(target), "--expected-sha256", current["sha256"],
                "--replacement", str(proposals[loser]), "--mode", "write")
        self.assertEqual(self.result(self.run_cli(*args), 0)["status"], "written")
        self.assertEqual(self.result(self.run_cli(*args), 0)["status"], "unchanged")
        self.assertEqual(target.read_bytes(), replacement.encode("utf-8"))
        self.assertIn(b"1 " + (b"first" if winner == 0 else b"second"), target.read_bytes())
        self.assertIn(b"next-id: 3", target.read_bytes())
        self.assertEqual(target.stat().st_mode & 0o777, 0o640)

    def test_publication_validation_and_read_only_snapshot(self):
        target = self.home / "todos.md"
        target.write_bytes(b"before\r\n")
        proposal = self.home / "proposal.md"
        proposal.write_bytes(b"after\r\n")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        args = ("apply", "--path", str(target), "--expected-sha256", digest,
                "--replacement", str(proposal))
        before = set(self.home.iterdir())
        snap = self.result(self.run_cli("snapshot", "--path", str(target)), 0)
        self.assertEqual((snap["text"], snap["sha256"]), ("before\r\n", digest))
        self.assertEqual(set(self.home.iterdir()), before)
        for bad in (args, args + ("--mode", "read-only"),
                    ("apply", "--path", str(target), "--expected-sha256", "z" * 64,
                     "--replacement", str(proposal), "--mode", "write"),
                    ("snapshot", "--path", "relative.md"),
                    ("apply", "--path", "relative.md", "--expected-sha256", digest,
                     "--replacement", str(proposal), "--mode", "write")):
            proc = self.run_cli(*bad)
            self.assertEqual(proc.returncode, 2, bad)
            self.assertEqual(proc.stdout, "")
            self.assertTrue(proc.stderr)
        self.assertEqual(set(self.home.iterdir()), before)
        proposal.write_bytes(b"\xff")
        result = self.result(self.run_cli(*args, "--mode", "write"), 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("UTF-8", result["message"])
        proposal.unlink()
        self.assertEqual(self.result(self.run_cli(*args, "--mode", "write"), 1)["status"], "unavailable")
        target.write_bytes(b"\xff")
        self.assertEqual(self.result(self.run_cli("snapshot", "--path", str(target)), 1)["status"], "unavailable")
        self.assertFalse((self.home / ".todos.md.papercuts.lock").exists())

    def test_publication_rejects_unsafe_targets_and_companions(self):
        if os.name != "posix":
            self.skipTest("POSIX filesystem safety required")
        target = self.home / "todos.md"
        target.write_text("before")
        proposal = self.home / "proposal.md"
        proposal.write_text("after")
        digest = hashlib.sha256(b"before").hexdigest()
        def apply(path):
            return self.result(self.run_cli(
                "apply", "--path", str(path), "--expected-sha256", digest,
                "--replacement", str(proposal), "--mode", "write"), 1)
        alias = self.home / "alias"
        alias.symlink_to(target)
        self.assertEqual(self.result(self.run_cli("snapshot", "--path", str(alias)), 1)["status"], "unavailable")
        self.assertEqual(apply(alias)["status"], "unavailable")
        alias.unlink()
        alias.symlink_to(self.home, target_is_directory=True)
        self.assertEqual(apply(alias / target.name)["status"], "unavailable")
        alias.unlink()
        os.link(target, alias)
        self.assertEqual(apply(target)["status"], "unavailable")
        self.assertEqual(target.read_text(), "before")
        alias.unlink()
        for kind in ("lock", "pending"):
            companion = self.home / (".todos.md.papercuts." + kind)
            for unsafe in ("symlink", "hardlink", "permissions", "fifo"):
                with self.subTest(kind=kind, unsafe=unsafe):
                    if unsafe == "symlink":
                        companion.symlink_to(proposal)
                    elif unsafe == "hardlink":
                        os.link(proposal, companion)
                    elif unsafe == "fifo":
                        os.mkfifo(companion)
                    else:
                        companion.write_text("unsafe")
                        companion.chmod(0o666)
                    self.assertEqual(apply(target)["status"], "unavailable")
                    self.assertTrue(companion.exists() or companion.is_symlink())
                    self.assertEqual(proposal.read_text(), "after")
                    self.assertEqual(target.read_text(), "before")
                    companion.unlink()
        self.home.chmod(0o777)
        self.assertEqual(apply(target)["status"], "unavailable")
        self.home.chmod(0o700)

    def test_publication_help_outside_checkout_is_read_only(self):
        before = set(self.home.iterdir())
        for args in (("--help",), ("resolve", "--help"), ("snapshot", "--help"),
                     ("apply", "--help")):
            proc = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.home,
                                  env={**self.env, "XDG_CONFIG_HOME": "invalid"},
                                  capture_output=True, text=True, timeout=10)
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            for term in ("--mode", "--set", "--path", "--expected-sha256", "--replacement",
                         "stdout", "stderr", "conflict", "141", "130", "143", "cooperating"):
                self.assertIn(term, proc.stdout)
        self.assertEqual(set(self.home.iterdir()), before)

    def test_publication_refuses_wrong_owner(self):
        if os.name != "posix":
            self.skipTest("POSIX ownership required")
        target, proposal = self.home / "todos.md", self.home / "proposal.md"
        target.write_text("before")
        proposal.write_text("after")
        digest = hashlib.sha256(b"before").hexdigest()
        hook = self.home / "sitecustomize.py"
        hook.write_text(
            "import os\n"
            "from pathlib import Path\n"
            "real = Path.lstat\n"
            "def lstat(path, *args, **kwargs):\n"
            "    info = real(path, *args, **kwargs)\n"
            "    if str(path) == os.environ['TEST_WRONG_OWNER']:\n"
            "        values = list(info); values[4] = os.getuid() + 1\n"
            "        return os.stat_result(values)\n"
            "    return info\n"
            "Path.lstat = lstat\n")
        args = ("apply", "--path", str(target), "--expected-sha256", digest,
                "--replacement", str(proposal), "--mode", "write")
        for path in (target, self.home / ".todos.md.papercuts.lock",
                     self.home / ".todos.md.papercuts.pending"):
            if path != target:
                path.write_text("opaque")
                path.chmod(0o600)
            env = {**self.env, "PYTHONPATH": str(self.home), "TEST_WRONG_OWNER": str(path)}
            result = self.result(self.run_cli(*args, env=env), 1)
            self.assertIn("owned", result["message"])
            self.assertEqual(target.read_text(), "before")
            if path != target:
                self.assertEqual(path.read_text(), "opaque")
                path.unlink()

    def test_publication_crash_recovery_and_live_lock(self):
        if os.name != "posix":
            self.skipTest("POSIX locking required")
        target, proposal = self.home / "todos.md", self.home / "proposal.md"
        target.write_text("before")
        target.chmod(0o640)
        proposal.write_text("after")
        digest = hashlib.sha256(b"before").hexdigest()
        args = ("apply", "--path", str(target), "--expected-sha256", digest,
                "--replacement", str(proposal), "--mode", "write")
        hook, ready = self.home / "sitecustomize.py", self.home / "ready"
        hook.write_text(
            "import os, time\n"
            "real_fsync, real_replace = os.fsync, os.replace\n"
            "def pause():\n"
            "    open(os.environ['TEST_READY'], 'w').close()\n"
            "    while True: time.sleep(1)\n"
            "def fsync(fd):\n"
            "    if os.environ['TEST_POINT'] == 'before': pause()\n"
            "    return real_fsync(fd)\n"
            "def replace(*args, **kwargs):\n"
            "    result = real_replace(*args, **kwargs)\n"
            "    if os.environ['TEST_POINT'] == 'after': pause()\n"
            "    return result\n"
            "os.fsync, os.replace = fsync, replace\n")
        pending = self.home / ".todos.md.papercuts.pending"
        for point in ("before", "after"):
            target.write_text("before")
            env = {**self.env, "PYTHONPATH": str(self.home),
                   "TEST_READY": str(ready), "TEST_POINT": point}
            proc = subprocess.Popen([sys.executable, str(SCRIPT), *args], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists(), point)
                if point == "before":
                    self.assertTrue(pending.exists())
                    start = time.monotonic()
                    result = self.result(self.run_cli(*args), 1)
                    self.assertIn("lock", result["message"])
                    self.assertLess(time.monotonic() - start, 7)
                    self.assertTrue(pending.exists())
                proc.kill()
                proc.communicate(timeout=10)
                self.assertEqual(target.read_text(), "before" if point == "before" else "after")
                self.assertEqual(self.result(self.run_cli(*args), 0)["status"],
                                 "written" if point == "before" else "unchanged")
                self.assertFalse(pending.exists())
                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()
                ready.unlink(missing_ok=True)

    def test_publication_signals_and_uncertain_directory_sync(self):
        if os.name != "posix":
            self.skipTest("POSIX signals and directory fsync required")
        target, proposal = self.home / "todos.md", self.home / "proposal.md"
        target.write_text("before")
        proposal.write_text("after")
        digest = hashlib.sha256(b"before").hexdigest()
        args = ("apply", "--path", str(target), "--expected-sha256", digest,
                "--replacement", str(proposal), "--mode", "write")
        hook, ready = self.home / "sitecustomize.py", self.home / "ready"
        hook.write_text(
            "import os, stat, time\n"
            "real = os.fsync\n"
            "def fsync(fd):\n"
            "    if os.environ.get('TEST_PAUSE') and not stat.S_ISDIR(os.fstat(fd).st_mode):\n"
            "        open(os.environ['TEST_READY'], 'w').close()\n"
            "        while True: time.sleep(1)\n"
            "    if os.environ.get('TEST_FAIL') and stat.S_ISDIR(os.fstat(fd).st_mode):\n"
            "        raise OSError('injected directory fsync failure')\n"
            "    return real(fd)\n"
            "os.fsync = fsync\n")
        for sig, code in ((signal.SIGINT, 130), (signal.SIGTERM, 143)):
            env = {**self.env, "PYTHONPATH": str(self.home),
                   "TEST_PAUSE": "1", "TEST_READY": str(ready)}
            proc = subprocess.Popen([sys.executable, str(SCRIPT), *args], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                proc.send_signal(sig)
                stdout, stderr = proc.communicate(timeout=10)
                self.assertEqual((proc.returncode, stdout, stderr), (code, b"", b""))
                self.assertEqual(target.read_text(), "before")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()
                ready.unlink(missing_ok=True)
        env = {**self.env, "PYTHONPATH": str(self.home), "TEST_FAIL": "1"}
        result = self.result(self.run_cli(*args, env=env), 1)
        self.assertIn("may have succeeded", result["message"])
        self.assertEqual(self.result(self.run_cli("snapshot", "--path", str(target)), 0)["text"], "after")
        self.assertEqual(self.result(self.run_cli(*args), 0)["status"], "unchanged")

    def test_help_documents_contract(self):
        for args in (("--help",), ("resolve", "--help")):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, "")
            for term in ("--mode", "--set", "stdout", "stderr", "130", "143"):
                self.assertIn(term, proc.stdout)

    def test_unique_candidate_is_saved_and_reused(self):
        target = self.candidate("dev/personal/my-skills")
        first = self.result(self.run_cli("resolve", "--mode", "write"), 0)
        self.assertEqual((first["status"], first["path"], first["source"]),
                         ("resolved", str(target), "discovered"))
        self.assertEqual(json.loads(self.settings.read_text()), {"backlog": str(target)})
        original = self.settings.read_bytes()
        second = self.result(self.run_cli("resolve", "--mode", "write"), 0)
        self.assertEqual((second["path"], second["source"]), (str(target), "saved"))
        self.assertEqual(self.settings.read_bytes(), original)

    def test_read_only_discovery_does_not_write(self):
        target = self.candidate("src/my-skills")
        result = self.result(self.run_cli("resolve"), 0)
        self.assertEqual((result["path"], result["source"]), (str(target), "discovered"))
        self.assertFalse(self.settings.exists())

    def test_no_candidate_and_ambiguity_request_input_without_writing(self):
        result = self.result(self.run_cli("resolve", "--mode", "write"), 1)
        self.assertEqual(result["status"], "needs_input")
        self.assertEqual(result["candidates"], [])
        a = self.candidate("dev/one")
        b = self.candidate("projects/two")
        result = self.result(self.run_cli("resolve", "--mode", "write"), 1)
        self.assertEqual(result["status"], "needs_input")
        self.assertEqual(result["candidates"], sorted([str(a), str(b)]))
        self.assertFalse(self.settings.exists())

    def test_explicit_path_can_be_arbitrary_existing_file_and_changes_config(self):
        target = self.home / "notes with spaces.md"
        target.write_text("# Feedback\n", encoding="utf-8")
        result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(target)), 0)
        self.assertEqual((result["source"], result["path"]), ("provided", str(target.resolve())))
        self.assertEqual(json.loads(self.settings.read_text()), {"backlog": str(target.resolve())})

    def test_set_requires_write_mode_and_absolute_path(self):
        target = self.candidate("dev/one")
        for args in (("resolve", "--set", str(target)),
                     ("resolve", "--mode", "write", "--set", "relative.md")):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertTrue(proc.stderr)
        self.assertFalse(self.settings.exists())

    def test_missing_set_target_is_domain_failure_and_does_not_write(self):
        missing = self.home / "missing.md"
        result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(missing)), 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(self.settings.exists())

    def test_explicit_choice_replaces_a_stale_saved_path(self):
        target = self.candidate("dev/other")
        self.save_raw(json.dumps({"backlog": str(self.home / "missing.md")}))
        result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(target)), 0)
        self.assertEqual((result["source"], result["path"]), ("provided", str(target)))
        self.assertEqual(json.loads(self.settings.read_text()), {"backlog": str(target)})

    def test_non_regular_backlog_is_rejected_without_blocking(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO support required")
        target = self.home / "queue"
        os.mkfifo(target)
        result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(target)), 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(self.settings.exists())

    def test_default_settings_path_without_xdg(self):
        target = self.candidate("src/one")
        env = self.env.copy()
        env.pop("XDG_CONFIG_HOME")
        self.result(self.run_cli("resolve", "--mode", "write", env=env), 0)
        settings = self.home / ".config" / "papercuts" / "settings.json"
        self.assertEqual(json.loads(settings.read_text()), {"backlog": str(target)})

    def test_stale_saved_path_never_falls_back_to_other_candidate(self):
        existing = self.candidate("dev/other")
        missing = self.home / "missing.md"
        self.save_raw(json.dumps({"backlog": str(missing)}))
        before = self.settings.read_bytes()
        result = self.result(self.run_cli("resolve", "--mode", "write"), 1)
        self.assertEqual((result["status"], result["path"]), ("unavailable", str(missing)))
        self.assertNotEqual(result.get("path"), str(existing))
        self.assertEqual(self.settings.read_bytes(), before)

    def test_invalid_and_duplicate_config_is_not_overwritten(self):
        for text in ('{"backlog":', '{"backlog":"/a","backlog":"/b"}',
                     '{"backlog": 1}', '{"backlog": "/a", "extra": 1}',
                     "[" * 12000 + "]" * 12000):
            with self.subTest(text=text[:40]):
                self.save_raw(text)
                proc = self.run_cli("resolve", "--mode", "write")
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertTrue(proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(self.settings.read_text(), text)

    def test_rejects_symlinked_settings_file_and_directory(self):
        target = self.candidate("dev/one")
        other = self.home / "other.json"
        other.write_text('{"untouched":true}', encoding="utf-8")
        self.settings.parent.mkdir(parents=True, mode=0o700)
        self.settings.symlink_to(other)
        proc = self.run_cli("resolve", "--mode", "write", "--set", str(target))
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(other.read_text(), '{"untouched":true}')
        self.settings.unlink()
        self.settings.parent.rmdir()
        self.settings.parent.symlink_to(self.home, target_is_directory=True)
        proc = self.run_cli("resolve", "--mode", "write", "--set", str(target))
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertFalse((self.home / "settings.json").exists())

    def test_symlink_retarget_of_saved_backlog_is_unavailable(self):
        target = self.candidate("dev/one")
        self.save_raw(json.dumps({"backlog": str(target)}))
        target.unlink()
        other = self.home / "other.md"
        other.write_text("other", encoding="utf-8")
        target.symlink_to(other)
        result = self.result(self.run_cli("resolve", "--mode", "write"), 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(other.read_text(), "other")

    def test_discovery_does_not_follow_symlinked_repositories(self):
        outside = self.home / "elsewhere"
        (outside / ".git").mkdir(parents=True)
        (outside / "skills/default").mkdir(parents=True)
        (outside / "brain").mkdir()
        (outside / "brain/todos.md").write_text("# Todos\n")
        (self.home / "dev").mkdir()
        (self.home / "dev/link").symlink_to(outside, target_is_directory=True)
        result = self.result(self.run_cli("resolve", "--mode", "write"), 1)
        self.assertEqual(result["candidates"], [])

    def test_invalid_options_and_relative_xdg_are_usage_errors(self):
        for args in (("resolve", "--mo", "write"), ("resolve", "--bad"),
                     ("resolve", "--mode", "invalid")):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertTrue(proc.stderr)
        env = {**self.env, "XDG_CONFIG_HOME": "relative"}
        proc = self.run_cli("resolve", env=env)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertTrue(proc.stderr)

    def test_config_root_symlink_loop_is_reported_without_traceback(self):
        loop = self.home / "loop"
        loop.symlink_to(loop)
        proc = self.run_cli("resolve", env={**self.env, "XDG_CONFIG_HOME": str(loop)})
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertNotIn("Traceback", proc.stderr)

    def test_settings_file_must_not_be_writable_by_other_users(self):
        if os.name != "posix":
            self.skipTest("POSIX permission bits required")
        self.save_raw('{"backlog": "/a"}')
        self.settings.chmod(0o666)
        proc = self.run_cli("resolve")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("writable", proc.stderr)

    def test_non_regular_settings_is_rejected_without_blocking(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO support required")
        self.settings.parent.mkdir(parents=True)
        os.mkfifo(self.settings)
        proc = self.run_cli("resolve")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("regular", proc.stderr)

    def test_closed_stdout_has_no_traceback(self):
        for args in (("--help",), ("resolve", "--help"), ("snapshot", "--help"),
                     ("apply", "--help"), ("resolve",)):
            with self.subTest(args=args):
                proc = subprocess.Popen(
                    [sys.executable, str(SCRIPT), *args],
                    env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                proc.stdout.close()
                stderr = proc.stderr.read().decode()
                proc.stderr.close()
                self.assertEqual(proc.wait(timeout=10), 141, stderr)
                self.assertNotIn("Traceback", stderr)
                self.assertNotIn("BrokenPipeError", stderr)

    def test_signals_interrupt_a_write_without_partial_settings(self):
        if os.name != "posix":
            self.skipTest("POSIX signals required")
        target = self.candidate("dev/one")
        hook = self.home / "sitecustomize.py"
        ready = self.home / "ready"
        hook.write_text(
            "import os, time\n"
            "def pause(fd):\n"
            "    open(os.environ['TEST_READY'], 'w').close()\n"
            "    time.sleep(30)\n"
            "os.fsync = pause\n",
            encoding="utf-8",
        )
        env = {**self.env, "PYTHONPATH": str(self.home), "TEST_READY": str(ready)}
        for sig, code in ((signal.SIGINT, 130), (signal.SIGTERM, 143)):
            with self.subTest(signal=sig):
                proc = subprocess.Popen(
                    [sys.executable, str(SCRIPT), "resolve", "--mode", "write", "--set", str(target)],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    deadline = time.monotonic() + 10
                    while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertTrue(ready.exists(), "write did not reach fsync")
                    proc.send_signal(sig)
                    stdout, stderr = proc.communicate(timeout=10)
                    self.assertEqual(proc.returncode, code, stderr)
                    self.assertEqual((stdout, stderr), ("", ""))
                    self.assertFalse(self.settings.exists())
                    self.assertEqual(list(self.settings.parent.glob(".settings-*")), [])
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                    ready.unlink(missing_ok=True)

    def test_killed_writer_recovers_fixed_stage_before_and_after_replace(self):
        if os.name != "posix":
            self.skipTest("POSIX signals required")
        first = self.candidate("dev/one")
        second = self.home / "other.md"
        second.write_text("other")
        self.result(self.run_cli("resolve", "--mode", "write", "--set", str(first)), 0)
        legacy = self.settings.parent / ".settings-legacy"
        legacy.write_text("unknown")
        hook = self.home / "sitecustomize.py"
        hook.write_text(
            "import os, time\n"
            "real_fsync, real_replace = os.fsync, os.replace\n"
            "def pause():\n"
            "    open(os.environ['TEST_READY'], 'w').close()\n"
            "    while True: time.sleep(1)\n"
            "def fsync(fd):\n"
            "    if os.environ['TEST_POINT'] == 'before': pause()\n"
            "    return real_fsync(fd)\n"
            "def replace(*args, **kwargs):\n"
            "    result = real_replace(*args, **kwargs)\n"
            "    if os.environ['TEST_POINT'] == 'after': pause()\n"
            "    return result\n"
            "os.fsync, os.replace = fsync, replace\n"
        )
        for point in ("before", "after"):
            with self.subTest(point=point):
                self.result(self.run_cli("resolve", "--mode", "write", "--set", str(first)), 0)
                ready = self.home / "ready"
                env = {**self.env, "PYTHONPATH": str(self.home),
                       "TEST_READY": str(ready), "TEST_POINT": point}
                proc = subprocess.Popen(
                    [sys.executable, str(SCRIPT), "resolve", "--mode", "write", "--set", str(second)],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                try:
                    deadline = time.monotonic() + 10
                    while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertTrue(ready.exists(), "writer did not reach barrier")
                    proc.kill()
                    proc.communicate(timeout=10)
                    pending = self.settings.parent / "settings.pending"
                    if point == "before":
                        self.assertTrue(pending.exists())
                    self.assertEqual(json.loads(self.settings.read_text())["backlog"],
                                     str(first if point == "before" else second))
                    result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(first)), 0)
                    self.assertEqual(result["path"], str(first))
                    self.assertFalse(pending.exists())
                    self.assertEqual(legacy.read_text(), "unknown")
                    self.assertIn(legacy.name, " ".join(result["warnings"]))
                    self.assertTrue((self.settings.parent / "settings.lock").is_file())
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                    ready.unlink(missing_ok=True)

    def test_discovery_does_not_overwrite_concurrent_explicit_choice(self):
        target = self.candidate("dev/one")
        explicit = self.home / "explicit.md"
        explicit.write_text("explicit")
        hook = self.home / "sitecustomize.py"
        ready, release = self.home / "ready", self.home / "release"
        hook.write_text(
            "import os, time\n"
            "real_open = os.open\n"
            "def delayed(path, flags, *args, **kwargs):\n"
            "    fd = real_open(path, flags, *args, **kwargs)\n"
            "    if str(path) == os.environ['TEST_TARGET']:\n"
            "        open(os.environ['TEST_READY'], 'w').close()\n"
            "        while not os.path.exists(os.environ['TEST_RELEASE']): time.sleep(.01)\n"
            "    return fd\n"
            "os.open = delayed\n"
        )
        env = {**self.env, "PYTHONPATH": str(self.home), "TEST_TARGET": str(target),
               "TEST_READY": str(ready), "TEST_RELEASE": str(release)}
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "resolve", "--mode", "write"],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            self.result(self.run_cli("resolve", "--mode", "write", "--set", str(explicit)), 0)
            release.touch()
            stdout, stderr = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 0, stderr)
            self.assertEqual(json.loads(stdout)["path"], str(explicit))
            self.assertEqual(json.loads(stdout)["source"], "saved")
            self.assertEqual(json.loads(self.settings.read_text())["backlog"], str(explicit))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()

    def test_explicit_choice_is_rechecked_after_concurrent_write(self):
        first = self.candidate("dev/one")
        second = self.home / "other.md"
        second.write_text("other")
        self.result(self.run_cli("resolve", "--mode", "write", "--set", str(first)), 0)
        hook = self.home / "sitecustomize.py"
        ready, release = self.home / "ready", self.home / "release"
        hook.write_text(
            "import os, time\n"
            "real_open = os.open\n"
            "def delayed(path, flags, *args, **kwargs):\n"
            "    fd = real_open(path, flags, *args, **kwargs)\n"
            "    if str(path) == os.environ['TEST_TARGET']:\n"
            "        open(os.environ['TEST_READY'], 'w').close()\n"
            "        while not os.path.exists(os.environ['TEST_RELEASE']): time.sleep(.01)\n"
            "    return fd\n"
            "os.open = delayed\n"
        )
        env = {**self.env, "PYTHONPATH": str(self.home), "TEST_TARGET": str(first),
               "TEST_READY": str(ready), "TEST_RELEASE": str(release)}
        proc = subprocess.Popen(
            [sys.executable, str(SCRIPT), "resolve", "--mode", "write", "--set", str(first)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            self.result(self.run_cli("resolve", "--mode", "write", "--set", str(second)), 0)
            release.touch()
            stdout, stderr = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 0, stderr)
            self.assertEqual(json.loads(stdout)["path"], str(first))
            self.assertEqual(json.loads(self.settings.read_text())["backlog"], str(first))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()

    def test_unsafe_companions_are_refused_without_modifying_them(self):
        target = self.candidate("dev/one")
        self.settings.parent.mkdir(parents=True, mode=0o700)
        victim = self.home / "victim"
        victim.write_text("untouched")
        for name in ("settings.lock", "settings.pending"):
            for kind in ("symlink", "hardlink", "permissions", "fifo"):
                with self.subTest(name=name, kind=kind):
                    if kind == "fifo" and not hasattr(os, "mkfifo"):
                        continue
                    companion = self.settings.parent / name
                    if kind == "symlink":
                        companion.symlink_to(victim)
                    elif kind == "hardlink":
                        os.link(victim, companion)
                    elif kind == "fifo":
                        os.mkfifo(companion)
                    else:
                        companion.write_text("unsafe")
                        companion.chmod(0o666)
                    try:
                        proc = self.run_cli("resolve", "--mode", "write", "--set", str(target))
                        self.assertNotEqual(proc.returncode, 0)
                        self.assertEqual(victim.read_text(), "untouched")
                        self.assertTrue(companion.is_symlink() or companion.exists())
                    finally:
                        companion.unlink(missing_ok=True)

    def test_hardlinked_settings_and_unsafe_directory_are_refused(self):
        if os.name != "posix":
            self.skipTest("POSIX links and permissions required")
        target = self.candidate("dev/one")
        self.settings.parent.mkdir(parents=True, mode=0o700)
        victim = self.home / "victim.json"
        victim.write_text(json.dumps({"backlog": str(target)}))
        os.link(victim, self.settings)
        proc = self.run_cli("resolve", "--mode", "write", "--set", str(target))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("multiple links", proc.stderr)
        self.assertEqual(victim.read_text(), json.dumps({"backlog": str(target)}))
        self.settings.unlink()
        self.settings.parent.chmod(0o777)
        proc = self.run_cli("resolve", "--mode", "write", "--set", str(target))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("writable", proc.stderr)
        self.assertFalse(self.settings.exists())

    def test_read_only_reports_legacy_file_without_changing_anything(self):
        target = self.candidate("dev/one")
        self.save_raw(json.dumps({"backlog": str(target)}))
        legacy = self.settings.parent / ".settings-unknown"
        legacy.write_text("opaque")
        before = {p.name: (p.stat().st_mode, p.read_bytes()) for p in self.settings.parent.iterdir()}
        result = self.result(self.run_cli("resolve"), 0)
        self.assertIn(legacy.name, " ".join(result["warnings"]))
        after = {p.name: (p.stat().st_mode, p.read_bytes()) for p in self.settings.parent.iterdir()}
        self.assertEqual(after, before)

    def test_wrong_owner_companion_is_refused(self):
        if os.name != "posix":
            self.skipTest("POSIX ownership required")
        target = self.candidate("dev/one")
        self.settings.parent.mkdir(parents=True, mode=0o700)
        hook = self.home / "sitecustomize.py"
        hook.write_text(
            "import os\n"
            "from pathlib import Path\n"
            "real_fstat, real_lstat = os.fstat, Path.lstat\n"
            "def wrong(info):\n"
            "    values = list(info)\n"
            "    values[4] = os.getuid() + 1\n"
            "    return os.stat_result(values)\n"
            "def fstat(fd):\n"
            "    info = real_fstat(fd)\n"
            "    target = os.stat(os.environ['TEST_COMPANION'])\n"
            "    return wrong(info) if (info.st_dev, info.st_ino) == (target.st_dev, target.st_ino) else info\n"
            "def lstat(path, *args, **kwargs):\n"
            "    info = real_lstat(path, *args, **kwargs)\n"
            "    return wrong(info) if str(path) == os.environ['TEST_COMPANION'] else info\n"
            "os.fstat, Path.lstat = fstat, lstat\n"
        )
        for name in ("settings.lock", "settings.pending"):
            companion = self.settings.parent / name
            companion.write_text("untouched")
            companion.chmod(0o600)
            env = {**self.env, "PYTHONPATH": str(self.home), "TEST_COMPANION": str(companion)}
            proc = self.run_cli("resolve", "--mode", "write", "--set", str(target), env=env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("owned", proc.stdout + proc.stderr)
            self.assertEqual(companion.read_text(), "untouched")
            companion.unlink()

    def test_live_writer_keeps_pending_and_second_writer_times_out(self):
        if os.name != "posix":
            self.skipTest("POSIX locking required")
        target = self.candidate("dev/one")
        other = self.home / "other.md"
        other.write_text("other")
        hook = self.home / "sitecustomize.py"
        ready = self.home / "ready"
        hook.write_text(
            "import os, time\n"
            "def pause(fd):\n"
            "    open(os.environ['TEST_READY'], 'w').close()\n"
            "    while True: time.sleep(1)\n"
            "os.fsync = pause\n"
        )
        env = {**self.env, "PYTHONPATH": str(self.home), "TEST_READY": str(ready)}
        proc = subprocess.Popen(
            [sys.executable, str(SCRIPT), "resolve", "--mode", "write", "--set", str(target)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            pending = self.settings.parent / "settings.pending"
            self.assertTrue(pending.exists())
            start = time.monotonic()
            result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(other)), 1)
            self.assertEqual(result["status"], "unavailable")
            self.assertIn("lock", result["message"].lower())
            self.assertLess(time.monotonic() - start, 7)
            self.assertTrue(pending.exists())
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()

    def test_recovery_after_mode_applied_to_pending(self):
        if os.name != "posix":
            self.skipTest("POSIX permissions required")
        first = self.candidate("dev/one")
        second = self.home / "other.md"
        second.write_text("other")
        self.result(self.run_cli("resolve", "--mode", "write", "--set", str(first)), 0)
        self.settings.chmod(0o644)
        hook = self.home / "sitecustomize.py"
        ready = self.home / "ready"
        hook.write_text(
            "import os, time\n"
            "real = os.fchmod\n"
            "def pause(fd, mode):\n"
            "    real(fd, mode)\n"
            "    open(os.environ['TEST_READY'], 'w').close()\n"
            "    while True: time.sleep(1)\n"
            "os.fchmod = pause\n"
        )
        env = {**self.env, "PYTHONPATH": str(self.home), "TEST_READY": str(ready)}
        proc = subprocess.Popen(
            [sys.executable, str(SCRIPT), "resolve", "--mode", "write", "--set", str(second)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            proc.kill()
            proc.communicate(timeout=10)
            result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(second)), 0)
            self.assertEqual(result["path"], str(second))
            self.assertEqual(self.settings.stat().st_mode & 0o777, 0o644)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()

    def test_directory_fsync_error_reports_uncertain_result(self):
        if os.name != "posix":
            self.skipTest("directory fsync required")
        target = self.candidate("dev/one")
        hook = self.home / "sitecustomize.py"
        hook.write_text(
            "import os, stat\n"
            "real = os.fsync\n"
            "def fsync(fd):\n"
            "    if stat.S_ISDIR(os.fstat(fd).st_mode): raise OSError('injected directory fsync failure')\n"
            "    return real(fd)\n"
            "os.fsync = fsync\n"
        )
        env = {**self.env, "PYTHONPATH": str(self.home)}
        result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(target), env=env), 1)
        self.assertIn("may have succeeded", result["message"])
        self.assertEqual(json.loads(self.settings.read_text())["backlog"], str(target))
        result = self.result(self.run_cli("resolve", "--mode", "write", "--set", str(target)), 0)
        self.assertEqual(result["path"], str(target))


if __name__ == "__main__":
    unittest.main()
