#!/usr/bin/env python3
"""Offline parser, discovery, and rate-boundary checks."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = json.loads(Path(__file__).with_name("catalog_sources").joinpath("fixtures.json").read_text())


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


updates = load("updates", "scripts/catalog_updates.py")
router = load("router", "skills/default/subagent-model-router/scripts/route.py")
WHEN = datetime(2027, 5, 17, tzinfo=timezone.utc)


def proposal_catalog():
    luna = {
        "display_name": "GPT-6 Luna",
        "aliases": [{"name": "GPT-6 Luna", "from": "2027-05-01"}],
        "provider": "OpenAI",
        "availability": "GA",
        "eligibility": {},
        "routing_policy": "automatic",
        "verification": {"model_catalog": "2027-05-01"},
        "rates": [
            {"condition": "≤272K", "input": 0.1, "cached_input": 0.01, "cache_write": 0.125, "output": 0.5},
            {"condition": ">272K", "input": 0.2, "cached_input": 0.02, "cache_write": 0.25, "output": 0.75},
        ],
    }
    return {
        "models": {
            "fixture-luna": luna,
            "fixture-old-luna": {**deepcopy(luna), "display_name": "Old Luna",
                                 "aliases": [{"name": "Old Luna", "from": "2027-05-01"}]},
            "fixture-missing": {**deepcopy(luna), "display_name": "Missing Model", "aliases": []},
        },
        "categories": {"Hard": {"models": [{"id": "fixture-old-luna"}]}},
    }


class UpdatesTest(unittest.TestCase):
    def test_capability_limits_and_model_specific_notes_are_scoped(self):
        models = FIXTURES["model_catalog"].replace("## Models with extended capabilities",
            "## Models with extended capabilities\n\n> * Reasoning requires a compatible client.")
        comparison = FIXTURES["comparison"] + "\n### GPT-6 Luna\n\nUse short prompts.\n"
        facts = {name: {"facts": updates.parse_article(name, text)}
                 for name, text in (("model_catalog", models), ("comparison", comparison))}
        source = facts["model_catalog"]["facts"]
        self.assertIsNone(updates.suspicious(source, source))
        profiles = updates.model_profiles(proposal_catalog(), [], facts, WHEN.date())
        self.assertIn("Reasoning requires a compatible client.", profiles["fixture-luna"]["notes"])
        self.assertIn("Use short prompts.", profiles["fixture-luna"]["notes"])
        self.assertNotIn("fixture-old-luna", profiles)

    def test_profiles_use_current_sources_without_needing_a_change(self):
        facts = {key: {"facts": updates.parse_article(key, body), "verified_at": WHEN.isoformat()}
                 for key, body in FIXTURES.items()}
        catalog = proposal_catalog()
        before = deepcopy(catalog)
        profiles = updates.model_profiles(catalog, [], facts, WHEN.date())
        luna = profiles["fixture-luna"]
        self.assertEqual(luna["task"], "Fast help")
        self.assertEqual(luna["strength"], "Coding | writing")
        self.assertEqual(luna["capabilities"]["configurable reasoning"], "Included")
        self.assertEqual(luna["surfaces"]["copilot cli"], "Included")
        self.assertEqual(luna["plans"]["copilot pro"], "Included")
        self.assertNotIn("fixture-missing", profiles)
        self.assertEqual(catalog, before)
        rows = facts["comparison"]["facts"]["models"]
        rows.append(deepcopy(rows[0]))
        self.assertNotIn("strength", updates.model_profiles(catalog, [], facts, WHEN.date())["fixture-luna"])
        catalog["models"]["fixture-luna"]["aliases"][0]["until"] = "2027-06-01"
        self.assertNotIn("fixture-luna", updates.model_profiles(catalog, [], facts, date(2027, 6, 1)))

    def test_profile_for_new_model_with_partial_sources(self):
        comparison = updates.parse_article("comparison", FIXTURES["comparison"])
        facts = {"comparison": {"facts": comparison, "stale": True, "verified_at": WHEN.isoformat()}}
        proposed = {"kind": "new model", "name": "GPT-6 Luna", "evidence": {"provider": "OpenAI"}}
        self.assertEqual(updates.model_profiles({"models": {}}, [proposed], facts, WHEN.date()), {})
        self.assertEqual(proposed["profile"]["strength"], "Coding | writing")
        self.assertEqual(proposed["profile"]["sources"], ["comparison"])

    def test_new_model_carries_only_unique_verified_matching_prices(self):
        catalog = proposal_catalog()
        prices = updates.parse_article("pricing", FIXTURES["pricing"])["models"][0]
        prices["name"] = "Next-Luna"
        facts = {
            "model_catalog": {"facts": updates.parse_article("model_catalog", FIXTURES["model_catalog"]),
                              "verified_at": WHEN.isoformat()},
            "pricing": {"facts": {"models": [prices]}, "verified_at": (WHEN - timedelta(days=1)).isoformat()},
        }

        def successor(snapshot):
            return next(item for item in updates.propose(catalog, catalog, snapshot, WHEN.date())
                        if item["kind"] == "new model" and item["name"] == "Next Luna")

        item = successor(facts)
        self.assertEqual(item["evidence"]["rates"], prices["rates"])
        self.assertEqual(item["pricing_verified"], "2027-05-16")
        self.assertIsNone(item["action"])
        for change in ({"stale": True}, {"verified_at": None}, {"facts": {"models": [prices, prices]}},
                       {"facts": {"models": [{**prices, "provider": "Other"}]}},
                       {"facts": {"models": [{**prices, "qualifiers": ["Special access only"]}]}}):
            snapshot = {**facts, "pricing": {**facts["pricing"], **change}}
            self.assertNotIn("rates", successor(snapshot)["evidence"])

    def test_new_draft_can_fill_missing_prices_but_keeps_manual_edits(self):
        draft = proposal_catalog()
        base = deepcopy(draft)
        del base["models"]["fixture-luna"]
        model = draft["models"]["fixture-luna"]
        facts = {"pricing": {"facts": updates.parse_article("pricing", FIXTURES["pricing"]),
                             "verified_at": WHEN.isoformat()}}

        def price():
            return next(item for item in updates.propose(base, draft, facts, WHEN.date())
                        if item["kind"] == "price" and item["model_id"] == "fixture-luna")

        self.assertIsNone(price()["action"])
        model["rates"] = []
        self.assertEqual(price()["action"]["rates"], facts["pricing"]["facts"]["models"][0]["rates"])
        self.assertFalse(price()["preselected"])

    def test_named_sections_columns_escaped_pipe_and_footnotes(self):
        models = updates.parse_article("model_catalog", FIXTURES["model_catalog"])
        self.assertEqual(models["surfaces"][0]["copilot cli"].strip(), "Included")
        self.assertEqual(models["models"][1]["qualifiers"], ["Available with explicit access."])
        self.assertEqual(models["retirements"][0]["suggested alternative"], "Next Luna")
        comparison = updates.parse_article("comparison", FIXTURES["comparison"])
        self.assertEqual(comparison["models"][0]["excels at (primary use case)"], "Coding | writing")
        self.assertEqual(updates.parse_article("comparison", FIXTURES["comparison"].replace("###", "##")), comparison)

    def test_pricing_modes_and_currency_validation(self):
        markdown = FIXTURES["pricing"]
        facts = updates.parse_article("pricing", markdown)
        luna, _, flash = facts["models"]
        self.assertEqual(luna["rates"][1]["condition"], ">272K")
        self.assertEqual(luna["rates"][0]["output"], 0.60)
        workload = {"input_tokens": 1, "output_tokens": 1}
        before = WHEN.date() - timedelta(days=1)
        self.assertEqual(router.quote(flash, workload, before)["rate"]["input"], 0.05)
        self.assertEqual(router.quote(flash, workload, WHEN.date())["rate"]["input"], 0.10)
        unknown = updates.parse_article("pricing", markdown.split(" Starting May")[0] + "\n")["models"][-1]
        self.assertIsNone(router.quote(unknown, workload, WHEN.date())["rate"])
        until = markdown.replace("until May 17", "through May 16")
        inclusive = updates.parse_article("pricing", until)["models"][-1]
        self.assertEqual(router.quote(inclusive, workload, before)["rate"]["input"], 0.05)
        for broken in (markdown.replace("USD", "EUR"), markdown.replace("$0.75", "€0.75"),
                       markdown.replace("| $0.125 |", "|"), markdown.replace("≤ 272K", "about 272K")):
            with self.assertRaisesRegex(ValueError, "pricing: .*"):
                updates.parse_article("pricing", broken)

    def test_partial_fetch_keeps_good_snapshot_and_skips_recent_rechecks(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            self.assertTrue(all(row["status"] == "unchecked" for row in updates.source_status(cache).values()))

            def fetch(source, previous, force):
                self.assertTrue(force)
                if source == "comparison":
                    raise OSError("offline")
                return FIXTURES[source].encode(), {"etag": "test"}

            with patch.object(updates, "fetch", side_effect=fetch):
                result = updates.refresh(cache, WHEN, True)
            self.assertTrue(result["comparison"]["stale"])
            original = result["pricing"]
            self.assertEqual(original["status"], "current")
            with patch.object(updates, "fetch", return_value=(b"broken", {})) as fetch:
                updates.refresh(cache, WHEN + timedelta(minutes=1), False)
                fetch.assert_not_called()
                result = updates.refresh(cache, WHEN + timedelta(minutes=1), True)
                self.assertEqual(fetch.call_count, 3)
            self.assertEqual(result["pricing"]["content_hash"], original["content_hash"])
            self.assertEqual(result["pricing"]["facts"], original["facts"])
            self.assertEqual(result["pricing"]["verified_at"], original["verified_at"])
            self.assertTrue(result["pricing"]["stale"])

    def test_corrupt_cache_keeps_catalog_discovery_available(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            updates.write_local(cache / "pricing.json", {"checked_at": "bad", "facts": {"models": None}})
            self.assertEqual(updates.source_status(cache)["pricing"]["status"], "unchecked")
            updates.write_local(cache / "pricing.json", {
                "checked_at": WHEN.isoformat(), "markdown": FIXTURES["pricing"], "content_hash": "wrong",
            })
            self.assertEqual(updates.source_status(cache)["pricing"]["status"], "unchecked")

    def test_304_retains_hash_and_reverifies(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            with patch.object(updates, "fetch", side_effect=lambda source, *_: (FIXTURES[source].encode(), {})):
                initial = updates.refresh(cache, WHEN, True)
            with patch.object(updates, "fetch", return_value=(None, {})):
                reread = updates.refresh(cache, WHEN + timedelta(hours=1), False)
            self.assertEqual(initial["pricing"]["content_hash"], reread["pricing"]["content_hash"])
            self.assertNotEqual(initial["pricing"]["verified_at"], reread["pricing"]["verified_at"])

    def test_proposals_avoid_inference_and_preserve_conflicts(self):
        catalog = proposal_catalog()
        facts = {source: {"facts": updates.parse_article(source, body), "verified_at": WHEN.isoformat()}
                 for source, body in FIXTURES.items()}

        def find(result, kind, name):
            return next(item for item in result if item["kind"] == kind and item["name"] == name)

        result = updates.propose(catalog, catalog, facts, WHEN.date())
        successor = find(result, "new model", "Next Luna")
        self.assertEqual(successor["evidence"]["predecessors"], ["Old Luna"])
        self.assertIsNone(successor["action"])
        retirement = find(result, "retirement", "Old Luna")
        self.assertEqual(retirement["categories"]["Hard"], 1)
        self.assertEqual(retirement["action"]["type"], "retire")
        self.assertTrue(any(item["kind"] == "investigate disappearance" for item in result))
        self.assertFalse(any(item["kind"] == "price" and item["name"] == "Old Luna" for item in result))
        original = find(result, "price", "GPT-6 Luna")
        self.assertEqual(original["deltas"][0]["percent"], 20)
        self.assertTrue(original["preselected"])

        changed = deepcopy(catalog)
        changed["models"]["fixture-luna"]["routing_policy"] = "explicit_only"
        changed["models"]["fixture-luna"]["rates"][0]["output"] = 2
        conflict = find(updates.propose(catalog, changed, facts, WHEN.date()), "price", "GPT-6 Luna")
        self.assertEqual(original["fingerprint"], conflict["fingerprint"])
        self.assertIsNone(conflict["action"])
        self.assertEqual(conflict["confidence"], "conflict")

        facts["pricing"]["facts"]["models"][0]["rates"][0]["output"] = 3
        revised = find(updates.propose(catalog, catalog, facts, WHEN.date()), "price", "GPT-6 Luna")
        self.assertNotEqual(original["fingerprint"], revised["fingerprint"])
        facts["pricing"]["facts"]["models"].append(facts["pricing"]["facts"]["models"][0])
        result = updates.propose(catalog, catalog, facts, WHEN.date())
        self.assertTrue(find(result, "identity", "GPT-6 Luna")["conflict"])
        self.assertFalse(any(item["kind"] == "price" and item["name"] == "GPT-6 Luna" for item in result))

    def test_price_proposals_losing_tiers_or_known_rates_need_manual_selection(self):
        catalog = proposal_catalog()
        for loss in ("threshold", "cache_write"):
            with self.subTest(loss=loss):
                pricing = updates.parse_article("pricing", FIXTURES["pricing"])
                rates = pricing["models"][0]["rates"]
                if loss == "threshold":
                    rates[:] = [{**rates[0], "condition": "default"}]
                else:
                    rates[0][loss] = None
                facts = {"pricing": {"facts": pricing, "verified_at": WHEN.isoformat()}}
                proposals = updates.propose(catalog, catalog, facts, WHEN.date())
                price = next(item for item in proposals if item["model_id"] == "fixture-luna")
                self.assertEqual(price["action"]["type"], "prices")
                self.assertFalse(price["preselected"])
                if loss == "threshold":
                    self.assertIn({"condition": ">272K", "rate": "output", "old": 0.75,
                                   "new": None, "percent": None}, price["deltas"])

    def test_dated_alias_identifies_existing_model_only_within_interval(self):
        catalog = proposal_catalog()
        record = catalog["models"]["fixture-luna"]
        record["aliases"] = [{"name": "Luna Six", "from": "2027-05-01", "until": "2027-06-01"}]
        markdown = FIXTURES["pricing"].replace("GPT-6 Luna", "Luna Six")
        facts = {"pricing": {"facts": updates.parse_article("pricing", markdown), "verified_at": WHEN.isoformat()}}
        current = updates.propose(catalog, catalog, facts, WHEN.date())
        self.assertTrue(any(item["model_id"] == "fixture-luna" and item["preselected"] for item in current))
        expired = updates.propose(catalog, catalog, facts, date(2027, 6, 1))
        self.assertFalse(any(item["model_id"] == "fixture-luna" for item in expired))

    def test_retired_alias_blocks_rediscovery_during_its_interval(self):
        catalog = {"retired_models": {"retired-example": {
            "display_name": "Retired Example",
            "aliases": [{"name": "Former Example", "from": "2027-05-01", "until": "2027-06-01"}],
        }}}
        facts = {
            source: {"facts": updates.parse_article(source, FIXTURES[source].replace("GPT-6 Luna", "Former Example"))}
            for source in ("model_catalog", "pricing")
        }
        for today, suppressed in (
            (date(2027, 4, 30), False),
            (date(2027, 5, 1), True),
            (date(2027, 5, 31), True),
            (date(2027, 6, 1), False),
        ):
            for sources, kind in ((facts, "new model"), ({"pricing": facts["pricing"]}, "unrecognized price model")):
                with self.subTest(today=today, kind=kind):
                    result = updates.propose(catalog, catalog, sources, today)
                    matching = {row["kind"] for row in result if row["name"] == "Former Example"}
                    self.assertEqual(matching, set() if suppressed else {kind})

    def test_stale_evidence_cannot_be_staged(self):
        catalog = proposal_catalog()
        facts = {"pricing": {"facts": updates.parse_article("pricing", FIXTURES["pricing"]),
                             "verified_at": WHEN.isoformat(), "stale": True}}
        result = updates.propose(catalog, catalog, facts, date(2027, 5, 1))
        self.assertTrue(result)
        self.assertFalse(any(item["action"] or item["preselected"] for item in result))


if __name__ == "__main__":
    unittest.main()
