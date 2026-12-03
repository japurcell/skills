#!/usr/bin/env python3
"""Public CLI tests for the papercuts backlog resolver."""

import json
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
        self.temp = tempfile.TemporaryDirectory()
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
        for args in (("--help",), ("resolve", "--help"), ("resolve",)):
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


if __name__ == "__main__":
    unittest.main()
