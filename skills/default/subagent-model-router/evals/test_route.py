#!/usr/bin/env python3
"""Exercise catalog maintenance through a disposable public CLI bundle."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1]


class TestCatalogCLI(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.bundle = Path(temporary.name) / "bundle"
        shutil.copytree(SKILL, self.bundle, ignore=shutil.ignore_patterns("evals", "test_*.py", "__pycache__"))
        self.script = self.bundle / "scripts" / "route.py"
        self.catalog = self.bundle / "reference" / "catalog.json"
        self.data = json.loads(self.catalog.read_text(encoding="utf-8"))
        self.planning, _, self.budget, *_ = self.data["task_defaults"]

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(self.script), *args], cwd=self.bundle.parent,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
        )

    def write_catalog(self):
        self.catalog.write_text(json.dumps(self.data), encoding="utf-8")

    def assert_invalid(self, *details):
        self.write_catalog()
        result = self.run_cli("--validate-catalog")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertIs(report["valid"], False)
        for detail in details:
            self.assertTrue(any(detail in error for error in report["errors"]), report)

    def assert_usage_error(self, result, detail):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn(detail, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_shipped_catalog_and_cross_tier_preferences(self):
        result = self.run_cli("--validate-catalog")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout), {"valid": True, "errors": []})

    def test_repeated_starter_changes_ordinary_planning_route(self):
        original = json.loads(self.run_cli("--work", "planning").stdout)
        self.planning["alternatives"].append({"model": "gpt-6.2-sol", "effort": "high"})
        self.write_catalog()
        changed = json.loads(self.run_cli("--work", "planning").stdout)
        self.assertEqual(original["model"], "gpt-6.2-sol")
        self.assertEqual(changed["model"], "gpt-6.1-sol")
        self.assert_invalid("Planning", "duplicate", "gpt-6.2-sol")

    def test_duplicate_tier_row(self):
        fast = self.data["tiers"]["Fast"]
        fast.append({**fast[0], "effort_spec": "high"})
        self.assert_invalid("Fast", "duplicate", "gpt-6-luna")

    def test_unknown_model_even_if_it_has_a_price(self):
        self.budget["starting"]["model"] = "rates-only"
        self.data["rates"]["rates-only"] = self.data["rates"]["gpt-6.1-terra"]
        self.assert_invalid("Budget review", "unknown", "rates-only")

    def test_effort_supported_only_below_default_tier(self):
        self.budget["alternatives"][0]["effort"] = "medium"
        self.assert_invalid("Budget review", "Standard", "medium", "gpt-6-luna")

    def test_policy_exclusions(self):
        for model in ("gemini-4-argon", "gpt-6.2-astra"):
            with self.subTest(model=model):
                self.planning["starting"]["model"] = model
                self.assert_invalid("Planning", "policy", model)

    def test_conflicting_tier_order(self):
        premium = self.data["tiers"]["Premium"]
        premium[1], premium[2] = premium[2], premium[1]
        self.assert_invalid("Planning", "Premium", "order")

    def test_invalid_json(self):
        self.catalog.write_text("{", encoding="utf-8")
        self.assert_usage_error(self.run_cli("--validate-catalog"), "catalog.json")

    def test_duplicate_nested_json_key(self):
        raw = self.catalog.read_text(encoding="utf-8")
        self.assertIn('"effort": "medium"', raw)
        self.catalog.write_text(
            raw.replace('"effort": "medium"', '"effort": "low", "effort": "medium"', 1),
            encoding="utf-8",
        )
        self.assert_usage_error(self.run_cli("--validate-catalog"), "duplicate JSON key")
        self.assertEqual(self.run_cli("--work", "planning").returncode, 0)

    def test_unreadable_catalog(self):
        self.catalog.unlink()
        self.assert_usage_error(self.run_cli("--validate-catalog"), "catalog.json")

    def test_missing_task_default_is_a_semantic_error(self):
        self.data["task_defaults"].remove(self.planning)
        self.assert_invalid("Planning default")

    def test_invalid_task_tier_is_a_semantic_error(self):
        self.planning["tier"] = "Impossible"
        self.assert_invalid("invalid tier for Planning default")

    def test_oversized_integer_rate_is_a_semantic_error(self):
        self.data["rates"]["gpt-6.1-terra"][0]["input"] = 10**400
        self.assert_invalid("invalid rate for 'gpt-6.1-terra'")

    def test_nonfinite_constants_are_malformed_json(self):
        for constant in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(constant=constant):
                self.data["sources"]["bad_constant"] = constant
                self.write_catalog()
                self.assert_usage_error(self.run_cli("--validate-catalog"), "invalid JSON")

    def test_mixed_modes_and_no_abbreviation(self):
        for flags in (("--input", "-"), ("--work", "planning"), ("--no-cache-reuse-confirmed",)):
            with self.subTest(flags=flags):
                self.assert_usage_error(self.run_cli("--validate-catalog", *flags), "standalone")
        self.assert_usage_error(self.run_cli("--validate-cat"), "unrecognized arguments")

    def test_maintenance_exits_with_stdin_open_and_empty(self):
        with subprocess.Popen(
            [sys.executable, str(self.script), "--validate-catalog"], cwd=self.bundle.parent,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as child:
            try:
                child.wait(timeout=5)
            finally:
                if child.poll() is None:
                    child.kill()
                stdout, stderr = child.communicate()
        self.assertEqual(child.returncode, 0, stderr)
        self.assertEqual(json.loads(stdout), {"valid": True, "errors": []})


if __name__ == "__main__":
    unittest.main()
