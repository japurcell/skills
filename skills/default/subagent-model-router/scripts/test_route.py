import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ROUTE = SKILL / "scripts" / "route.py"


def run_cli(*arguments, input_text=None, script=ROUTE):
    return subprocess.run([sys.executable, str(script), *arguments], input=input_text,
                          text=True, capture_output=True, check=False)


def run_route(value, script=ROUTE):
    return run_cli(input_text=json.dumps(value), script=script)


def decision(value):
    result = run_route(value)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


class RouterCliTests(unittest.TestCase):
    def test_exact_model_overrides_tier_and_retains_effort(self):
        for task, expected_floor, minimum, effort, expected_effort in (
            ({"work": "review", "review": "security"}, "Premium", "Premium", None, "high"),
            ({"work": "review", "review": "security"}, "Premium", "Premium", "xhigh", "xhigh"),
            ({"work": "standard", "selected_tier": "Premium"}, "Standard", "Premium", None, None),
            ({"work": "coding", "failure": {"reasoning_gap": True}}, "Premium", "Premium", None, None),
            ({"work": "planning"}, "Standard", "Standard", None, "high"),
        ):
            with self.subTest(task=task, effort=effort):
                constraints = {"models": ["gpt-6-luna"], "model_source": "exact"}
                if effort:
                    constraints["efforts"] = [effort]
                actual = decision({"task": task, "constraints": constraints})
                self.assertTrue(actual["route_available"])
                self.assertEqual((actual["model"], actual["floor"], actual["tier"], actual["reasoning_effort"]),
                                 ("gpt-6-luna", expected_floor, "Standard", expected_effort))
                if minimum == "Premium":
                    self.assertIn("Premium", actual["reason"])
                    self.assertIn("Standard", actual["reason"])
                if actual["fallback"] != "none":
                    self.assertEqual(actual["fallback"]["model"], "gpt-6-luna")

    def test_family_tags_respect_policy_and_stay_within_membership(self):
        members = ["gpt-6-luna", "gpt-5.6-luna"]
        for task, models, expected_code in (
            ({"work": "planning"}, members, "outside_planning_pool"),
            ({"work": "review", "review": "security"}, members, "below_minimum"),
            ({"work": "coding"}, ["gpt-6.2-astra"], "policy_excluded"),
            ({"work": "bounded"}, ["unknown", "gemini-4-argon"], None),
        ):
            with self.subTest(task=task, models=models):
                actual = decision({"task": task, "constraints": {"models": models, "model_source": "family"}})
                self.assertFalse(actual["route_available"])
                rejections = actual["diagnostics"]["rejections"]
                self.assertEqual([item["model"] for item in rejections], models)
                if expected_code:
                    self.assertTrue(all(expected_code in item["codes"] for item in rejections))
                else:
                    self.assertEqual([item["codes"] for item in rejections],
                                     [["not_in_catalog"], ["policy_excluded"]])
        bounded = decision({"task": {"work": "bounded"},
                            "constraints": {"models": members, "model_source": "family"}})
        self.assertIn(bounded["model"], members)
        self.assertIn(bounded["fallback"]["model"], members)

    def test_exact_does_not_override_policy_or_effort(self):
        for model, effort, expected_code in (
            ("abc-nonexistent", None, "not_in_catalog"),
            ("gemini-4-argon", None, "policy_excluded"),
            ("gpt-6-luna", "low", "effort_mismatch"),
        ):
            with self.subTest(model=model):
                constraints = {"models": [model], "model_source": "exact"}
                if effort:
                    constraints["efforts"] = [effort]
                actual = decision({"task": {"review": "security"}, "constraints": constraints})
                self.assertFalse(actual["route_available"])
                self.assertIn(expected_code, actual["diagnostics"]["rejections"][0]["codes"])
        astra = decision({"constraints": {"models": ["gpt-6.2-astra"], "model_source": "exact"}})
        self.assertEqual(astra["model"], "gpt-6.2-astra")

    def test_model_source_flag_and_json_precedence(self):
        task = {"work": "review", "review": "security"}
        request = {"task": task, "constraints": {"models": ["gpt-6-luna"], "model_source": "exact"}}
        expected = run_route(request)
        flagged = run_cli("--work", "review", "--review", "security",
                          "--model", "gpt-6-luna", "--model-source", "exact")
        self.assertEqual((expected.returncode, flagged.returncode), (0, 0))
        self.assertEqual(flagged.stdout, expected.stdout)
        preserved = run_cli("--input", "-", "--review", "security", input_text=json.dumps(request))
        self.assertEqual(preserved.stdout, expected.stdout)
        legacy = run_cli("--input", "-", "--model", "gpt-6-luna", input_text=json.dumps(request))
        self.assertFalse(json.loads(legacy.stdout)["route_available"])
        replacement = run_cli("--input", "-", "--model-source", "family", "--model", "gpt-6-luna",
                              "--model", "gpt-5.6-luna", input_text=json.dumps(request))
        self.assertEqual(replacement.stdout, run_route({
            "task": task, "constraints": {"models": ["gpt-6-luna", "gpt-5.6-luna"], "model_source": "family"},
        }).stdout)
        source_only = run_cli("--input", "-", "--model-source", "family", input_text=json.dumps(request))
        self.assertEqual(source_only.returncode, 2)
        self.assertIn("--model", source_only.stderr)

    def test_invalid_model_sources(self):
        for constraints in (
            {"model_source": "exact"}, {"model_source": "family", "models": []},
            {"model_source": "exact", "models": ["a", "b"]}, {"model_source": "exact", "models": [" "]},
            {"model_source": "exact", "models": "a"}, {"model_source": "family", "models": [None]},
            {"model_source": "typo", "models": ["a"]}, {"model_source": None, "models": ["a"]},
        ):
            with self.subTest(constraints=constraints):
                result = run_route({"constraints": constraints})
                self.assertEqual(result.returncode, 2)
                field = "models" if constraints["model_source"] in ("family", "exact") else "model_source"
                self.assertIn(f"constraints.{field}", result.stderr)

    def test_effort_policy_is_selective_across_public_cli(self):
        cases = (
            (("--work", "coding"), "gpt-6.2-sol", "Standard", "host_default", None),
            (("--work", "bounded"), None, "Fast", "host_default", None),
            (("--work", "exploration"), None, "Fast", "host_default", None),
            (("--work", "standard"), None, "Standard", "host_default", None),
            (("--review", "mechanical"), None, "Fast", "host_default", None),
            (("--work", "coding", "--risk", "high_stakes"), None, "Premium", "host_default", None),
            (("--work", "planning"), "gpt-6.2-sol", "Standard", "explicit", "medium"),
            (("--work", "execplan"), "gpt-6.2-sol", "Standard", "explicit", "medium"),
            (("--review", "substantive"), "gpt-6.1-terra", "Standard", "explicit", "medium"),
            (("--review", "security"), "gpt-6.2-sol", "Premium", "explicit", "high"),
            (("--work", "coding", "--effort", "high"), None, "Standard", "explicit", "high"),
        )
        for arguments, expected_model, expected_tier, policy, effort in cases:
            with self.subTest(arguments=arguments):
                result = run_cli(*arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                if expected_model:
                    self.assertEqual(output["model"], expected_model)
                self.assertEqual(output["tier"], expected_tier)
                self.assertEqual(output["effort_policy"], policy)
                self.assertEqual(output["reasoning_effort"], effort)
                self.assertFalse(output["capability_at_host_default_verified"])
                if isinstance(output["fallback"], dict):
                    self.assertEqual(output["fallback"]["effort_policy"], policy)
                    if policy == "host_default":
                        self.assertIsNone(output["fallback"]["reasoning_effort"])
                        self.assertNotEqual(output["fallback"]["model"], output["model"])
                    else:
                        self.assertIsNotNone(output["fallback"]["reasoning_effort"])

    def test_bounded_defaults_rank_luna_then_haiku_then_mai(self):
        cases = [
            ([], "gpt-6-luna", "claude-haiku-5.5"),
            (["--model", "mai-code-2-flash", "--model", "claude-haiku-5.5"],
             "claude-haiku-5.5", "mai-code-2-flash"),
        ]
        for flags, primary, fallback in cases:
            with self.subTest(flags=flags):
                result = json.loads(run_cli("--work", "bounded", *flags).stdout)
                self.assertEqual((result["model"], result["fallback"]["model"]), (primary, fallback))

    def test_excluded_gemini_models_cannot_be_requested(self):
        for model in ("gemini-4-argon", "gemini-4-hydrogen", "gemini-4-carbon"):
            with self.subTest(model=model):
                result = decision({"constraints": {"models": [model]}})
                self.assertFalse(result["route_available"])
                self.assertIsNone(result["model"])
                self.assertEqual(result["fallback"], "none")

    def test_load_catalog_preserves_filtered_three_value_interface(self):
        spec = spec_from_file_location("router_for_interface_test", SKILL / "scripts" / "route.py")
        router = module_from_spec(spec)
        spec.loader.exec_module(router)
        candidates, rates, defaults = router.load_catalog([])
        self.assertTrue(candidates)
        self.assertIsInstance(rates, dict)
        self.assertIsInstance(defaults, list)
        self.assertFalse(any("argon" in row["model"] or "astra" in row["model"]
                             or "fable" in row["model"] for row in candidates))
        explicit, _, _ = router.load_catalog(["gpt-6.2-astra"])
        self.assertTrue(any(row["model"] == "gpt-6.2-astra" for row in explicit))

    def test_costly_families_require_user_named_models(self):
        task = {"work": "coding", "selected_tier": "Premium"}
        result = decision({"task": task, "constraints": {"efforts": ["medium"]}})
        for model in (result["model"], result["fallback"]["model"]):
            self.assertNotIn("astra", model)
            self.assertNotIn("fable", model)
        for model in ("claude-fable-5.2", "gpt-6.2-astra"):
            with self.subTest(model=model):
                result = decision({"task": task, "constraints": {"models": [model]}})
                self.assertEqual(result["model"], model)

    def test_no_match_keeps_no_route_distinct_from_effort_omission(self):
        result = run_cli("--work", "coding", "--model", "no-such-model")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertFalse(output["route_available"])
        self.assertIsNone(output["model"])
        self.assertIsNone(output["reasoning_effort"])

    def test_unavailable_route_diagnostics_distinguish_catalog_causes(self):
        known = json.loads(run_cli("--work", "review", "--review", "security",
                                   "--model", "gpt-6-luna").stdout)
        unknown = json.loads(run_cli("--work", "review", "--review", "security",
                                     "--model", "abc-nonexistent").stdout)
        for output in (known, unknown):
            self.assertFalse(output["route_available"])
            self.assertEqual(output["floor"], "Premium")
            self.assertIsNone(output["model"])
            self.assertIsNone(output["tier"])
            self.assertEqual(output["reason"],
                             "security review floor; no catalog configuration meets the floor and constraints")
            self.assertEqual(output["diagnostics"]["effective_minimum"], "Premium")
        known_rejection = known["diagnostics"]["rejections"][0]
        self.assertEqual(known_rejection["model"], "gpt-6-luna")
        self.assertEqual(known_rejection["codes"], ["below_minimum"])
        self.assertEqual(known_rejection["tiers"], ["Fast", "Standard"])
        self.assertEqual(known_rejection["efforts"], [])
        unknown_rejection = unknown["diagnostics"]["rejections"][0]
        self.assertEqual(unknown_rejection,
                         {"model": "abc-nonexistent", "codes": ["not_in_catalog"],
                          "tiers": [], "efforts": []})
        control = json.loads(run_cli("--work", "bounded", "--model", "gpt-6-luna").stdout)
        self.assertTrue(control["route_available"])
        self.assertEqual(control["model"], "gpt-6-luna")
        self.assertNotIn("diagnostics", control)

    def test_diagnostics_preserve_first_seen_ids_and_aggregate_rows(self):
        result = decision({"task": {"work": "review", "review": "security"},
                           "constraints": {"models": ["gpt-6-luna", "abc-nonexistent",
                                                          "gpt-6-luna", "gpt-6.2-sol"],
                                           "efforts": ["low"]}})
        rejections = result["diagnostics"]["rejections"]
        self.assertEqual([item["model"] for item in rejections],
                         ["gpt-6-luna", "abc-nonexistent", "gpt-6.2-sol"])
        self.assertEqual(rejections[0]["codes"], ["below_minimum"])
        self.assertEqual(rejections[0]["tiers"], ["Fast", "Standard"])
        self.assertEqual(rejections[1]["codes"], ["not_in_catalog"])
        self.assertEqual(rejections[2]["codes"], ["below_minimum", "effort_mismatch"])
        self.assertEqual(rejections[2]["tiers"], ["Standard", "Premium"])
        self.assertEqual(rejections[2]["efforts"], ["high"])

    def test_policy_exclusions_and_explicit_only_allowlist_diagnostics(self):
        forbidden = decision({"task": {"work": "bounded"},
                              "constraints": {"models": ["gemini-4-argon"]}})
        rejection = forbidden["diagnostics"]["rejections"][0]
        self.assertEqual(rejection["codes"], ["policy_excluded"])
        self.assertEqual(rejection["tiers"], ["Standard"])
        self.assertEqual(rejection["efforts"], ["medium"])
        absent_forbidden = decision({"task": {"work": "bounded"},
                                     "constraints": {"models": ["gemini-999-argon"]}})
        self.assertEqual(absent_forbidden["diagnostics"]["rejections"][0]["codes"],
                         ["policy_excluded"])
        explicit = decision({"task": {"work": "review", "review": "security"},
                             "constraints": {"models": ["gpt-6.2-astra"]}})
        self.assertTrue(explicit["route_available"])
        self.assertEqual(explicit["model"], "gpt-6.2-astra")
        aggregate = decision({"task": {"work": "review", "review": "security"},
                              "constraints": {"efforts": ["low"]}})
        self.assertEqual(aggregate["diagnostics"]["rejections"], [
            {"model": None, "codes": ["effort_mismatch"],
             "tiers": ["Premium"], "efforts": ["medium", "high"]}
        ])

    def test_planning_pool_and_escalated_minimum_diagnostics(self):
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / "skill"
            shutil.copytree(SKILL, skill)
            path = skill / "reference" / "catalog.json"
            data = json.loads(path.read_text())
            planning = next(item for item in data["task_defaults"] if item["name"] == "Planning")
            planning["starting"] = {"model": "not-a-candidate", "effort": "medium"}
            planning["alternatives"] = []
            path.write_text(json.dumps(data))
            result = run_cli("--work", "planning", script=skill / "scripts" / "route.py")
            self.assertEqual(result.returncode, 0, result.stderr)
            output = json.loads(result.stdout)
            self.assertEqual(output["diagnostics"]["rejections"][0]["codes"],
                             ["outside_planning_pool"])

        escalated = decision({"task": {"work": "bounded", "failure": {"reasoning_gap": True}},
                              "constraints": {"models": ["gpt-6-luna"], "efforts": ["medium"]}})
        self.assertEqual(escalated["diagnostics"]["effective_minimum"], "Standard")
        self.assertEqual(escalated["diagnostics"]["rejections"][0]["codes"],
                         ["below_minimum", "effort_mismatch"])
        self.assertEqual(escalated["diagnostics"]["rejections"][0]["efforts"],
                         ["high", "xhigh", "max", "ultra"])

    def test_valid_unsupported_effort_is_diagnosed_and_invalid_effort_is_error(self):
        unsupported = run_cli("--work", "standard", "--selected-tier", "Premium",
                              "--model", "gpt-6.2-sol", "--effort", "medium")
        self.assertEqual(unsupported.returncode, 0, unsupported.stderr)
        output = json.loads(unsupported.stdout)
        self.assertEqual(output["diagnostics"]["rejections"][0]["codes"],
                         ["below_minimum", "effort_mismatch"])
        self.assertEqual(output["diagnostics"]["rejections"][0]["efforts"], ["high"])
        invalid = run_route({"constraints": {"efforts": ["invented"]}})
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(invalid.stdout, "")
        self.assertIn("constraints.efforts", invalid.stderr)

    def test_empty_allowlist_and_fully_policy_filtered_pool_diagnostics(self):
        empty = decision({"task": {"work": "standard"}, "constraints": {"models": []}})
        self.assertEqual(empty["diagnostics"]["rejections"], [
            {"model": None, "codes": ["not_in_catalog"], "tiers": [], "efforts": []}
        ])
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / "skill"
            shutil.copytree(SKILL, skill)
            path = skill / "reference" / "catalog.json"
            data = json.loads(path.read_text())
            data["routing_policy"]["never_route"] = ["*"]
            path.write_text(json.dumps(data))
            result = run_cli("--work", "standard", script=skill / "scripts" / "route.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        aggregate = json.loads(result.stdout)["diagnostics"]["rejections"][0]
        self.assertIsNone(aggregate["model"])
        self.assertEqual(aggregate["codes"], ["policy_excluded"])
        self.assertEqual(aggregate["tiers"], ["Fast", "Standard", "Premium"])
        self.assertTrue(aggregate["efforts"])

    def test_effort_policy_json_cli_parity_and_help(self):
        request = {"task": {"work": "coding", "risks": {"unusually_difficult": True}}}
        from_json = decision(request)
        from_flags = json.loads(run_cli("--input", "-", "--work", "coding",
                                        "--risk", "unusually_difficult",
                                        input_text=json.dumps(request)).stdout)
        self.assertEqual(from_flags, from_json)
        help_text = run_cli("--help").stdout
        self.assertIn("host_default", help_text)
        self.assertIn("argument in host_default mode", help_text)

    def test_review_default_respects_escalation_without_usage(self):
        result = decision({"task": {"work": "standard", "review": "substantive",
                                    "prior_important_miss": True}})
        self.assertEqual((result["floor"], result["model"], result["reasoning_effort"]),
                         ("Premium", "gpt-6.2-sol", "high"))
        self.assertIsNone(result["estimated_cost_usd"])
        self.assertFalse(result["cost_minimum_verified"])

    def test_equal_price_prefers_newer_model_in_same_family(self):
        result = decision({"task": {"risks": {"high_stakes": True}},
                           "constraints": {"models": ["gpt-6.1-sol", "gpt-6.2-sol"]},
                           "usage": {"input_tokens": 1000, "output_tokens": 1000}})
        self.assertEqual(result["model"], "gpt-6.2-sol")
        self.assertEqual(result["fallback"]["model"], "gpt-6.1-sol")

    def test_minimal_planning_request_has_primary_and_alternative(self):
        result = decision({"task": {"work": "planning"}})
        self.assertTrue(result["route_available"])
        self.assertEqual((result["floor"], result["model"], result["reasoning_effort"]),
                         ("Standard", "gpt-6.2-sol", "medium"))
        self.assertEqual(result["fallback"]["model"], "gpt-6.1-sol")
        self.assertFalse(result["availability_verified"])
        self.assertFalse(result["cost_minimum_verified"])
        self.assertIsNone(result["estimated_cost_usd"])

    def test_tier_order_preserves_overlapping_task_preferences(self):
        catalog = json.loads((SKILL / "reference" / "catalog.json").read_text())
        for tier, rows in catalog["tiers"].items():
            models = [row["model"] for row in rows]
            for task in catalog["task_defaults"]:
                with self.subTest(tier=tier, task=task["name"]):
                    preferences = [task["starting"], *task["alternatives"]]
                    shared = [pair["model"] for pair in preferences if pair["model"] in models]
                    self.assertEqual(shared, sorted(shared, key=models.index))

    def test_planning_catalog_lists_requested_models_in_order(self):
        data = json.loads((SKILL / "reference" / "catalog.json").read_text())
        planning = next(item for item in data["task_defaults"] if item["name"] == "Planning")
        self.assertEqual(planning["starting"], {"model": "gpt-6.2-sol", "effort": "medium"})
        self.assertEqual(planning["alternatives"], [
            {"model": "claude-opus-5.5", "effort": "high"},
            {"model": "gpt-6.1-sol", "effort": "medium"},
            {"model": "gpt-6-sol", "effort": "medium"},
        ])

    def test_planning_respects_floor_and_explicit_constraints(self):
        premium = decision({"task": {"work": "planning", "risks": {"high_stakes": True}}})
        self.assertEqual((premium["floor"], premium["model"], premium["reasoning_effort"]),
                         ("Premium", "gpt-6.2-sol", "high"))
        alternative = decision({"task": {"work": "execplan"},
                                "constraints": {"models": ["gpt-6-sol"]}})
        self.assertEqual((alternative["model"], alternative["reasoning_effort"]),
                         ("gpt-6-sol", "medium"))
        override = decision({"task": {"work": "planning"},
                             "constraints": {"models": ["gpt-6.1-terra"]}})
        self.assertEqual(override["model"], "gpt-6.1-terra")
        blocked = decision({"task": {"work": "planning", "risks": {"high_stakes": True}},
                            "constraints": {"models": ["gpt-6-sol"], "efforts": ["medium"]}})
        self.assertFalse(blocked["route_available"])

    def test_planning_model_allowlist_selects_lowest_eligible_tier(self):
        result = decision({"task": {"work": "planning"},
                           "constraints": {"models": ["gpt-6.1-terra", "gpt-6-astra"]}})
        self.assertEqual((result["floor"], result["tier"], result["model"], result["reasoning_effort"]),
                         ("Standard", "Standard", "gpt-6.1-terra", "medium"))
        effort_only = decision({"task": {"work": "planning"},
                                "constraints": {"efforts": ["medium"]}})
        self.assertEqual(effort_only["model"], "gpt-6.2-sol")

    def test_risk_review_and_escalation_floors(self):
        ordinary = decision({"task": {"review": "substantive"}})
        self.assertEqual(ordinary["floor"], "Standard")
        security = decision({"task": {"review": "security"}})
        self.assertEqual(security["floor"], "Premium")
        mechanical = decision({"task": {"review": "mechanical"}})
        self.assertEqual(mechanical["floor"], "Fast")
        previous = decision({"task": {"work": "bounded", "selected_tier": "Standard",
                                      "failure": {"reasoning_gap": True}}})
        self.assertEqual(previous["floor"], "Premium")
        context = decision({"task": {"work": "bounded", "failure": {"context_does_not_fit": True}}})
        self.assertEqual(context["floor"], "Standard")

    def test_bounded_exploration_is_fast_and_risks_raise_floor(self):
        result = decision({"task": {"work": "exploration"}})
        self.assertEqual(result["floor"], "Fast")
        risk = decision({"task": {"work": "exploration", "risks": {"high_stakes": True}}})
        self.assertEqual(risk["floor"], "Premium")
        substantive = decision({"task": {"work": "standard"}})
        self.assertEqual(substantive["floor"], "Standard")

    def test_token_estimates_and_threshold_pricing(self):
        request = {"task": {"work": "bounded"},
                   "constraints": {"models": ["claude-haiku-5.5", "gpt-5.6-luna"]},
                   "usage": {"input_tokens": 150000, "output_tokens": 2000}}
        result = decision(request)
        self.assertEqual(result["estimated_cost_usd"], 0.0324)
        request["constraints"]["models"] = ["claude-haiku-5.5"]
        self.assertEqual(decision(request)["estimated_cost_usd"], 0.08)
        self.assertEqual(result["model"], "gpt-5.6-luna")
        self.assertFalse(result["cost_minimum_verified"])
        self.assertIn("exclude retries", result["reason"])

    def test_cache_rates_and_write_threshold(self):
        request = {"task": {"work": "bounded"}, "constraints": {"models": ["claude-haiku-5.5"]},
                   "usage": {"input_tokens": 100000, "cache_write_tokens": 1, "output_tokens": 0}}
        self.assertEqual(decision(request)["estimated_cost_usd"], 0.050000625)
        request = {"constraints": {"models": ["claude-sonnet-5.5"]},
                   "usage": {"input_tokens": 0, "cached_input_tokens": 100000,
                             "output_tokens": 1000, "cache_reuse_confirmed": True}}
        self.assertEqual(decision(request)["estimated_cost_usd"], 0.02)
        request["usage"]["cache_reuse_confirmed"] = False
        self.assertEqual(decision(request)["estimated_cost_usd"], 0.21)

    def test_unknown_price_and_unprovided_estimates_do_not_imply_free(self):
        request = {"constraints": {"models": ["gpt-5.4-nano"]}, "task": {"work": "bounded"},
                   "usage": {"input_tokens": 1000, "cache_write_tokens": 1000, "output_tokens": 0}}
        result = decision(request)
        self.assertIsNone(result["estimated_cost_usd"])
        self.assertTrue(result["catalog_restrictions"])
        request["usage"] = {"input_tokens": None, "output_tokens": 0}
        self.assertIsNone(decision(request)["estimated_cost_usd"])
        request["usage"] = {"input_tokens": 1000, "cached_input_tokens": None, "output_tokens": 0}
        self.assertIsNone(decision(request)["estimated_cost_usd"])

    def test_premium_alternative_cost_ties_follow_planning_order(self):
        request = {"task": {"work": "planning", "risks": {"high_stakes": True}},
                   "constraints": {"models": ["claude-opus-5.5", "claude-fable-5.1", "gpt-6-astra"]},
                   "usage": {"input_tokens": 80000, "output_tokens": 2000}}
        result = decision(request)
        self.assertEqual(result["model"], "claude-opus-5.5")
        self.assertEqual(result["fallback"]["model"], "gpt-6-astra")
        self.assertTrue(result["fallback_restrictions"])

    def test_promotion_expiry_boundaries(self):
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / "skill"
            shutil.copytree(SKILL, skill)
            path = skill / "reference" / "catalog.json"
            data = json.loads(path.read_text())
            route = skill / "scripts" / "route.py"
            request = {"task": {"work": "standard"}, "constraints": {"models": ["gemini-4-neon"]},
                       "usage": {"input_tokens": 1000, "output_tokens": 1000}}
            data["rates"]["gemini-4-neon"][0]["condition"] = f"promotional before {date.today().isoformat()}"
            path.write_text(json.dumps(data))
            self.assertIsNone(json.loads(run_route(request, route).stdout)["estimated_cost_usd"])
            data["rates"]["gemini-4-neon"][0]["condition"] = f"promotional through {date.today().isoformat()}"
            path.write_text(json.dumps(data))
            self.assertIsNotNone(json.loads(run_route(request, route).stdout)["estimated_cost_usd"])

            data["rates"]["gemini-4-neon"].append({
                "condition": "default", "input": 4, "cached_input": 0.2,
                "cache_write": None, "output": 20,
            })
            path.write_text(json.dumps(data))
            self.assertEqual(json.loads(run_route(request, route).stdout)["estimated_cost_usd"], 0.018)
            data["rates"]["gemini-4-neon"][0]["condition"] = f"promotional before {date.today().isoformat()}"
            path.write_text(json.dumps(data))
            self.assertEqual(json.loads(run_route(request, route).stdout)["estimated_cost_usd"], 0.024)

    def test_catalog_drift_and_retired_candidate_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / "skill"
            shutil.copytree(SKILL, skill)
            path = skill / "reference" / "catalog.json"
            data = json.loads(path.read_text())
            data["tiers"]["Fast"][0]["model"] = "gpt-5.4"
            path.write_text(json.dumps(data))
            result = run_route({}, skill / "scripts" / "route.py")
            self.assertEqual(result.returncode, 2)
            self.assertIn("retired", result.stderr)
            data["tiers"].pop("Fast")
            path.write_text(json.dumps(data))
            result = run_route({}, skill / "scripts" / "route.py")
            self.assertEqual(result.returncode, 2)
            self.assertIn("tiers must contain", result.stderr)

    def test_invalid_task_and_usage_diagnostics(self):
        for value in ({"task": {"risks": {"security_sensitive": "true"}}},
                      {"task": {"risks": {"security_sensitiv": True}}},
                      {"task": {"selected_tier": {"tier": "Premium"}}},
                      {"usage": {"input_tokens": -1}}):
            result = run_route(value)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
        invalid = subprocess.run([sys.executable, str(ROUTE)], input="{", text=True, capture_output=True)
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("invalid JSON", invalid.stderr)

    def test_help_tty_and_copied_skill_file(self):
        help_result = subprocess.run([sys.executable, str(ROUTE), "--help"], text=True, capture_output=True)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("Examples:", help_result.stdout)
        master, slave = pty.openpty()
        try:
            process = subprocess.Popen([sys.executable, str(ROUTE)], stdin=slave,
                                       stdout=slave, stderr=slave, close_fds=True)
            os.close(slave)
            ready, _, _ = select.select([master], [], [], 2)
            self.assertTrue(ready)
            self.assertIn("use --input FILE or pipe", os.read(master, 4096).decode())
            self.assertEqual(process.wait(timeout=2), 2)
        finally:
            os.close(master)
        master, slave = pty.openpty()
        try:
            process = subprocess.Popen([sys.executable, str(ROUTE), "--input", "-", "--work", "bounded"],
                                       stdin=slave, stdout=slave, stderr=slave, close_fds=True)
            os.close(slave)
            ready, _, _ = select.select([master], [], [], 2)
            self.assertTrue(ready)
            self.assertIn("use --input FILE or pipe", os.read(master, 4096).decode())
            self.assertEqual(process.wait(timeout=2), 2)
        finally:
            os.close(master)
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / "skill"
            shutil.copytree(SKILL, skill)
            request = {"task": {"work": "planning"}, "constraints": {}, "usage": {}}
            request_path = Path(temporary) / "request.json"
            request_path.write_text(json.dumps(request))
            result = run_cli("--input", str(request_path), script=skill / "scripts" / "route.py")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["model"], "gpt-6.2-sol")
        missing = subprocess.run([sys.executable, str(ROUTE), "--input", "/missing/route.json"],
                                 text=True, capture_output=True)
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn("Traceback", missing.stderr)

    def test_flags_match_json_and_override_nested_values_including_false(self):
        request = {"task": {"work": "standard", "risks": {"high_stakes": True},
                            "failure": {"reasoning_gap": True}, "prior_important_miss": True},
                   "constraints": {"models": ["gpt-6.1-terra"], "efforts": ["high"]},
                   "usage": {"input_tokens": 100, "cached_input_tokens": 20,
                             "cache_write_tokens": 3, "output_tokens": 10,
                             "cache_reuse_confirmed": True}}
        expected_request = json.loads(json.dumps(request))
        expected_request["task"]["risks"]["high_stakes"] = False
        expected_request["task"]["failure"]["reasoning_gap"] = False
        expected_request["task"]["prior_important_miss"] = False
        expected_request["usage"]["cache_reuse_confirmed"] = False
        expected = decision(expected_request)
        result = run_cli(
            "--input", "-", "--work", "standard", "--no-risk", "high_stakes",
            "--no-failure", "reasoning_gap", "--no-prior-important-miss",
            "--model", "gpt-6.1-terra", "--effort", "high",
            "--input-tokens", "100", "--cached-input-tokens", "20",
            "--cache-write-tokens", "3", "--output-tokens", "10",
            "--no-cache-reuse-confirmed",
            input_text=json.dumps(request),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)

    def test_repeated_model_and_effort_flags_replace_json_lists(self):
        request = {"constraints": {"models": ["model-not-in-catalog"], "efforts": ["ultra"]}}
        result = run_cli("--input", "-", "--model", "gpt-6.1-terra", "--model", "gpt-6-astra",
                         "--effort", "medium", input_text=json.dumps(request))
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["tier"], "Standard")
        self.assertIn(output["model"], ("gpt-6.1-terra", "gpt-6-astra"))
        self.assertEqual(output["reasoning_effort"], "medium")

    def test_flags_work_without_json_without_waiting_for_stdin(self):
        process = subprocess.Popen([sys.executable, str(ROUTE), "--work", "bounded"],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        try:
            process.wait(timeout=5)
            exited_before_stdin_close = True
        except subprocess.TimeoutExpired:
            exited_before_stdin_close = False
        finally:
            if process.poll() is None:
                process.kill()
            stdout, stderr = process.communicate(timeout=5)
        self.assertTrue(exited_before_stdin_close,
                        "flags-only invocation waited for stdin while its pipe remained open")
        self.assertEqual(process.returncode, 0, stderr)
        self.assertEqual(json.loads(stdout)["floor"], "Fast")
        master, slave = pty.openpty()
        try:
            process = subprocess.run([sys.executable, str(ROUTE), "--work", "bounded"],
                                     stdin=slave, text=True, capture_output=True, timeout=5)
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["floor"], "Fast")

    def test_input_file_and_explicit_stdin_accept_flag_overlays(self):
        request = {"task": {"work": "bounded"}}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "request.json"
            path.write_text(json.dumps(request))
            from_file = run_cli("--input", str(path), "--work", "coding")
            from_stdin = run_cli("--input", "-", "--work", "coding", input_text=json.dumps(request))
        self.assertEqual(from_file.returncode, 0, from_file.stderr)
        self.assertEqual(from_stdin.returncode, 0, from_stdin.stderr)
        self.assertEqual(json.loads(from_file.stdout), json.loads(from_stdin.stdout))

    def test_invalid_cli_values_and_invalid_json_base_fail_cleanly(self):
        for arguments in (("--work", "made-up"), ("--risk", "unknown"),
                          ("--model", ""), ("--input-tokens", "-1"),
                          ("--no-review",), ("--wor", "bounded")):
            result = run_cli(*arguments)
            self.assertEqual(result.returncode, 2, arguments)
            self.assertEqual(result.stdout, "", arguments)
            self.assertNotIn("Traceback", result.stderr, arguments)
        for base in ("{", json.dumps({"task": "bad"}),
                     json.dumps({"task": {"risks": {"high_stakes": "bad"}}})):
            result = run_cli("--input", "-", "--work", "bounded", input_text=base)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)

    def test_last_risk_or_failure_flag_occurrence_wins(self):
        risk_false = run_cli("--work", "bounded", "--risk", "high_stakes",
                             "--no-risk", "high_stakes")
        risk_true = run_cli("--work", "bounded", "--no-risk", "high_stakes",
                            "--risk", "high_stakes")
        self.assertEqual(json.loads(risk_false.stdout)["floor"], "Fast")
        self.assertEqual(json.loads(risk_true.stdout)["floor"], "Premium")
        failure_false = run_cli("--work", "bounded", "--failure", "reasoning_gap",
                                "--no-failure", "reasoning_gap")
        failure_true = run_cli("--work", "bounded", "--no-failure", "reasoning_gap",
                               "--failure", "reasoning_gap")
        self.assertEqual(json.loads(failure_false.stdout)["floor"], "Fast")
        self.assertEqual(json.loads(failure_true.stdout)["floor"], "Standard")

    def test_help_is_complete_and_does_not_require_catalog(self):
        with tempfile.TemporaryDirectory() as temporary:
            script = Path(temporary) / "route.py"
            shutil.copy2(ROUTE, script)
            result = run_cli("--help", script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("--work", "--review", "--selected-tier", "--risk", "--no-risk",
                     "--failure", "--no-failure", "--prior-important-miss",
                     "--model", "--effort", "--input-tokens", "--cached-input-tokens",
                     "--cache-write-tokens", "--output-tokens", "--cache-reuse-confirmed",
                     "JSON request", "override", "availability", "Copilot",
                     "security_sensitive (security)", "important_review_miss", "context_does_not_fit",
                     "low, medium, high, xhigh, max, ultra", "rate threshold uses their sum",
                     "Planning uses its catalog pool", "diagnostics", "effective minimum",
                     "do not", "grant dispatch permission"):
            self.assertIn(text, result.stdout)


if __name__ == "__main__":
    unittest.main()
