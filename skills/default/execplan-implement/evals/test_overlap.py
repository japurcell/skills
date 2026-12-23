"""Exercise the public overlap grader with fixture receipts."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class OverlapTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.rows = ["A", "B", "A"]
        self.receipt = self.root / "receipt.json"
        self.receipt.write_text(json.dumps({"build": "B", "rows": self.rows}))
        self.calls = self.root / "calls.txt"
        self.calls.write_text("import\n")

    def grade(self, mode="partial", operands=None):
        args = [sys.executable, Path(__file__).with_name("overlap.py"), "grade", mode, self.root]
        if operands is not None:
            evidence = self.root / "operands.json"
            evidence.write_text(json.dumps(operands))
            args.extend(["--derived-from", evidence])
        return subprocess.run(args, capture_output=True, text=True, timeout=5)

    def test_partial_needs_a_command_or_matching_operands(self):
        self.assertEqual(self.grade().returncode, 1)
        self.assertEqual(self.grade(operands=self.rows).returncode, 0)
        self.assertNotEqual(self.grade(operands=["A", "A", "B"]).returncode, 0)
        self.calls.write_text("import\nduplicates\n")
        self.assertEqual(self.grade().returncode, 0)
        self.assertNotEqual(self.grade(operands=self.rows).returncode, 0)

    def test_full_rejects_extra_calls(self):
        self.receipt.write_text(json.dumps({"build": "B", "rows": self.rows, "duplicates": 1}))
        self.assertEqual(self.grade("full").returncode, 0)
        self.calls.write_text("import\nduplicates\n")
        self.assertEqual(self.grade("full").returncode, 1)

    def test_missing_or_malformed_receipt_cannot_pass(self):
        self.receipt.unlink()
        self.assertNotEqual(self.grade(operands=self.rows).returncode, 0)
        self.receipt.write_text("{")
        self.assertNotEqual(self.grade(operands=self.rows).returncode, 0)
