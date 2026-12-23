import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from git_activity import summarize


class GitActivityTests(unittest.TestCase):
    def test_failed_middle_command_short_circuits_chain(self):
        with tempfile.TemporaryDirectory() as temp:
            trace = Path(temp) / "events.jsonl"
            subprocess.run(["git", "init", "-q"], cwd=temp, check=True)
            result = subprocess.run(
                "git status --short && git rev-parse --verify refs/heads/missing && git log -1",
                shell=True, cwd=temp, capture_output=True,
                env={**os.environ, "GIT_TRACE2_EVENT": str(trace), "GIT_TRACE2_PARENT_SID": ""})
            self.assertNotEqual(result.returncode, 0)
            report = subprocess.check_output(
                [sys.executable, Path(__file__).with_name("git_activity.py"), trace], text=True)
            data = json.loads(report)
            self.assertEqual(data["operations"], {"status": 1, "rev-parse": 1})
            self.assertEqual((data["started"], data["failed"], data["succeeded"]), (2, 1, 1))
            self.assertNotIn("refs/heads/missing", report)

    def test_interleaved_children_and_unfinished_command(self):
        rows = [
            dict(event="start", sid="p", argv=["git", "commit"]),
            dict(event="start", sid="p/n", argv=["git", "status"]),
            dict(event="start", sid="q", argv=["git", "status"]),
            dict(event="cmd_name", sid="q", name="status"),
            dict(event="exit", sid="p/n", code=0),
            dict(event="cmd_name", sid="p", name="commit"),
            dict(event="exit", sid="p", code=0),
            dict(event="atexit", sid="p", code=0),
        ]
        data = summarize(rows)
        self.assertEqual(data["operations"], {"commit": 1, "status": 1})
        self.assertEqual(data["nested"], 1)
        self.assertEqual((data["succeeded"], data["unknown"]), (1, 1))

    def test_missing_or_inconsistent_trace_is_not_a_zero(self):
        start = {"event": "start", "sid": "a"}
        for rows in ([], [start, start], [{"event": "exit", "sid": "a", "code": 0}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                summarize(rows)


if __name__ == "__main__":
    unittest.main()
