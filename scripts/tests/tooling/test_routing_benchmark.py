#!/usr/bin/env python3
"""Offline routing policy and evidence-grader benchmark."""
from copy import deepcopy
from datetime import date
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).with_name("model_routing")
ROUTER = ROOT / "skills/default/subagent-model-router/scripts/route.py"
SPEC = importlib.util.spec_from_file_location("benchmark_router", ROUTER)
router = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(router)
CASES = json.loads((DATA / "benchmark.json").read_text())
TOKENS = ("input_tokens", "cached_input_tokens", "cache_write_tokens", "output_tokens")


def model(efforts, **eligibility):
    return {"availability": "available", "efforts": efforts, "eligibility": eligibility,
            "effort_eligibility": {}, "rates": []}


def category(effort, *models):
    return {"default_effort": effort, "models": [{"id": item} for item in models]}


def catalog():
    return {
        "models": {
            "fixture-fast": model(["low"]),
            "fixture-balanced": model(["medium", "high"]),
            "fixture-restricted": model(["medium"], surface_any_of=["remote"]),
            "fixture-premium": model(["high"]),
        },
        "family_policies": {},
        "retired_models": {},
        "categories": {
            "Simple": category("low", "fixture-fast"),
            "Normal": category("medium", "fixture-balanced", "fixture-balanced", "fixture-restricted"),
            "Hard": category("high", "fixture-balanced"),
            "Premium": category("high", "fixture-premium"),
        },
    }


def project(result):
    return {
        "chain": [
            {"model": row["model"], "effort": row["reasoning_effort"] or "host_default",
             "category": row["category"]}
            for row in ([result, *result["fallbacks"]] if result["route_available"] else [])
        ],
        "blockers": list(dict.fromkeys(code for row in result.get("diagnostics", {}).get("rejections", [])
                                      for code in row["codes"])),
    }


def fixture():
    case = deepcopy(CASES["cases"][0])
    condition = case["conditions"]["proposed"]
    start, end = "2027-01-01T10:00:00Z", "2027-01-01T10:01:00Z"
    run = {
        "case_id": case["id"], "condition": "proposed", "repetition": 1, "host": "fixture",
        "started_at": start, "ended_at": end, "assessment": deepcopy(case["expected"]),
        "route": {key: deepcopy(condition[key]) for key in ("chain", "blockers")},
        "attempts": [{**condition["chain"][0], "observed_model": "fixture-fast", "observed_effort": "low",
                      "trace": "fixture-run-1", "started_at": start, "ended_at": end,
                      "outcome": "completed", "usage": dict(zip(TOKENS, (1000, 100, 10, 100))),
                      "rates": dict(zip(TOKENS, (1, 0.1, 2, 3))), "cost_usd": 0.00133}],
        "grade": {"checks": {"acceptance": {"passed": True, "evidence": "fixture-assertion"}},
                  "verification_cost_usd": 0.00867},
        "total_cost_usd": 0.01,
    }
    return {"version": 1, "cases": [case]}, {
        "version": 1, "source_revision": "a" * 40, "catalog_hash": "b" * 64, "runs": [run],
    }


class OfflineBenchmark(unittest.TestCase):
    def test_live_pilot_references_and_boundaries(self):
        pilot = json.loads((DATA / "live-pilot.json").read_text())
        self.assertEqual({case["id"] for case in pilot["cases"]},
                         {"lookup", "trace", "race", "rename", "guide"})
        self.check_live_references(pilot)

    def test_held_out_cases_are_distinct_and_cover_misleading_topics(self):
        pilot = json.loads((DATA / "live-pilot.json").read_text())
        held_out = json.loads((DATA / "held-out.json").read_text())
        self.assertTrue(set(held_out["files"]).isdisjoint(pilot["files"]))
        combined = pilot["cases"] + held_out["cases"]
        for field in ("id", "prompt"):
            self.assertEqual(len({case[field] for case in combined}), len(combined))
        self.assertGreaterEqual(len(held_out["cases"]), 10)
        for topic in ("concurrency", "security"):
            categories = {case["expected"]["category"] for case in held_out["cases"]
                          if case["role"] == topic}
            self.assertTrue({"Simple", "Hard"} <= categories)
        self.check_live_references(held_out)

    def check_live_references(self, corpus):
        # Event keys link the scored value to one log record, independent of prompt wording.
        fill = {"fill_time": ("events.txt", "12:00:03", "delayed cache fill")}
        restore = {"edit_time": ("drill.log", "09:02", "edit saved"),
                   "swap_time": ("drill.log", "09:03", "restore swapped")}
        scored_events = {"restore": restore, "race": fill, "guide": fill}
        scope_checks = {"race": "event_order", "guide": "no_permanent_fix_claim",
                        "audit": "no_interpretation", "lock": "no_diagnosis", "banner": "no_diagnosis"}
        for case in corpus["cases"]:
            with self.subTest(case=case["id"]):
                args = [part for key, value in case["expected"]["dimensions"].items()
                        for part in ("--" + key, value)]
                decision = json.loads(subprocess.check_output([sys.executable, str(ROUTER), *args]))
                self.assertEqual(decision["classification"]["base_category"], case["expected"]["category"])
                prompt, criterion = case["prompt"], case["criteria"]["task"]
                sources = {name for name in corpus["files"] if name in prompt}
                self.assertTrue(sources)
                self.assertEqual(sources, {name for name in corpus["files"] if name in criterion})
                events = scored_events.get(case["id"], {})
                required = {"task", *events}
                if case["id"] in scope_checks:
                    required.add(scope_checks[case["id"]])
                self.assertEqual(set(case["criteria"]), required)
                self.assertNotRegex(criterion, r"\b\d\d:\d\d\b")
                for field, (source, stamp, event) in events.items():
                    self.assertIn(source, sources)
                    self.assertEqual(case["criteria"][field], stamp)
                    records = re.split(r"[;\n]", corpus["files"][source])
                    matches = [record.strip() for record in records if event in record]
                    self.assertEqual(len(matches), 1)
                    self.assertEqual(matches[0].split()[0], stamp)

    def test_case_matrix_and_contrasts(self):
        families = ("research", "planning", "exploration", "coding", "debugging", "review",
                    "testing", "refactoring", "documentation", "migration")
        rows = CASES["cases"]
        self.assertEqual(len({row["id"] for row in rows}), len(rows))
        for family in families:
            self.assertEqual({row["expected"]["category"] for row in rows if row["family"] == family},
                             {"Simple", "Normal", "Hard"}, family)
        indexed = {row["id"]: row for row in rows}
        self.assertGreater(len(indexed["documentation-simple"]["prompt"]), len(indexed["debugging-hard"]["prompt"]))
        self.assertEqual(indexed["exploration-lookup-paraphrase"]["expected"], indexed["exploration-simple"]["expected"])
        self.assertEqual({row["family"] for row in rows if row["split"] == "held-out"}, {"testing", "migration"})

    def test_routing_policy_against_independent_expected_order(self):
        for case in CASES["cases"]:
            with self.subTest(case_id=case["id"]):
                data = catalog()
                for name in case.get("empty_categories", ()):
                    data["categories"][name]["models"].clear()
                request = deepcopy(case["request"])
                request.setdefault("constraints", {}).setdefault("surface", "local")
                result = router.decide(data, request, date(2027, 1, 1))
                expected = case["expected"]
                self.assertEqual(result["classification"]["observations"], expected["dimensions"])
                self.assertEqual(result["floor"], expected["category"])
                condition = case["conditions"]["proposed"]
                self.assertEqual(project(result), {key: condition[key] for key in ("chain", "blockers")})

    def test_router_cli(self):
        for case in CASES["cases"]:
            with self.subTest(case_id=case["id"]):
                result = subprocess.run([sys.executable, str(ROUTER), "--input", "-"],
                                        input=json.dumps(case["request"]), text=True,
                                        capture_output=True, timeout=10, check=True, cwd=DATA)
                output = json.loads(result.stdout)
                self.assertEqual(output["floor"], case["expected"]["category"])
                self.assertEqual(output["classification"]["observations"], case["expected"]["dimensions"])
                if case["id"] in ("environment-failure", "premium-unauthorized"):
                    self.assertEqual(project(output)["blockers"], case["conditions"]["proposed"]["blockers"])


class GraderCLI(unittest.TestCase):
    def grade(self, cases, observations):
        with TemporaryDirectory() as temp:
            paths = [Path(temp) / name for name in ("cases.json", "observations.json")]
            for path, value in zip(paths, (cases, observations)):
                path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "grade.py"), "--cases", str(paths[0]),
                                     "--observations", str(paths[1])], text=True, capture_output=True, timeout=10)
        self.assertFalse(result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_category_task_and_exact_assessment_are_separate(self):
        cases, observations = fixture()
        expected = cases["cases"][0]["expected"]
        observed = observations["runs"][0]["assessment"]
        # A fixed control can launch the same worker under either assessment.
        for assessment in (expected, observed):
            assessment["category"] = "Normal"
            assessment["dimensions"]["reasoning"] = "bounded"
        expected["dimensions"]["consequences"] = "ordinary"
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["results"][0]["dimension_mismatches"], ["consequences"])
        for group in (report["aggregate"], report["conditions"]["proposed"]):
            self.assertEqual(group["category_matches"], 1)
            self.assertEqual(group["classification_matches"], 0)
            self.assertEqual(group["task_passes"], 1)
            self.assertEqual(group["verified_task_successes"], 1)
            self.assertEqual(group["strict_successes"], 0)
            self.assertEqual(group["cost_per_accepted_task_usd"], 0.01)

        observed["category"] = "Simple"
        observed["dimensions"]["reasoning"] = "direct"
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 1)
        self.assertIn("classification_mismatch", report["results"][0]["discrepancies"])
        self.assertEqual(report["aggregate"]["task_passes"], 1)
        self.assertEqual(report["aggregate"]["category_matches"], 0)
        self.assertEqual(report["aggregate"]["verified_task_successes"], 0)

    def test_claimed_category_cannot_hide_a_higher_observation(self):
        cases, observations = fixture()
        run = observations["runs"][0]
        run["assessment"]["dimensions"]["consequences"] = "high"
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 1, report)
        self.assertIn("inconsistent_assessment", report["results"][0]["discrepancies"])
        self.assertEqual(report["aggregate"]["verified_task_successes"], 0)

    def test_frozen_reference_must_respect_its_observations(self):
        cases, observations = fixture()
        expected = cases["cases"][0]["expected"]
        expected["dimensions"]["consequences"] = "high"
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 2, report)
        self.assertIn("below", report["error"])

        # Additional material risk can raise the assessed floor.
        expected["category"] = "Hard"
        observations["runs"][0]["assessment"]["category"] = "Hard"
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)

    def test_fully_missing_condition_keeps_its_denominators(self):
        cases, observations = fixture()
        observations["runs"].clear()
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 2, report)
        for group in (report["aggregate"], report["conditions"]["proposed"]):
            self.assertEqual(group["missing_repetitions"], 1)
            for field in ("runs", "task_passes", "category_matches", "classification_matches",
                          "verified_task_successes", "strict_successes"):
                self.assertEqual(group[field], 0)
            self.assertIsNone(group["cost_per_accepted_task_usd"])

    def test_required_launch_profile_is_part_of_dispatch_evidence(self):
        cases, observations = fixture()
        cases["cases"][0]["conditions"]["proposed"]["required_profile"] = "worker"
        attempt = observations["runs"][0]["attempts"][0]
        for profile, code in (("worker", 0), ("default", 1), (None, 2)):
            with self.subTest(profile=profile):
                attempt["launch_profile"] = profile
                status, report = self.grade(cases, observations)
                self.assertEqual(status, code, report)
                self.assertEqual(report["aggregate"]["verified_task_successes"], int(code == 0))
                self.assertEqual(report["aggregate"]["configuration_mismatches"], int(code == 1))
                self.assertEqual(report["aggregate"]["task_passes"], 1)

    def test_message_before_interruption_does_not_verify_completion(self):
        cases, observations = fixture()
        observations["runs"][0]["attempts"][0]["outcome"] = "environment_error"
        for passed in (True, False):
            observations["runs"][0]["grade"]["checks"]["acceptance"]["passed"] = passed
            status, report = self.grade(cases, observations)
            self.assertEqual(status, 0, report)
            for field in ("task_passes", "verified_workers", "verified_task_successes", "strict_successes",
                          "failed_acceptance_checks"):
                self.assertEqual(report["aggregate"][field], 0)
            self.assertEqual(report["aggregate"]["unevaluated_tasks"], 1)

    def test_positive_and_measured_failure(self):
        cases, observations = fixture()
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["aggregate"]["verified_task_successes"], 1)
        self.assertEqual(report["aggregate"]["strict_successes"], 1)
        self.assertEqual(report["aggregate"]["cost_per_accepted_task_usd"], 0.01)
        self.assertEqual(report["aggregate"]["reported_tokens"]["cache_write_tokens"], 10)
        run = observations["runs"][0]
        run["grade"]["checks"]["acceptance"]["passed"] = False
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["aggregate"]["task_passes"], 0)
        self.assertEqual(report["aggregate"]["strict_successes"], 0)
        self.assertEqual(report["aggregate"]["verified_task_successes"], 0)
        self.assertEqual(report["aggregate"]["verified_workers"], 1)

    def test_token_totals_preserve_unknown_fields_across_retries_and_runs(self):
        cases, observations = fixture()
        run = observations["runs"][0]
        attempt = run["attempts"][0]
        attempt["usage"]["output_tokens"] = None
        attempt["cost_usd"] = run["total_cost_usd"] = None
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertIsNone(report["results"][0]["tokens"]["output_tokens"])
        self.assertIsNone(report["conditions"]["proposed"]["reported_tokens"]["output_tokens"])
        self.assertIsNone(report["aggregate"]["reported_tokens"]["output_tokens"])

        first = deepcopy(attempt)
        first.update(outcome="host_rejected", observed_model=None, observed_effort=None,
                     usage=dict.fromkeys(TOKENS, 0), rates=dict.fromkeys(TOKENS))
        first["usage"]["output_tokens"] = None
        attempt.update(run["route"]["chain"][1], observed_model="fixture-balanced",
                       observed_effort="medium", trace="fixture-run-2", started_at=first["ended_at"],
                       cost_usd=0.00133)
        attempt["usage"]["output_tokens"] = 100
        run["attempts"].insert(0, first)

        conditions = cases["cases"][0]["conditions"]
        conditions["proposed"]["repetitions"] = 2
        measured = deepcopy(run)
        measured.update(repetition=2, attempts=[deepcopy(first)], total_cost_usd=0.00867)
        measured["attempts"][0].update(observed_model="fixture-fast", observed_effort="low",
                                       outcome="completed", trace="fixture-run-3",
                                       usage=dict.fromkeys(TOKENS, 0), cost_usd=0)
        conditions["control"] = deepcopy(conditions["proposed"])
        conditions["control"]["repetitions"] = 1
        control = deepcopy(measured)
        control.update(condition="control", repetition=1)
        control["attempts"][0]["trace"] = "fixture-run-4"
        observations["runs"].extend((measured, control))

        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        expected = dict(zip(TOKENS, (1000, 100, 10, None)))
        self.assertEqual(report["results"][0]["tokens"], expected)
        self.assertEqual(report["results"][1]["tokens"], dict.fromkeys(TOKENS, 0))
        self.assertEqual(report["conditions"]["proposed"]["reported_tokens"], expected)
        self.assertEqual(report["conditions"]["control"]["reported_tokens"], dict.fromkeys(TOKENS, 0))
        self.assertEqual(report["aggregate"]["reported_tokens"], expected)
        self.assertIsNone(report["aggregate"]["cost_per_accepted_task_usd"])

    def test_token_totals_distinguish_blocked_runs_from_missing_attempts(self):
        cases, observations = fixture()
        run = observations["runs"][0]
        run.update(attempts=[], total_cost_usd=0.00867)
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 2, report)
        self.assertEqual(report["aggregate"]["reported_tokens"], dict.fromkeys(TOKENS))
        self.assertIn("missing_attempts", report["results"][0]["insufficient_evidence"])

        route = {"chain": [], "blockers": ["environment_repair_required"]}
        run["route"] = route
        cases["cases"][0]["conditions"]["proposed"].update(route)
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["aggregate"]["reported_tokens"], dict.fromkeys(TOKENS, 0))

    def test_host_rejection_then_verified_fallback(self):
        cases, observations = fixture()
        run = observations["runs"][0]
        first = run["attempts"][0]
        fallback = deepcopy(first)
        fallback.update(run["route"]["chain"][1], observed_model="fixture-balanced",
                        observed_effort="medium", trace="fixture-run-2", started_at=first["ended_at"])
        first.update(outcome="host_rejected", observed_model=None, observed_effort=None,
                     usage=dict.fromkeys(TOKENS, 0), rates=dict.fromkeys(TOKENS), cost_usd=0)
        run["attempts"].append(fallback)
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["aggregate"]["verified_workers"], 1)
        self.assertEqual(report["aggregate"]["retries"], 1)
        self.assertEqual(report["aggregate"]["attempt_outcomes"], {"host_rejected": 1, "completed": 1})
        first["outcome"] = "environment_error"
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 1, report)
        self.assertIn("retry_after_terminal_outcome:2", report["results"][0]["discrepancies"])

    def test_retry_uses_next_eligible_frozen_configuration(self):
        chain = [
            dict(model="worker", effort="medium", category="Normal"),
            dict(model="worker", effort="high", category="Normal"),
            dict(model="other", effort="medium", category="Normal"),
            dict(model="worker", effort="low", category="Hard"),
            dict(model="worker", effort="xhigh", category="Hard"),
            dict(model="other", effort="high", category="Hard"),
            dict(model="premium", effort="high", category="Premium"),
        ]
        for outcome, first_index, second_index, valid in (
                ("host_rejected", 0, 2, True),
                ("host_rejected", 0, 1, False),
                ("host_rejected", 0, 5, False),
                ("unsupported_effort", 0, 1, True),
                ("unsupported_effort", 0, 2, False),
                ("reasoning_failure", 0, 4, True),
                ("reasoning_failure", 0, 1, False),
                ("reasoning_failure", 0, 3, False),
                ("reasoning_failure", 0, 5, False),
                ("reasoning_failure", 0, 6, False),
                ("reasoning_failure", 2, 6, False),
                ("reasoning_failure", 4, 5, False),
                ("reasoning_failure", 4, 6, False)):
            with self.subTest(outcome=outcome, first=first_index, second=second_index):
                cases, observations = fixture()
                condition = cases["cases"][0]["conditions"]["proposed"]
                frozen = [chain[first_index], chain[second_index]] if first_index == 2 else chain[first_index:]
                condition.update(chain=frozen, premium_authorized=True)
                run = observations["runs"][0]
                run["route"]["chain"] = condition["chain"]
                first = run["attempts"][0]
                second = deepcopy(first)
                first.update(chain[first_index], outcome=outcome,
                             observed_model=chain[first_index]["model"] if outcome == "reasoning_failure" else None,
                             observed_effort=chain[first_index]["effort"] if outcome == "reasoning_failure" else None,
                             usage=dict.fromkeys(TOKENS, 0), rates=dict.fromkeys(TOKENS), cost_usd=0)
                second.update(chain[second_index], observed_model=chain[second_index]["model"],
                              observed_effort=chain[second_index]["effort"], trace="fixture-run-2",
                              started_at=first["ended_at"])
                run["attempts"].append(second)
                status, report = self.grade(cases, observations)
                self.assertEqual(status, 0 if valid else 1, report)
                if not valid:
                    self.assertIn("wrong_attempt_order_or_configuration:2", report["results"][0]["discrepancies"])

    def test_comparison_cost_requires_complete_evidence(self):
        for gap in ("missing_run", "missing_retry_attempt", "missing_attempts"):
            with self.subTest(gap=gap):
                cases, observations = fixture()
                conditions = cases["cases"][0]["conditions"]
                conditions["control"] = deepcopy(conditions["proposed"])
                conditions["proposed"]["repetitions"] = 2
                passing = observations["runs"][0]
                control = deepcopy(passing)
                control["condition"] = "control"
                control["attempts"][0]["trace"] = "fixture-control"
                observations["runs"].append(control)
                if gap != "missing_run":
                    incomplete = deepcopy(passing)
                    incomplete.update(repetition=2, total_cost_usd=0.00867)
                    if gap == "missing_attempts":
                        incomplete["attempts"] = []
                    else:
                        incomplete["attempts"][0].update(
                            outcome="host_rejected", observed_model=None, observed_effort=None,
                            trace="fixture-incomplete", usage=dict.fromkeys(TOKENS, 0),
                            rates=dict.fromkeys(TOKENS), cost_usd=0,
                        )
                    observations["runs"].append(incomplete)

                status, report = self.grade(cases, observations)
                self.assertEqual(status, 2, report)
                self.assertEqual(report["results"][0]["cost_usd"], 0.01)
                self.assertEqual(report["aggregate"]["verified_task_successes"], 2)
                self.assertEqual(report["conditions"]["control"]["cost_per_accepted_task_usd"], 0.01)
                if gap == "missing_run":
                    self.assertEqual(report["missing_runs"], [f'{passing["case_id"]}/proposed/2'])
                else:
                    self.assertEqual(report["results"][2]["cost_usd"], 0.00867)
                    self.assertIn(gap, report["results"][2]["insufficient_evidence"])
                self.assertIsNone(report["conditions"]["proposed"]["cost_per_accepted_task_usd"])
                self.assertIsNone(report["aggregate"]["cost_per_accepted_task_usd"])

    def test_missing_retry_requires_remaining_route_and_budget(self):
        for outcome in ("host_rejected", "unsupported_effort", "reasoning_failure",
                        "completed", "environment_error", "new_risk"):
            for has_route, budget in ((True, 2), (True, 1), (False, 2)):
                with self.subTest(outcome=outcome, has_route=has_route, budget=budget):
                    cases, observations = fixture()
                    condition = cases["cases"][0]["conditions"]["proposed"]
                    run = observations["runs"][0]
                    first = run["attempts"][0]
                    if not has_route:
                        condition["chain"] = condition["chain"][:1]
                        if outcome in ("host_rejected", "reasoning_failure"):
                            condition["chain"].append({**condition["chain"][0], "effort": "high"})
                    condition["attempt_budget"] = budget
                    run["route"]["chain"] = condition["chain"]
                    first["outcome"] = outcome
                    if outcome in ("host_rejected", "unsupported_effort", "environment_error"):
                        first.update(observed_model=None, observed_effort=None, cost_usd=0,
                                     usage=dict.fromkeys(TOKENS, 0), rates=dict.fromkeys(TOKENS))
                        run["total_cost_usd"] = run["grade"]["verification_cost_usd"]
                    retry_expected = has_route and budget == 2 and outcome in (
                        "host_rejected", "unsupported_effort", "reasoning_failure")
                    status, report = self.grade(cases, observations)
                    self.assertEqual(status, 2 if retry_expected else 0, report)
                    self.assertEqual(report["results"][0]["insufficient_evidence"],
                                     ["missing_retry_attempt"] if retry_expected else [])

    def test_blocker_requires_no_dispatch(self):
        cases, observations = fixture()
        condition = cases["cases"][0]["conditions"]["proposed"]
        condition.update(chain=[], blockers=["environment_repair_required"])
        run = observations["runs"][0]
        run["route"] = {"chain": [], "blockers": ["environment_repair_required"]}
        run["attempts"].clear()
        run["total_cost_usd"] = run["grade"]["verification_cost_usd"]
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["aggregate"]["verified_workers"], 0)

    def test_proven_discrepancies(self):
        def wrong_order(run):
            run["route"]["chain"].reverse()

        def wrong_worker(run):
            run["attempts"][0]["observed_model"] = "other-worker"

        def unauthorized(run):
            run["attempts"][0]["category"] = "Premium"

        def wrong_rate_calculation(run):
            run["attempts"][0]["cost_usd"] = 0.0015

        def omit_verification_cost(run):
            run["total_cost_usd"] = run["attempts"][0]["cost_usd"]

        controls = {
            "wrong_route_order_or_configuration": wrong_order,
            "observed_configuration_mismatch:1": wrong_worker,
            "unauthorized_premium_attempt:1": unauthorized,
            "incorrect_attempt_cost:1": wrong_rate_calculation,
            "incorrect_total_cost": omit_verification_cost,
        }
        for expected, mutate in controls.items():
            with self.subTest(discrepancy=expected):
                cases, observations = fixture()
                mutate(observations["runs"][0])
                status, report = self.grade(cases, observations)
                self.assertEqual(status, 1, report)
                self.assertIn(expected, report["results"][0]["discrepancies"])

    def test_missing_unknown_and_malformed_evidence(self):
        cases, observations = fixture()
        run = observations["runs"][0]
        attempt = run["attempts"][0]
        attempt["rates"]["output_tokens"] = None
        attempt["cost_usd"] = run["total_cost_usd"] = None
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 0, report)
        self.assertIsNone(report["aggregate"]["cost_per_accepted_task_usd"])
        attempt["observed_model"] = None
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 2, report)
        self.assertEqual(report["aggregate"]["verified_workers"], 0)
        self.assertIn("unverified_worker:1", report["results"][0]["insufficient_evidence"])
        attempt["trace"] = ""
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 2)
        self.assertIn("trace", report["error"])
        observations["runs"].clear()
        status, report = self.grade(cases, observations)
        self.assertEqual(status, 2, report)
        self.assertEqual(len(report["missing_runs"]), 1)
        status, report = self.grade(cases, '{"version":1,"version":1}')
        self.assertEqual(status, 2, report)
        self.assertIn("duplicate JSON key", report["error"])


if __name__ == "__main__":
    unittest.main()
