#!/usr/bin/env python3
"""Exercise catalog maintenance through a disposable public CLI bundle."""

import json
from pathlib import Path
from runpy import run_path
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
        pin_catalog = run_path(str(SKILL / "scripts/test_route.py"))["pin_test_catalog"]
        pin_catalog(self.data)
        self.hard = self.data["categories"]["Hard"]["models"]

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(self.script), *args], cwd=self.bundle.parent,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
        )

    def write_catalog(self):
        self.catalog.write_text(json.dumps(self.data), encoding="utf-8")

    def assert_invalid(self, code, path):
        self.write_catalog()
        result = self.run_cli("--validate-catalog")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertIs(report["valid"], False)
        self.assertIn((code, path), [(error["code"], error["path"]) for error in report["errors"]])

    def assert_usage_error(self, result, detail):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn(detail, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_operator_selected_effort_routes_from_saved_catalog(self):
        model_id = "gpt-6.2-sol"
        self.data["models"][model_id]["efforts"].append("xhigh")
        self.hard[0]["effort"] = "xhigh"
        self.write_catalog()
        result = self.run_cli("--work", "planning")
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        route = json.loads(result.stdout)
        self.assertEqual((route["model"], route["reasoning_effort"]), (model_id, "xhigh"))

    def test_shipped_catalog(self):
        result = self.run_cli("--validate-catalog")
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout), {"valid": True, "errors": []})

    def test_historical_routes_ignore_live_additions_and_retirements(self):
        current = json.loads(self.catalog.read_bytes())
        added = "new-model"
        while added in current["models"] or added in current["retired_models"]:
            added += "-new"
        # Replace the entire active list, including every historical pricing control.
        for key, record in current["models"].items():
            current["retired_models"][key] = {"display_name": record["display_name"]}
        current["models"] = {added: {
            "display_name": added, "provider": "Example", "family": "new",
            "availability": "GA", "routing_policy": "automatic", "eligibility": {},
            "effort_eligibility": {}, "efforts": ["high"], "rates": [], "verification": {},
        }}
        for category in current["categories"].values():
            category["models"] = [{"id": added, "effort": "high"}]
        self.catalog.write_text(json.dumps(current))
        self.assertEqual(json.loads(self.run_cli("--work", "planning").stdout)["model"], added)
        run_path(str(SKILL / "scripts/test_route.py"))["pin_test_catalog"](current)
        self.catalog.write_text(json.dumps(current))
        result = self.run_cli("--work", "planning")
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(json.loads(result.stdout)["model"], "gpt-6.2-sol")
        self.assertIn("gemini-3.8-flash", current["models"])
        self.assertNotIn(added, current["models"])

    def test_retirement_exception_requires_cutoff_in_same_scope(self):
        model = self.data["models"]["gpt-6.2-sol"]
        model["eligibility"]["retired_for_most_users_on"] = "2026-12-16"
        model["effort_eligibility"]["high"] = {"retirement_exception_plans": ["annual-copilot-pro-plus"]}
        self.assert_invalid("invalid_eligibility",
                            "models.gpt-6.2-sol.effort_eligibility.high.retirement_exception_plans")

    def test_duplicate_membership_fails_closed(self):
        self.hard[:] = [{"id": "gpt-6.2-sol", "effort": "high"}]
        self.write_catalog()
        self.assertEqual(json.loads(self.run_cli("--work", "planning").stdout)["model"], "gpt-6.2-sol")
        self.hard.append({**self.hard[0]})
        self.assert_invalid("duplicate_membership", "categories.Hard.models.1")
        blocked = self.run_cli("--work", "planning")
        self.assertEqual(blocked.returncode, 1)
        self.assertEqual(blocked.stderr, "")
        self.assertIn("duplicate_membership", blocked.stdout)

    def test_unknown_model_even_if_its_id_appears_in_retired_prices(self):
        self.hard[0] = {"id": "gpt-5.4", "effort": "high"}
        self.assert_invalid("unknown_model", "categories.Hard.models.0")

    def test_effort_requires_support(self):
        self.hard[0] = {"id": "gpt-6.2-sol", "effort": "xhigh"}
        self.assert_invalid("unsupported_effort", "categories.Hard.models.0")

    def test_policy_exclusions(self):
        for model in ("gemini-4-argon", "gpt-6.2-astra"):
            with self.subTest(model=model):
                self.hard[:] = [{"id": model, "effort": "medium"}]
                self.write_catalog()
                result = self.run_cli("--work", "planning", "--model", model)
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                output = json.loads(result.stdout)
                self.assertFalse(output["route_available"])
                self.assertIn("policy_excluded", output["diagnostics"]["rejections"][0]["codes"])

    def test_category_order_is_independent(self):
        ids = ["gpt-6.1-sol", "gpt-6.2-sol"]
        self.hard[:] = [{"id": model, "effort": "high"} for model in ids]
        self.data["categories"]["Normal"]["models"] = [{"id": model} for model in reversed(ids)]
        self.write_catalog()
        planning = json.loads(self.run_cli("--work", "planning").stdout)
        coding = json.loads(self.run_cli("--work", "coding").stdout)
        self.assertEqual([planning["model"], planning["fallbacks"][0]["model"]], ids)
        self.assertEqual([coding["model"], coding["fallbacks"][0]["model"]], list(reversed(ids)))

    def test_invalid_json(self):
        self.catalog.write_text("{", encoding="utf-8")
        self.assert_usage_error(self.run_cli("--validate-catalog"), "catalog.json")

    def test_duplicate_nested_json_key(self):
        self.write_catalog()
        raw = self.catalog.read_text(encoding="utf-8")
        self.assertIn('"effort": "medium"', raw)
        self.catalog.write_text(
            raw.replace('"effort": "medium"', '"effort": "low", "effort": "medium"', 1),
            encoding="utf-8",
        )
        self.assert_usage_error(self.run_cli("--validate-catalog"), "duplicate JSON key")
        self.assert_usage_error(self.run_cli("--work", "planning"), "duplicate JSON key")

    def test_unreadable_catalog(self):
        self.catalog.unlink()
        self.assert_usage_error(self.run_cli("--validate-catalog"), "catalog.json")

    def test_missing_category_is_a_semantic_error(self):
        del self.data["categories"]["Hard"]
        self.assert_invalid("invalid_categories", "categories")

    def test_invalid_default_effort_is_a_semantic_error(self):
        self.data["categories"]["Hard"]["default_effort"] = "Impossible"
        self.assert_invalid("invalid_default_effort", "categories.Hard.default_effort")

    def test_oversized_integer_rate_is_a_semantic_error(self):
        self.data["models"]["gpt-6.1-terra"]["rates"][0]["input"] = 10**400
        self.assert_invalid("invalid_rate", "models.gpt-6.1-terra.rates.0")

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
