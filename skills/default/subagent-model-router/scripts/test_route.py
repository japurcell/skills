import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
PUBLISHED_ROUTE = SKILL / "scripts" / "route.py"
fixture_route = PUBLISHED_ROUTE


def pin_test_catalog(catalog):
    """Set historical routing records and ordered chips on a disposable catalog."""
    historical = {
        "gpt-6-luna": ("GPT 6 Luna", "luna", ("medium",), {}),
        "gpt-6.2-sol": ("GPT 6.2 Sol", "sol", ("medium", "high"), {
            "plan_any_of": ["copilot-pro-plus", "copilot-max", "copilot-business",
                            "copilot-enterprise", "annual-copilot-pro-plus"],
        }),
    }
    for key in tuple(catalog["retired_models"]):
        if key.casefold().replace(" ", "-") in historical:
            del catalog["retired_models"][key]
    for model_id, (name, family, efforts, eligibility) in historical.items():
        catalog["models"][model_id] = {
            "display_name": name, "provider": "OpenAI", "family": family, "availability": "GA",
            "eligibility": eligibility, "effort_eligibility": {}, "efforts": list(efforts),
            "effort_evidence": dict.fromkeys(efforts, "legacy_routing"), "routing_policy": "automatic",
            "rates": [row.copy() for row in FIXED_RATES[model_id]], "verification": {},
        }
    categories = {
        "Simple": ("medium", ("gpt-6-luna", "claude-haiku-5.5", "gpt-5.6-luna",
                              "mai-code-2-flash", "mai-code-1.1-flash")),
        "Normal": ("medium", ("gpt-6.2-sol", "gpt-6.1-sol", "gpt-6.1-terra", "gpt-6-sol",
                              "gemini-4-neon", "gpt-5.3-codex", "gpt-6-luna")),
        "Hard": ("high", ("gpt-6.2-sol", "claude-opus-5.5", "gpt-6.1-sol", "gpt-6-sol")),
        "Premium": ("medium", ("gpt-6.2-astra", "gpt-6-astra", "claude-fable-5.2",
                               "claude-fable-5.1", "claude-fable-5")),
    }
    for category, (effort, models) in categories.items():
        catalog["categories"][category]["models"] = [{"id": model, "effort": effort} for model in models]


def setUpModule():
    global fixture_route
    with ExitStack() as stack:
        fixture_route = stack.enter_context(copied_skill()) / "scripts/route.py"
        unittest.addModuleCleanup(stack.pop_all().close)

# USD per million tokens for historical pricing assertions.
FIXED_RATES = {
    "gpt-6-luna": [
        {"condition": "≤272K", "input": 0.1, "cached_input": 0.01, "cache_write": 0.125, "output": 0.5},
        {"condition": ">272K", "input": 0.2, "cached_input": 0.02, "cache_write": 0.25, "output": 0.75},
    ],
    "claude-haiku-5.5": [
        {"condition": "≤100K", "input": 0.1, "cached_input": 0.01, "cache_write": 0.125, "output": 0.5},
        {"condition": ">100K", "input": 0.5, "cached_input": 0.05, "cache_write": 0.625, "output": 2.5},
    ],
    "gpt-5.6-luna": [
        {"condition": "≤200K", "input": 0.2, "cached_input": 0.02, "cache_write": 0.25, "output": 1.2},
        {"condition": ">200K", "input": 0.4, "cached_input": 0.04, "cache_write": 0.5, "output": 1.8},
    ],
    "claude-sonnet-5.5": [
        {"condition": "default", "input": 2.0, "cached_input": 0.1, "cache_write": 2.5, "output": 10.0},
    ],
    "gemini-4-neon": [
        {"condition": "default", "input": 3.0, "cached_input": 0.15, "cache_write": None, "output": 15.0},
    ],
    "gpt-5.4-nano": [
        {"condition": "default", "input": 0.2, "cached_input": 0.02, "cache_write": None, "output": 1.25},
    ],
    "gpt-6.1-sol": [
        {"condition": "≤272K", "input": 2.0, "cached_input": 0.1, "cache_write": 2.5, "output": 10.0},
        {"condition": ">272K", "input": 4.0, "cached_input": 0.2, "cache_write": 5.0, "output": 15.0},
    ],
    "gpt-6.2-sol": [
        {"condition": "≤272K", "input": 2.0, "cached_input": 0.1, "cache_write": 2.5, "output": 10.0},
        {"condition": ">272K", "input": 4.0, "cached_input": 0.2, "cache_write": 5.0, "output": 15.0},
    ],
}


def run_cli(*arguments, input_text=None, script=None):
    return subprocess.run([sys.executable, str(script or fixture_route), *arguments], input=input_text,
                          text=True, capture_output=True, check=False)


def run_route(value, script=None):
    return run_cli(input_text=json.dumps(value), script=script)


def decision(value, script=None):
    result = run_route(value, script=script)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


@contextmanager
def copied_skill():
    with tempfile.TemporaryDirectory() as temporary:
        skill = shutil.copytree(SKILL, Path(temporary) / "skill")
        path = skill / "reference/catalog.json"
        catalog = json.loads(path.read_text())
        pin_test_catalog(catalog)
        path.write_text(json.dumps(catalog))
        yield skill


@contextmanager
def copied_catalog():
    with copied_skill() as skill:
        path = skill / "reference" / "catalog.json"
        yield skill / "scripts" / "route.py", path, json.loads(path.read_text())


def set_fixed_rates(catalog, *models):
    for model in models:
        catalog["models"][model]["rates"] = [row.copy() for row in FIXED_RATES[model]]


def set_category_order(path, catalog, category, models, effort=None):
    chips = [{"id": model} for model in models]
    if effort is not None:
        for chip in chips:
            chip["effort"] = effort
    catalog["categories"][category]["models"] = chips
    path.write_text(json.dumps(catalog))


def exact_model(model, effort=None):
    constraints = {"models": [model], "model_source": "exact"}
    if effort:
        constraints["efforts"] = [effort]
    return constraints


class RouterCliTests(unittest.TestCase):
    def test_historical_catalog_fixture_survives_model_retirement(self):
        with copied_catalog() as (script, path, catalog):
            for model_id in ("gpt-6-luna", "gpt-6.2-sol"):
                retired = catalog["models"].pop(model_id)
                catalog["retired_models"][model_id] = {
                    "display_name": retired["display_name"], "retired_on": "2026-12-16",
                }
            for category in catalog["categories"].values():
                category["models"] = [chip for chip in category["models"] if chip["id"] in catalog["models"]]
            path.write_text(json.dumps(catalog))
            for model_id in ("gpt-6-luna", "gpt-6.2-sol"):
                result = decision({"constraints": exact_model(model_id)}, script=script)
                self.assertEqual(result["diagnostics"]["rejections"][0]["codes"], ["retired"])

            pin_test_catalog(catalog)
            path.write_text(json.dumps(catalog))
            for work, expected in (("bounded", "gpt-6-luna"), ("planning", "gpt-6.2-sol")):
                with self.subTest(work=work):
                    self.assertEqual(decision({"task": {"work": work}}, script=script)["model"], expected)

    def test_published_catalog_is_valid(self):
        checked = run_cli("--validate-catalog", script=PUBLISHED_ROUTE)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(json.loads(checked.stdout), {"valid": True, "errors": []})

    def test_effective_restrictions_match_dispatch_eligibility(self):
        spec = spec_from_file_location("router", fixture_route)
        router = module_from_spec(spec)
        spec.loader.exec_module(router)
        today = date(2026, 12, 16)
        catalog = router._valid_catalog(today)
        model_id = "gpt-6.2-sol"
        model = catalog["models"][model_id]
        model["eligibility"] = {
            "plan_any_of": ["copilot-pro-plus", "copilot-max"],
            "surface_any_of": ["vscode", "copilot-cli"],
            "special_retention_confirmation_required": True,
            "enterprise_default_enabled": False,
            "special_conditions": "Model condition.",
        }
        effort = model["effort_eligibility"]["high"] = {
            "plan_any_of": ["copilot-pro-plus", "copilot-enterprise"],
            "surface_any_of": ["vscode", "github.com"],
            "special_retention_confirmation_required": False,
            "enterprise_default_enabled": True,
            "special_conditions": "Effort condition.",
        }
        constraints = {**exact_model(model_id, "high"), "special_retention_confirmed": True}
        request = {"constraints": constraints}
        result = router.decide(catalog, request, today)
        self.assertTrue(result["route_available"])
        restrictions = result["catalog_restrictions"]
        self.assertEqual(restrictions["plan_any_of"], ["copilot-pro-plus"])
        self.assertEqual(restrictions["surface_any_of"], ["vscode"])
        self.assertTrue(restrictions["special_retention_confirmation_required"])
        self.assertFalse(restrictions["enterprise_default_enabled"])
        self.assertIn("Model condition.", restrictions["special_conditions"])
        self.assertIn("Effort condition.", restrictions["special_conditions"])
        for plan, surface, available in (
            ("copilot-pro-plus", "vscode", True),
            ("copilot-enterprise", "vscode", False),
            ("copilot-pro-plus", "github.com", False),
        ):
            supplied = dict(constraints, plan=plan, surface=surface)
            self.assertEqual(router.decide(catalog, {"constraints": supplied}, today)["route_available"], available)
        effort["plan_any_of"] = ["copilot-enterprise"]
        self.assertFalse(router.decide(catalog, request, today)["route_available"])
        effort["plan_any_of"] = ["copilot-pro-plus"]
        effort["surface_any_of"] = ["github.com"]
        self.assertFalse(router.decide(catalog, request, today)["route_available"])

        effort["surface_any_of"] = ["vscode"]
        model["eligibility"].update(
            retired_for_most_users_on="2026-12-15",
            retirement_exception_plans=["copilot-pro-plus", "annual-copilot-pro-plus"],
        )
        effort.update(
            retired_for_most_users_on="2026-12-17",
            retirement_exception_plans=["annual-copilot-pro-plus", "copilot-max"],
        )
        supplied = {"constraints": dict(constraints, plan="copilot-pro-plus")}
        interim = router.decide(catalog, supplied, today)
        self.assertTrue(interim["route_available"])
        restrictions = interim["catalog_restrictions"]
        self.assertEqual(restrictions["retired_for_most_users_on"], "2026-12-15")
        self.assertEqual(restrictions["retirement_exception_plans"],
                         ["copilot-pro-plus", "annual-copilot-pro-plus"])
        self.assertEqual(restrictions["additional_retirement_cutoffs"], [{
            "retired_for_most_users_on": "2026-12-17",
            "retirement_exception_plans": ["annual-copilot-pro-plus", "copilot-max"],
        }])
        self.assertFalse(router.decide(catalog, supplied, date(2026, 12, 17))["route_available"])

        model["eligibility"]["plan_any_of"].append("annual-copilot-pro-plus")
        effort["plan_any_of"].append("annual-copilot-pro-plus")
        effort["retired_for_most_users_on"] = "2026-12-15"
        self.assertFalse(router.decide(catalog, supplied, today)["route_available"])
        supplied["constraints"]["plan"] = "annual-copilot-pro-plus"
        coincident = router.decide(catalog, supplied, today)
        self.assertTrue(coincident["route_available"])
        self.assertEqual(coincident["catalog_restrictions"]["retirement_exception_plans"],
                         ["annual-copilot-pro-plus"])
        self.assertNotIn("additional_retirement_cutoffs", coincident["catalog_restrictions"])

    def test_cutoffs_apply_to_automatic_routes_and_exact_pins(self):
        spec = spec_from_file_location("router", fixture_route)
        router = module_from_spec(spec)
        spec.loader.exec_module(router)
        today = date(2026, 12, 16)
        catalog = router._valid_catalog(today)
        for model_id, qualified_plan in (
            ("claude-sonnet-4.6", "annual-copilot-pro"),
            ("claude-opus-4.8", "annual-copilot-pro-plus"),
        ):
            for plan in (None, "copilot-pro-plus", qualified_plan):
                constraints = exact_model(model_id)
                if plan is not None:
                    constraints["plan"] = plan
                result = router.decide(catalog, {"constraints": constraints}, today)
                self.assertEqual(result["route_available"], plan == qualified_plan, (model_id, plan))

        model_id = "gpt-6.2-sol"
        model = catalog["models"][model_id]
        model["eligibility"] = {
            "retired_for_most_users_on": "2026-12-16",
            "plan_any_of": ["copilot-pro-plus", "annual-copilot-pro-plus"],
        }
        model["effort_eligibility"] = {}
        for constraints in ({"models": [model_id]}, exact_model(model_id)):
            for plan in (None, "copilot-pro-plus", "annual-copilot-pro-plus"):
                request = {"task": {"work": "coding"}, "constraints": dict(constraints)}
                if plan is not None:
                    request["constraints"]["plan"] = plan
                self.assertTrue(router.decide(catalog, request, date(2026, 12, 15))["route_available"])
                for when in (today, date(2026, 12, 17)):
                    with self.subTest(constraints=constraints, plan=plan, when=when):
                        result = router.decide(catalog, request, when)
                        self.assertFalse(result["route_available"])
                        self.assertIn(["retirement_cutoff_reached"],
                                      [item["codes"] for item in result["diagnostics"]["rejections"]])

        model["eligibility"]["retirement_exception_plans"] = ["annual-copilot-pro-plus"]
        model["effort_eligibility"]["high"] = {"retired_for_most_users_on": "2026-12-15"}
        request = {"constraints": {**exact_model(model_id, "medium"), "plan": "annual-copilot-pro-plus"}}
        self.assertTrue(router.decide(catalog, request, today)["route_available"])
        request["constraints"]["efforts"] = ["high"]
        self.assertFalse(router.decide(catalog, request, today)["route_available"])
        model["effort_eligibility"]["high"]["retirement_exception_plans"] = ["copilot-pro-plus"]
        request["constraints"]["plan"] = "copilot-pro-plus"
        self.assertFalse(router.decide(catalog, request, today)["route_available"])

    def test_rejection_collector_explains_skipped_chips_on_success(self):
        spec = spec_from_file_location("router", fixture_route)
        router = module_from_spec(spec)
        spec.loader.exec_module(router)
        today = date.today()
        catalog = router._valid_catalog(today)
        catalog["categories"]["Normal"]["models"] = [
            {"id": "gpt-6.2-sol", "effort": "medium"}, {"id": "gpt-6.1-sol", "effort": "medium"},
        ]
        catalog["categories"]["Hard"]["models"] = [{"id": "gpt-6.2-sol", "effort": "high"}]
        request = {
            "task": {"previous_category": "Normal", "failed_model": "gpt-6.2-sol",
                     "failed_effort": "medium", "failure": {"unsupported_effort": True}},
            "constraints": {"models": ["gpt-6.2-sol"]},
        }
        evidence = []
        result = router.decide(catalog, request, today, rejection_collector=evidence)
        self.assertEqual(result, router.decide(catalog, request, today))
        self.assertEqual((result["model"], result["category"], result["reasoning_effort"]),
                         ("gpt-6.2-sol", "Hard", "high"))
        self.assertIn({
            "model": "gpt-6.2-sol", "codes": ["failed_effort"], "category": "Normal",
            "tiers": ["Normal"], "efforts": ["medium"],
        }, evidence)
        self.assertTrue(any(item["codes"] == ["outside_allowlist"] for item in evidence))
        request["task"]["exact_category"] = True
        request["task"]["selected_category"] = "Normal"
        blocked_evidence = []
        blocked = router.decide(catalog, request, today, rejection_collector=blocked_evidence)
        self.assertEqual(blocked, router.decide(catalog, request, today))
        self.assertFalse(blocked["route_available"])
        self.assertEqual([item for item in blocked_evidence if item["codes"] != ["outside_allowlist"]],
                         blocked["diagnostics"]["rejections"])

    def test_exact_model_overrides_category_and_retains_effort(self):
        for effort, effective in ((None, "medium"), ("medium", "medium")):
            with self.subTest(effort=effort):
                actual = decision({"task": {"review": "security"}, "constraints": exact_model("gpt-6-luna", effort)})
                self.assertTrue(actual["route_available"])
                self.assertEqual((actual["model"], actual["floor"], actual["tier"], actual["reasoning_effort"]),
                                 ("gpt-6-luna", "Hard", "Normal", effective))
                self.assertIn("Hard", actual["reason"])
                self.assertIn("Normal", actual["reason"])
                self.assertEqual(actual["fallbacks"], [])
        authorized = decision({"task": {"selected_category": "Premium", "premium_authorized": True},
                               "constraints": exact_model("gpt-6.2-astra")})
        self.assertEqual((authorized["floor"], authorized["tier"], authorized["model"]),
                         ("Normal", "Premium", "gpt-6.2-astra"))

    def test_family_tags_respect_policy_and_stay_within_membership(self):
        members = ["gpt-6-luna", "gpt-5.6-luna"]
        for task, models, expected_code in (
            ({"work": "planning"}, members, "below_minimum"),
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
                actual = decision({"task": {"review": "security"}, "constraints": exact_model(model, effort)})
                self.assertFalse(actual["route_available"])
                self.assertIn(expected_code, actual["diagnostics"]["rejections"][0]["codes"])
        astra = decision({"constraints": exact_model("gpt-6.2-astra")})
        self.assertEqual(astra["model"], "gpt-6.2-astra")

    def test_model_source_flag_and_json_precedence(self):
        task = {"work": "review", "review": "security"}
        request = {"task": task, "constraints": exact_model("gpt-6-luna")}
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

    def test_public_cli_category_and_effort_policy(self):
        cases = (
            (("--work", "coding"), "Normal"),
            (("--work", "bounded"), "Simple"),
            (("--work", "exploration"), "Simple"),
            (("--work", "standard"), "Normal"),
            (("--review", "mechanical"), "Simple"),
            (("--work", "coding", "--risk", "high_stakes"), "Hard"),
            (("--work", "planning"), "Hard"),
            (("--work", "execplan"), "Hard"),
            (("--review", "substantive"), "Normal"),
            (("--review", "security"), "Hard"),
        )
        for arguments, category in cases:
            with self.subTest(arguments=arguments):
                result = run_cli(*arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)
                self.assertEqual(output["floor"], category)
                self.assertTrue(output["route_available"])
                for entry in (output, *output["fallbacks"]):
                    if entry["effort_policy"] == "host_default":
                        self.assertIsNone(entry["reasoning_effort"])
                    else:
                        self.assertEqual(entry["effort_policy"], "explicit")
                        self.assertIsNotNone(entry["reasoning_effort"])
        constrained = json.loads(run_cli("--work", "coding", "--effort", "high").stdout)
        self.assertEqual((constrained["effort_policy"], constrained["reasoning_effort"]), ("explicit", "high"))
        with copied_catalog() as (route, path, data):
            model = data["models"]["gpt-6-luna"]
            model["efforts"].append("host_default")
            model["effort_evidence"]["host_default"] = model["effort_evidence"]["medium"]
            data["categories"]["Simple"]["models"] = [{"id": "gpt-6-luna", "effort": "host_default"}]
            path.write_text(json.dumps(data))
            output = json.loads(run_cli("--work", "bounded", script=route).stdout)
            self.assertEqual((output["effort_policy"], output["reasoning_effort"]), ("host_default", None))

    def test_bounded_routing_follows_chip_order(self):
        with copied_catalog() as (route, path, data):
            ids = ["gpt-6-luna", "claude-haiku-5.5", "mai-code-2-flash"]
            data["categories"]["Simple"] = {"default_effort": "medium", "models": [{"id": model} for model in ids]}
            path.write_text(json.dumps(data))
            result = json.loads(run_cli("--work", "bounded", "--exact-category",
                                        "--selected-category", "Simple", script=route).stdout)
            self.assertEqual([result["model"], *(entry["model"] for entry in result["fallbacks"])], ids)

    def test_excluded_gemini_models_cannot_be_requested(self):
        for model in ("gemini-4-argon", "gemini-4-hydrogen", "gemini-4-carbon"):
            with self.subTest(model=model):
                result = decision({"constraints": {"models": [model]}})
                self.assertFalse(result["route_available"])
                self.assertIsNone(result["model"])
                self.assertEqual(result["fallback"], "none")

    def test_load_catalog_preserves_filtered_three_value_interface(self):
        spec = spec_from_file_location("router_for_interface_test", fixture_route)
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
        task = {"work": "coding", "selected_category": "Premium", "premium_authorized": True}
        result = decision({"task": task, "constraints": {"efforts": ["medium"]}})
        self.assertFalse(result["route_available"])
        self.assertEqual(result["fallbacks"], [])
        for model in ("claude-fable-5.2", "gpt-6.2-astra"):
            with self.subTest(model=model):
                untagged = decision({"task": task, "constraints": {"models": [model]}})
                self.assertFalse(untagged["route_available"])
                self.assertIn("policy_excluded", untagged["diagnostics"]["rejections"][0]["codes"])
                exact = decision({"task": {"work": "coding"},
                                  "constraints": {**exact_model(model), "special_retention_confirmed": True}})
                self.assertEqual(exact["model"], model)
                self.assertEqual(exact["fallbacks"], [])

    def test_no_match_keeps_no_route_distinct_from_effort_omission(self):
        result = run_cli("--work", "coding", "--model", "no-such-model")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertFalse(output["route_available"])
        self.assertIsNone(output["model"])
        self.assertIsNone(output["reasoning_effort"])

    def test_unavailable_route_diagnostics_distinguish_catalog_causes(self):
        for model, code in (("gpt-6-luna", "below_minimum"), ("abc-nonexistent", "not_in_catalog")):
            with self.subTest(model=model):
                output = json.loads(run_cli("--review", "security", "--model", model).stdout)
                self.assertFalse(output["route_available"])
                self.assertEqual(output["floor"], "Hard")
                self.assertIsNone(output["model"])
                self.assertIsNone(output["tier"])
                self.assertIn("No catalog configuration", output["reason"])
                self.assertEqual(output["diagnostics"], {"effective_minimum": "Hard", "rejections": [
                    {"model": model, "codes": [code], "category": None, "tiers": [], "efforts": []}
                ]})
        control = json.loads(run_cli("--work", "bounded", "--model", "gpt-6-luna").stdout)
        self.assertTrue(control["route_available"])
        self.assertEqual(control["model"], "gpt-6-luna")
        self.assertNotIn("diagnostics", control)

    def test_diagnostics_preserve_category_order_and_deduplicate_requested_ids(self):
        result = decision({"task": {"review": "security"},
                           "constraints": {"models": ["gpt-6-luna", "abc-nonexistent",
                                                      "gpt-6-luna", "gpt-6.2-sol"],
                                           "efforts": ["low"]}})
        rejections = result["diagnostics"]["rejections"]
        self.assertEqual([(item["model"], item["codes"]) for item in rejections], [
            ("gpt-6.2-sol", ["effort_mismatch"]), ("gpt-6-luna", ["below_minimum"]),
            ("abc-nonexistent", ["not_in_catalog"]),
        ])
        self.assertEqual(rejections[0]["tiers"], ["Hard"])
        self.assertEqual(rejections[0]["efforts"], ["medium", "high"])

    def test_policy_exclusions_and_explicit_only_allowlist_diagnostics(self):
        for model in ("gemini-4-argon", "gemini-999-argon", "gpt-6.2-astra"):
            result = decision({"task": {"work": "bounded"}, "constraints": {"models": [model]}})
            self.assertFalse(result["route_available"])
            self.assertEqual(result["diagnostics"]["rejections"][0]["codes"], ["policy_excluded"])

    def test_empty_hard_category_and_escalated_minimum_diagnostics(self):
        with copied_catalog() as (route, path, data):
            data["categories"]["Hard"]["models"] = []
            path.write_text(json.dumps(data))
            result = run_cli("--work", "planning", script=route)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["diagnostics"]["rejections"][0]["codes"],
                             ["no_eligible_chips"])
        escalated = decision({"task": {"work": "bounded", "previous_category": "Simple",
                                      "failure": {"reasoning_gap": True}},
                              "constraints": {"models": ["gpt-6-luna"], "efforts": ["low"]}})
        self.assertEqual(escalated["diagnostics"]["effective_minimum"], "Normal")
        self.assertEqual(escalated["diagnostics"]["rejections"][0]["codes"], ["effort_mismatch"])
        self.assertEqual(escalated["diagnostics"]["rejections"][0]["efforts"], ["medium"])

    def test_valid_unsupported_effort_is_diagnosed_and_invalid_effort_is_error(self):
        unsupported = run_cli("--work", "planning", "--model", "gpt-6.2-sol", "--effort", "xhigh")
        self.assertEqual(unsupported.returncode, 0, unsupported.stderr)
        output = json.loads(unsupported.stdout)
        self.assertEqual(output["diagnostics"]["rejections"][0]["codes"], ["effort_mismatch"])
        self.assertEqual(output["diagnostics"]["rejections"][0]["efforts"], ["medium", "high"])
        invalid = run_route({"constraints": {"efforts": ["invented"]}})
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(invalid.stdout, "")
        self.assertIn("constraints.efforts", invalid.stderr)

    def test_empty_allowlist_and_fully_policy_filtered_pool_diagnostics(self):
        empty = decision({"task": {"work": "standard"}, "constraints": {"models": []}})
        self.assertEqual(empty["diagnostics"]["rejections"][0]["codes"], ["empty_allowlist"])
        with copied_catalog() as (route, path, data):
            for name in ("Normal", "Hard"):
                for chip in data["categories"][name]["models"]:
                    data["models"][chip["id"]]["routing_policy"] = "prohibited"
            path.write_text(json.dumps(data))
            result = run_cli("--work", "standard", script=route)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertFalse(output["route_available"])
        rejections = output["diagnostics"]["rejections"]
        self.assertEqual({entry["category"] for entry in rejections}, {"Normal", "Hard"})
        self.assertTrue(all(entry["codes"] == ["policy_excluded"] for entry in rejections))

    def test_effort_policy_json_cli_parity_and_help(self):
        request = {"task": {"work": "coding", "risks": {"unusually_difficult": True}}}
        from_json = decision(request)
        from_flags = json.loads(run_cli("--input", "-", "--work", "coding",
                                        "--risk", "unusually_difficult",
                                        input_text=json.dumps(request)).stdout)
        self.assertEqual(from_flags, from_json)
        help_text = run_cli("--help").stdout
        self.assertIn("--effort LEVEL", help_text)
        self.assertIn("replaces JSON list", help_text)

    def test_review_default_respects_escalation_without_usage(self):
        with copied_catalog() as (route, path, catalog):
            set_category_order(path, catalog, "Hard", ["gpt-6.2-sol"], "high")
            result = decision({"task": {"work": "standard", "review": "substantive",
                                        "prior_important_miss": True}}, script=route)
        self.assertEqual((result["floor"], result["model"], result["reasoning_effort"]),
                         ("Hard", "gpt-6.2-sol", "high"))
        self.assertIsNone(result["estimated_cost_usd"])
        self.assertFalse(result["cost_minimum_verified"])

    def test_equal_price_preserves_chip_order(self):
        with copied_catalog() as (route, path, catalog):
            set_fixed_rates(catalog, "gpt-6.2-sol", "gpt-6.1-sol")
            set_category_order(path, catalog, "Hard", ["gpt-6.2-sol", "gpt-6.1-sol"], "high")
            result = decision({"task": {"risks": {"high_stakes": True}},
                               "constraints": {"models": ["gpt-6.1-sol", "gpt-6.2-sol"]},
                               "usage": {"input_tokens": 1000, "output_tokens": 1000}}, script=route)
        self.assertEqual(result["model"], "gpt-6.2-sol")
        self.assertEqual(result["fallback"]["model"], "gpt-6.1-sol")

    def test_minimal_planning_request_has_primary_and_alternative(self):
        with copied_catalog() as (route, path, catalog):
            set_category_order(path, catalog, "Hard", ["gpt-6.2-sol", "claude-opus-5.5"], "high")
            result = decision({"task": {"work": "planning"}}, script=route)
        self.assertTrue(result["route_available"])
        self.assertEqual((result["floor"], result["model"], result["reasoning_effort"]),
                         ("Hard", "gpt-6.2-sol", "high"))
        self.assertEqual(result["fallback"]["model"], "claude-opus-5.5")
        self.assertFalse(result["availability_verified"])
        self.assertFalse(result["cost_minimum_verified"])
        self.assertIsNone(result["estimated_cost_usd"])

    def test_planning_respects_floor_and_explicit_constraints(self):
        alternative = decision({"task": {"work": "execplan"}, "constraints": {"models": ["gpt-6-sol"]}})
        self.assertEqual((alternative["model"], alternative["reasoning_effort"]), ("gpt-6-sol", "high"))
        override = decision({"task": {"work": "planning"}, "constraints": exact_model("gpt-6.1-terra")})
        self.assertEqual((override["floor"], override["tier"], override["model"]),
                         ("Hard", "Normal", "gpt-6.1-terra"))
        blocked = decision({"task": {"work": "planning"},
                            "constraints": {"models": ["gpt-6.1-terra", "gpt-6-astra"]}})
        self.assertFalse(blocked["route_available"])
        self.assertEqual([entry["codes"] for entry in blocked["diagnostics"]["rejections"]],
                         [["below_minimum"], ["policy_excluded"]])

    def test_risk_review_and_escalation_floors(self):
        ordinary = decision({"task": {"review": "substantive"}})
        self.assertEqual(ordinary["floor"], "Normal")
        security = decision({"task": {"review": "security"}})
        self.assertEqual(security["floor"], "Hard")
        mechanical = decision({"task": {"review": "mechanical"}})
        self.assertEqual(mechanical["floor"], "Simple")
        previous = decision({"task": {"work": "bounded", "selected_tier": "Standard",
                                      "failure": {"reasoning_gap": True}}})
        self.assertEqual(previous["effective_minimum"], "Hard")
        context = decision({"task": {"work": "bounded", "failure": {"context_does_not_fit": True}}})
        self.assertEqual(context["floor"], "Simple")

    def test_bounded_exploration_is_fast_and_risks_raise_floor(self):
        result = decision({"task": {"work": "exploration"}})
        self.assertEqual(result["floor"], "Simple")
        risk = decision({"task": {"work": "exploration", "risks": {"high_stakes": True}}})
        self.assertEqual(risk["floor"], "Hard")
        substantive = decision({"task": {"work": "standard"}})
        self.assertEqual(substantive["floor"], "Normal")

    def test_token_estimates_and_threshold_pricing(self):
        request = {"task": {"work": "bounded"},
                   "constraints": {"models": ["claude-haiku-5.5", "gpt-5.6-luna"]},
                   "usage": {"input_tokens": 150000, "output_tokens": 2000}}
        with copied_catalog() as (route, path, catalog):
            set_fixed_rates(catalog, *request["constraints"]["models"])
            set_category_order(path, catalog, "Simple", request["constraints"]["models"])
            result = decision(request, script=route)
            request["constraints"]["models"] = ["claude-haiku-5.5"]
            self.assertEqual(decision(request, script=route)["estimated_cost_usd"], 0.08)
        self.assertEqual(result["estimated_cost_usd"], 0.08)
        self.assertEqual(result["fallbacks"][0]["estimated_cost_usd"], 0.0324)
        self.assertEqual(result["model"], "claude-haiku-5.5")
        self.assertFalse(result["cost_minimum_verified"])

    def test_cache_rates_and_write_threshold(self):
        with copied_catalog() as (route, path, catalog):
            set_fixed_rates(catalog, "claude-haiku-5.5", "claude-sonnet-5.5")
            path.write_text(json.dumps(catalog))
            request = {"task": {"work": "bounded"}, "constraints": {"models": ["claude-haiku-5.5"]},
                       "usage": {"input_tokens": 100000, "cache_write_tokens": 1, "output_tokens": 0}}
            self.assertEqual(decision(request, script=route)["estimated_cost_usd"], 0.050000625)
            request = {"constraints": exact_model("claude-sonnet-5.5"),
                       "usage": {"input_tokens": 0, "cached_input_tokens": 100000,
                                 "output_tokens": 1000, "cache_reuse_confirmed": True}}
            self.assertEqual(decision(request, script=route)["estimated_cost_usd"], 0.02)
            request["usage"]["cache_reuse_confirmed"] = False
            self.assertEqual(decision(request, script=route)["estimated_cost_usd"], 0.21)

    def test_unknown_price_and_unprovided_estimates_do_not_imply_free(self):
        with copied_catalog() as (route, path, catalog):
            set_fixed_rates(catalog, "gpt-5.4-nano")
            path.write_text(json.dumps(catalog))
            request = {"constraints": exact_model("gpt-5.4-nano"), "task": {"work": "bounded"},
                       "usage": {"input_tokens": 1000, "cache_write_tokens": 1000, "output_tokens": 0}}
            result = decision(request, script=route)
            self.assertIsNone(result["estimated_cost_usd"])
            self.assertTrue(result["catalog_restrictions"])
            request["usage"] = {"input_tokens": None, "output_tokens": 0}
            self.assertIsNone(decision(request, script=route)["estimated_cost_usd"])
            request["usage"] = {"input_tokens": 1000, "cached_input_tokens": None, "output_tokens": 0}
            self.assertIsNone(decision(request, script=route)["estimated_cost_usd"])

    def test_promotion_expiry_boundaries(self):
        with copied_catalog() as (route, path, data):
            set_fixed_rates(data, "gemini-4-neon")
            request = {"task": {"work": "standard"}, "constraints": {"models": ["gemini-4-neon"]},
                       "usage": {"input_tokens": 1000, "output_tokens": 1000}}
            data["models"]["gemini-4-neon"]["rates"][0]["condition"] = f"promotional before {date.today().isoformat()}"
            path.write_text(json.dumps(data))
            self.assertIsNone(json.loads(run_route(request, route).stdout)["estimated_cost_usd"])
            data["models"]["gemini-4-neon"]["rates"][0]["condition"] = f"promotional through {date.today().isoformat()}"
            path.write_text(json.dumps(data))
            self.assertIsNotNone(json.loads(run_route(request, route).stdout)["estimated_cost_usd"])

            data["models"]["gemini-4-neon"]["rates"].append({
                "condition": "default", "input": 4, "cached_input": 0.2,
                "cache_write": None, "output": 20,
            })
            path.write_text(json.dumps(data))
            self.assertEqual(json.loads(run_route(request, route).stdout)["estimated_cost_usd"], 0.018)
            data["models"]["gemini-4-neon"]["rates"][0]["condition"] = f"promotional before {date.today().isoformat()}"
            path.write_text(json.dumps(data))
            self.assertEqual(json.loads(run_route(request, route).stdout)["estimated_cost_usd"], 0.024)

    def test_catalog_drift_and_retired_candidate_fail_closed(self):
        with copied_catalog() as (route, path, data):
            data["categories"]["Simple"]["models"][0]["id"] = "gpt-5.4"
            path.write_text(json.dumps(data))
            result = run_route({}, route)
            self.assertEqual(result.returncode, 1)
            self.assertIn("unknown_model", result.stdout)
            data["categories"].pop("Simple")
            path.write_text(json.dumps(data))
            result = run_route({}, route)
            self.assertEqual(result.returncode, 1)
            self.assertIn("invalid_categories", result.stdout)

    def test_invalid_task_and_usage_diagnostics(self):
        for value in ({"task": {"risks": {"security_sensitive": "true"}}},
                      {"task": {"risks": {"security_sensitiv": True}}},
                      {"task": {"selected_tier": {"tier": "Premium"}}},
                      {"usage": {"input_tokens": -1}}):
            result = run_route(value)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
        invalid = run_cli(input_text="{")
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("invalid JSON", invalid.stderr)

    def test_help_tty_and_copied_skill_file(self):
        import pty

        help_result = run_cli("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("use --input - to merge stdin JSON", help_result.stdout)
        for flags in ((), ("--input", "-", "--work", "bounded")):
            with self.subTest(flags=flags):
                master, slave = pty.openpty()
                try:
                    process = subprocess.Popen([sys.executable, str(fixture_route), *flags], stdin=slave,
                                               stdout=slave, stderr=slave, close_fds=True)
                    os.close(slave)
                    ready, _, _ = select.select([master], [], [], 2)
                    self.assertTrue(ready)
                    self.assertIn("use --input FILE or pipe", os.read(master, 4096).decode())
                    self.assertEqual(process.wait(timeout=2), 2)
                finally:
                    os.close(master)
        with copied_catalog() as (route, path, catalog):
            set_category_order(path, catalog, "Hard", ["gpt-6.2-sol"], "high")
            skill = route.parents[1]
            request = {"task": {"work": "planning"}, "constraints": {}, "usage": {}}
            request_path = skill.parent / "request.json"
            request_path.write_text(json.dumps(request))
            result = run_cli("--input", str(request_path), script=route)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["model"], "gpt-6.2-sol")
        missing = run_cli("--input", "/missing/route.json")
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
        self.assertEqual(output["tier"], "Normal")
        self.assertIn(output["model"], ("gpt-6.1-terra", "gpt-6-astra"))
        self.assertEqual(output["reasoning_effort"], "medium")

    def test_flags_work_without_json_without_waiting_for_stdin(self):
        import pty

        process = subprocess.Popen([sys.executable, str(fixture_route), "--work", "bounded"],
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
        self.assertEqual(json.loads(stdout)["floor"], "Simple")
        master, slave = pty.openpty()
        try:
            process = subprocess.run([sys.executable, str(fixture_route), "--work", "bounded"],
                                     stdin=slave, text=True, capture_output=True, timeout=5)
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["floor"], "Simple")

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
        self.assertEqual(json.loads(risk_false.stdout)["floor"], "Simple")
        self.assertEqual(json.loads(risk_true.stdout)["floor"], "Hard")
        failure_false = run_cli("--work", "bounded", "--failure", "reasoning_gap",
                                "--no-failure", "reasoning_gap")
        failure_true = run_cli("--work", "bounded", "--no-failure", "reasoning_gap",
                               "--failure", "reasoning_gap")
        self.assertEqual(json.loads(failure_false.stdout)["floor"], "Simple")
        self.assertEqual(json.loads(failure_true.stdout)["effective_minimum"], "Normal")

    def test_help_is_complete_and_does_not_require_catalog(self):
        with tempfile.TemporaryDirectory() as temporary:
            script = Path(temporary) / "route.py"
            shutil.copy2(PUBLISHED_ROUTE, script)
            result = run_cli("--help", script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("--work", "--review", "--selected-tier", "--risk", "--no-risk",
                     "--failure", "--no-failure", "--prior-important-miss",
                     "--model", "--effort", "--input-tokens", "--cached-input-tokens",
                     "--cache-write-tokens", "--output-tokens", "--cache-reuse-confirmed",
                     "JSON request", "--selected-category", "--previous-category",
                     "--exact-category", "--premium-authorized", "--judgment",
                     "--reasoning", "--uncertainty", "--consequences", "--failed-model",
                     "--failed-effort", "deprecated minimum tier alias"):
            self.assertIn(text, result.stdout)


if __name__ == "__main__":
    unittest.main()
