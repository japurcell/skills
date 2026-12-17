#!/usr/bin/env python3
"""Exercise the bundled routing CLI with frozen inputs from outside its checkout."""

import argparse
from copy import deepcopy
from datetime import date
from fnmatch import fnmatchcase
import itertools
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).with_name("model_routing") / "cases.json"
DELTAS = FIXTURE.with_name("expected_deltas.json")
PUBLISHED = ROOT / "skills/default/subagent-model-router"

# Keep the real CLI entry point and argv. Freeze the clock in its subprocess
# because legacy pricing reads date.today() directly.
FROZEN_CLI = """
from datetime import date as RealDate
import datetime
import runpy
import sys

class FrozenDate(RealDate):
    @classmethod
    def today(cls):
        return cls.fromisoformat(day)

_, day, script, *args = sys.argv
datetime.date = FrozenDate
sys.argv[:] = [script, *args]
runpy.run_path(script, run_name="__main__")
"""

MISSING = object()


def read_field(document, field):
    value = document
    for segment in field.split("."):
        if isinstance(value, dict):
            value = value.get(segment, MISSING)
        elif isinstance(value, list) and segment.isdecimal() and int(segment) < len(value):
            value = value[int(segment)]
        else:
            return MISSING
    return value


def invoke(bundle, args, cwd, day, payload=None):
    script = bundle / "scripts/route.py"
    command = [sys.executable, "-I", "-c", FROZEN_CLI, day, str(script), *args]
    return subprocess.run(
        command, cwd=cwd, input=payload,
        stdin=subprocess.DEVNULL if payload is None else None, capture_output=True,
        encoding="utf-8", timeout=30, check=False,
    )


def route(bundle, case, cwd, day):
    result = invoke(bundle, case["args"], cwd, day, case.get("payload"))
    if result.returncode or result.stderr:
        raise ValueError(f"CLI exit {result.returncode}, stderr: {result.stderr.strip()}")
    document = json.loads(result.stdout)
    if not isinstance(document, dict):
        raise ValueError("CLI output must be a JSON object")
    return document


def hard_review_chain(document):
    classification = document.get("classification")
    fallbacks = document.get("fallbacks")
    return (
        isinstance(classification, dict)
        and bool(classification.get("reason"))
        and isinstance(fallbacks, list)
        and len(fallbacks) >= 2
        and all(isinstance(entry, dict) and entry.get("category") == "Hard"
                and entry.get("model") for entry in fallbacks)
    )


def mismatches(case, document, version):
    differences = {}
    for field, expected in case.get(version, {}).items():
        observed = read_field(document, field)
        if observed is MISSING or observed != expected:
            differences[field] = ("<missing>" if observed is MISSING else observed, expected)
    if version == "candidate" and case["id"] == "unauthorized-security-review":
        if not hard_review_chain(document):
            differences["hard_review_chain"] = (
                False, "structured reason and multiple Hard fallbacks",
            )
    return differences


def verify(bundle, fixture, cwd, version, *, prove_red=False, compare=False):
    if version == "baseline":
        for name, expected in fixture["baseline_sha256"].items():
            observed = hashlib.sha256((bundle / name).read_bytes()).hexdigest()
            if observed != expected:
                raise ValueError(f"{name} SHA-256: {observed}, expected {expected}")
    for case in fixture["cases"]:
        document = route(bundle, case, cwd, fixture["as_of"])
        case_id = case["id"]
        failed = mismatches(case, document, "common") | mismatches(case, document, version)
        if failed:
            raise ValueError(f"{case_id}: {version} mismatch (actual, expected): {failed}")
        if prove_red:
            red = mismatches(case, document, "candidate")
            deltas = case.get("deltas", {})
            if set(red) != set(deltas):
                raise ValueError(f"{case_id}: observed red fields {sorted(red)}, expected {sorted(deltas)}")
            for field, (actual, expected) in red.items():
                print(f"{case_id}: {field}: {actual!r} -> {expected!r}")
                if compare:
                    print(f"  {deltas[field]}")
        print(f"{version}: {case_id}: passed")


def require(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: {actual!r}, expected {expected!r}")


def candidate_controls(bundle, cwd, route_fixture):
    day = route_fixture["as_of"]
    def request(label, expected, *, task=None, constraints=None, usage=None, flags=(), target=bundle, as_of=day):
        data = {key: value for key, value in (("task", task), ("constraints", constraints), ("usage", usage))
                if value is not None}
        result = route(target, {"args": ["--input", "-", *flags], "payload": json.dumps(data)}, cwd, as_of)
        for field, value in expected.items():
            require(f"{label}.{field}", read_field(result, field), value)
        return result

    def blocked(code):
        return {"route_available": False, "fallbacks": [], "diagnostics.rejections.0.codes": [code]}

    def pin(model, **extra):
        return {"models": [model], "model_source": "exact", **extra}

    observations = {
        "judgment": ("mechanical", "conventional", "novel"),
        "reasoning": ("direct", "bounded", "complex"),
        "uncertainty": ("explicit", "known", "ambiguous"),
        "consequences": ("low", "ordinary", "high"),
    }
    for levels in itertools.product(range(3), repeat=4):
        values = {key: choices[level] for (key, choices), level in zip(observations.items(), levels)}
        expected = ("Simple", "Normal", "Hard")[max(levels)]
        request(f"rubric {values}", {"floor": expected, "category": expected, "classification.observations": values},
                task={"dimensions": values})

    request("alias and flags", {"floor": "Simple", "category": "Normal"},
            task={"work": "bounded", "risks": {"high_stakes": True}},
            flags=("--selected-tier", "Standard", "--no-risk", "high_stakes"))
    request("selected minimum", {"floor": "Simple", "category": "Hard"},
            task={"work": "bounded", "selected_category": "Hard"})
    request("real risk", blocked("below_minimum"),
            task={"work": "bounded", "selected_category": "Simple", "exact_category": True,
                  "risks": {"high_stakes": True}})
    request("pin mismatch", {"floor": "Hard", "category": "Simple", "fallbacks": []},
            task={"work": "planning"}, constraints=pin("claude-haiku-5.5"))
    request("unassigned pin", {"model": "claude-haiku-4.5"}, constraints=pin("claude-haiku-4.5"))
    request("price-only pin", blocked("retired"), constraints=pin("claude-sonnet-4"))
    request("retired pin", blocked("retired"), constraints=pin("gpt-5.4"))
    for model in ("gemini-4-argon", "gemini-99-argon-fast", "gemini-99-hydrogen", "gemini-99-carbon"):
        request(model, blocked("policy_excluded"), constraints=pin(model))
    request("allowed Gemini", {"model": "gemini-4-neon"}, constraints=pin("gemini-4-neon"))

    premium = {"selected_category": "Premium", "premium_authorized": True}
    astra = "gpt-6.2-astra"
    request("unauthorized Premium", blocked("premium_authorization_required"),
            task={"selected_category": "Premium"}, constraints=pin(astra))
    request("authorized Premium without pin", blocked("policy_excluded"), task=premium)
    request("family pin has no exact authority", blocked("policy_excluded"),
            task=premium, constraints={"models": [astra], "model_source": "family"})
    request("specific Premium pin", {"floor": "Normal", "category": "Premium", "model": astra, "fallbacks": []},
            constraints=pin(astra))
    request("authorized Premium with exact pin", {"floor": "Normal", "category": "Premium", "model": astra},
            task=premium, constraints=pin(astra))
    request("Premium keeps plan gate", blocked("plan_mismatch"), task=premium,
            constraints=pin(astra, plan="copilot-free"))
    request("eligible plan", {"model": astra}, task=premium,
            constraints=pin(astra, plan="copilot-enterprise"))
    fable = "claude-fable-5.2"
    request("retention gate", blocked("retention_confirmation_required"), constraints=pin(fable))
    request("enterprise gate", blocked("admin_enablement_required"),
            constraints=pin(fable, special_retention_confirmed=True, admin_enabled=False))
    request("retention and admin confirmed", {"model": fable},
            constraints=pin(fable, special_retention_confirmed=True, admin_enabled=True))
    request("surface gate", blocked("surface_mismatch"),
            constraints=pin("claude-opus-4.8-fast", surface="github.com"))
    request("supported surface", {"model": "claude-opus-4.8-fast"},
            constraints=pin("claude-opus-4.8-fast", surface="copilot-cli"))

    sol = "gpt-6.2-sol"
    request("unverified Luna high", blocked("effort_mismatch"), constraints=pin("gpt-6-luna", efforts=["high"]))
    request("Luna compatible", {"reasoning_effort": "medium"}, constraints=pin("gpt-6-luna", efforts=["medium"]))
    request("effort holds over fallback", {"category": "Hard", "reasoning_effort": "high"},
            task={"work": "bounded"}, constraints={"efforts": ["high"], "models": ["claude-opus-5.5"]})
    request("Simple to Normal", {"floor": "Simple", "category": "Normal", "model": sol},
            task={"work": "bounded"}, constraints={"models": [sol]})
    request("Normal to Hard", {"floor": "Normal", "category": "Hard", "model": "claude-opus-5.5"},
            constraints={"models": ["claude-opus-5.5"]})
    request("exact Simple exhaustion", blocked("below_minimum"),
            task={"work": "bounded", "selected_category": "Simple", "exact_category": True},
            constraints={"models": [sol]})
    request("reasoning gap raises actual level", {"floor": "Simple", "category": "Hard",
                                                  "model": sol, "reasoning_effort": "high"},
            task={"work": "bounded", "previous_category": "Normal", "failure": {"reasoning_gap": True},
                  "failed_model": sol, "failed_effort": "medium"})
    for previous in ("Hard", "Premium"):
        task = {"previous_category": previous, "failure": {"reasoning_gap": True}}
        if previous == "Premium":
            task.update(premium)
        request(f"{previous} reasoning exhausted", blocked("category_exhausted"), task=task)
    request("environment repair", blocked("environment_repair_required"),
            task={"failure": {"environment_error": True}})
    for failure, expected in (
        ("model_unavailable", {"model": "gpt-6.1-sol", "category": "Normal"}),
        ("unsupported_effort", {"model": "gpt-6.1-sol", "category": "Normal"}),
        ("context_does_not_fit", {"model": "gpt-6.1-sol", "category": "Normal"}),
    ):
        result = request(failure, expected,
                         task={"previous_category": "Normal", "failed_model": sol, "failed_effort": "medium",
                               "failure": {failure: True}})
        pairs = [(item["model"], item["reasoning_effort"]) for item in result["fallbacks"]]
        require(f"{failure} only skips matching entries", [effort for model, effort in pairs if model == sol],
                ["high"] if failure == "unsupported_effort" else [])
    request("new assignment resets", {"floor": "Simple", "category": "Simple"}, task={"work": "bounded"})
    request("material new evidence", {"floor": "Hard", "category": "Hard"},
            task={"work": "bounded", "failure": {"new_evidence_raises_floor": True}})
    request("duplicate input values", {"fallbacks": []},
            task={"work": "bounded", "selected_category": "Simple", "exact_category": True},
            constraints={"models": ["gpt-6-luna", "gpt-6-luna"], "efforts": ["medium", "medium"]})

    for model, as_of, tokens, expected in (
        ("claude-haiku-5.5", day, 100_000, 0.0105),
        ("claude-haiku-5.5", day, 100_001, 0.0525005),
        ("mai-code-2-flash", "2027-05-16", 100_000, 0.00525),
        ("mai-code-2-flash", "2027-05-17", 100_000, 0.0105),
        ("gemini-3.8-flash", "2026-12-31", 100_000, 0.07875),
        ("gemini-3.8-flash", "2027-01-01", 100_000, None),
    ):
        request(f"price boundary {model} {as_of} {tokens}",
                {"estimated_cost_usd": expected, "model": model}, constraints=pin(model),
                usage={"input_tokens": tokens, "output_tokens": 1000}, as_of=as_of)
    for reuse, expected in ((False, 0.011525), (True, 0.010625)):
        request(f"cache rate {reuse}", {"estimated_cost_usd": expected},
                constraints=pin("claude-haiku-5.5"),
                usage={"input_tokens": 89_000, "cached_input_tokens": 10_000,
                       "cache_write_tokens": 1000, "output_tokens": 3000, "cache_reuse_confirmed": reuse})
    priced = next(case for case in route_fixture["cases"] if case["id"] == "bounded-order-with-prices")
    unpriced = next(case for case in route_fixture["cases"] if case["id"] == "bounded-order-without-prices")
    chains = []
    for case in (priced, unpriced):
        result = route(bundle, case, cwd, day)
        chains.append([(entry["model"], entry["category"], entry["reasoning_effort"])
                       for entry in [result, *result["fallbacks"]]])
    require("usage leaves the full route order unchanged", *chains)

    candidate_catalog = json.loads((bundle / "reference/catalog.json").read_bytes())
    draft = cwd / "draft"
    (draft / "scripts").mkdir(parents=True)
    (draft / "reference").mkdir()
    (draft / "scripts/route.py").write_bytes((bundle / "scripts/route.py").read_bytes())
    draft_file = draft / "reference/catalog.json"

    def save(catalog):
        draft_file.write_text(json.dumps(catalog), encoding="utf-8")

    edited = deepcopy(candidate_catalog)
    edited["categories"]["Simple"]["models"] = []
    save(edited)
    request("empty Simple widens", {"floor": "Simple", "category": "Normal"},
            task={"work": "bounded"}, target=draft)
    request("empty exact Simple blocks", blocked("no_eligible_chips"),
            task={"work": "bounded", "selected_category": "Simple", "exact_category": True}, target=draft)

    edited = deepcopy(candidate_catalog)
    edited["categories"]["Normal"]["models"].reverse()
    model = edited["models"]["gpt-6-luna"]
    model["efforts"].append("host_default")
    model["effort_evidence"]["host_default"] = "legacy_routing"
    edited["categories"]["Simple"]["models"][0]["effort"] = "host_default"
    save(edited)
    request("independent Normal order", {"model": "gpt-6-luna", "reasoning_effort": "medium"}, target=draft)
    request("independent Hard order", {"model": sol, "reasoning_effort": "high"},
            task={"work": "planning"}, target=draft)
    request("host default omits effort", {"model": "gpt-6-luna", "reasoning_effort": None,
                                          "effort_policy": "host_default"}, task={"work": "bounded"}, target=draft)
    request("explicit effort overrides omission", {"model": "gpt-6-luna", "reasoning_effort": "medium"},
            task={"work": "bounded"}, constraints={"efforts": ["medium"]}, target=draft)

    for args, payload, diagnostic in (
        (["--input", "-"], '{"task":{},"task":{}}', "duplicate"),
        (["--input", "-"], '{"usage":{"input_tokens":NaN}}', "invalid json constant"),
        (["--input", "-"], '{"usage":{"input_tokens":1e999}}', "non-finite"),
        (["--input", "-"], '{"task":{"dimensions":{"judgment":"mechanical"}}}', "task.dimensions.reasoning"),
        (["--input", "-"], '{"task":{"selected_tier":"Fast","selected_category":"Normal"}}', "conflicts"),
        (["--input", "-"], '{"constraints":{"models":["a","a"],"model_source":"exact"}}', "exactly one"),
        (["--work", "bounded", "--input-tokens", "-1"], None, "non-negative"),
        (["--input", "missing.json"], None, "cannot read"),
    ):
        invalid = invoke(bundle, args, cwd, day, payload)
        require(f"invalid {diagnostic} exit and stdout", (invalid.returncode, invalid.stdout), (2, ""))
        require(f"invalid {diagnostic} on stderr", diagnostic in invalid.stderr.lower(), True)
    valid = invoke(bundle, ["--validate-catalog"], cwd, day)
    require("valid catalog", (valid.returncode, valid.stderr, json.loads(valid.stdout)["valid"]), (0, "", True))
    edited["categories"]["Simple"]["models"].append(edited["categories"]["Simple"]["models"][0])
    save(edited)
    invalid = invoke(draft, ["--validate-catalog"], cwd, day)
    require("semantic failure stream", (invalid.returncode, invalid.stderr), (1, ""))
    codes = {issue["code"] for issue in json.loads(invalid.stdout)["errors"]}
    require("duplicate chip error", "duplicate_membership" in codes, True)
    draft_file.write_text('{"schema_version":2,"schema_version":2}', encoding="utf-8")
    invalid = invoke(draft, ["--validate-catalog"], cwd, day)
    require("malformed catalog stream", (invalid.returncode, invalid.stdout), (2, ""))
    require("duplicate catalog key diagnostic", "duplicate" in invalid.stderr.lower(), True)
    draft_file.unlink()
    help_only = invoke(draft, ["--help"], cwd, day)
    require("standalone help", (help_only.returncode, help_only.stderr, "deprecated" in help_only.stdout.lower()),
            (0, "", True))
    print("candidate: routing and CLI controls passed")


def reconcile_catalog(bundle, cwd, fixture, deltas):
    """Reconcile the reviewed v2 catalog directly against the pinned source facts."""
    original = PUBLISHED / "reference/catalog.json"
    candidate = bundle / "reference/catalog.json"
    v1 = json.loads(original.read_bytes())
    v2 = json.loads(candidate.read_bytes())
    old_rows = {}
    for tier in v1["tiers"].values():
        for row in tier:
            old_rows.setdefault(row["model"], []).append(row)
    models = v2["models"]
    retired = {name.casefold().replace(" ", "-"): row for name, row in v2["retired_models"].items()}
    reviewed_retirements = deltas["retirements"]
    require("retirement IDs", set(retired), set(reviewed_retirements))
    for model_id, (name, retired_on) in reviewed_retirements.items():
        record = retired[model_id]
        require(f"{name}: retirement facts", (record["display_name"], record["retired_on"]), (name, retired_on))
    require("v1 JSON retirements retained", sorted(set(v1["retired_models"]["names"]) -
                                                   {row["display_name"] for row in retired.values()}), [])
    require("active IDs", set(models), set(old_rows) - set(retired))
    require("unmapped legacy rate IDs", sorted(set(v1["rates"]) - set(models) - set(retired)), [])

    removed_promos = {}
    for model_id, record in {**models, **retired}.items():
        expected = []
        for rate in v1["rates"].get(model_id, []):
            condition = rate["condition"]
            if condition.startswith("promotional "):
                _, mode, until = condition.split()
                when = date.fromisoformat(fixture["as_of"])
                deadline = date.fromisoformat(until)
                if when > deadline or (mode == "before" and when == deadline):
                    removed_promos.setdefault(model_id, []).append(condition)
                    continue
            expected.append(rate)
        require(f"{model_id}: retained rates", record.get("rates", []), expected)
    require("expired promotion inventory", removed_promos, deltas["expired_promotions"])

    groups = {group["name"]: [group["starting"], *group["alternatives"]] for group in v1["task_defaults"]}
    require("legacy task group inventory", set(groups),
            {name for names in deltas["membership_sources"].values() for name in names})
    old_policies = v1["routing_policy"]
    widened = {
        f"{pattern}*": "prohibited" for pattern in old_policies["never_route"]
    } | {
        pattern if pattern.endswith("*") else f"{pattern}*": "explicit_only"
        for pattern in old_policies["explicit_only"]
    }
    require("family policies", v2["family_policies"], widened)
    policy = {model_id: next((value for pattern, value in widened.items() if fnmatchcase(model_id, pattern)),
                             "automatic") for model_id in models}
    require("per-model policy overrides", {model_id: row["routing_policy"] for model_id, row in models.items()
                                           if row["routing_policy"] != "automatic"}, {})

    old_sources = v1["sources"]
    expected_sources = {key: {field: source[field] for field in ("url", "snapshot")}
                        for key, source in old_sources.items() if key != deltas["dropped_source"]}
    expected_sources["legacy_routing"] = {"url": "urn:subagent-model-router:catalog-v1",
                                         "snapshot": old_sources["model_catalog"]["snapshot"]}
    require("dated sources", v2["sources"], expected_sources)
    require("pricing units", v2["pricing_units"],
            {key: old_sources["pricing"][key] for key in ("currency", "unit_tokens")})
    require("Copilot credits", v2["credits"], v1["credits"])

    ranges = {}
    for model_id, rows in old_rows.items():
        model = models[model_id]
        require(f"{model_id}: provider", {row["provider"] for row in rows}, {model["provider"]})
        require(f"{model_id}: availability", {row["status"] for row in rows}, {model["availability"]})
        expected_verification = {"model_catalog": old_sources["model_catalog"]["snapshot"]}
        if model["rates"]:
            expected_verification["pricing"] = old_sources["pricing"]["snapshot"]
        require(f"{model_id}: verification provenance", model["verification"], expected_verification)
        row_efforts = {row["effort_spec"] for row in rows}
        if ranged := sorted(effort for effort in row_efforts if effort.endswith("+")):
            ranges[model_id] = ranged
        require(f"{model_id}: exact effort evidence", model["effort_evidence"],
                {effort: "legacy_routing" for effort in row_efforts if not effort.endswith("+")})
        require(f"{model_id}: usable efforts", set(model["efforts"]), set(model["effort_evidence"]))
        require(f"{model_id}: restricted efforts", set(model["effort_eligibility"]) - set(model["efforts"]), set())
        for row in rows:
            effort = row["effort_spec"]
            conditions = model["eligibility"] | model["effort_eligibility"].get(effort, {})
            expected = row["eligibility"].copy()
            if model_id in v1["special_conditions"]:
                expected["special_conditions"] = v1["special_conditions"][model_id]
            require(f"{model_id}: {effort} restrictions", conditions, expected)
    require("unverified effort ranges", ranges, deltas["unverified_effort_ranges"])
    require("special condition identities", set(v1["special_conditions"]) - set(models), set())

    assigned = set()
    conflicts = {}
    for category, default in (("Simple", "medium"), ("Normal", "medium"), ("Hard", "xhigh"), ("Premium", "xhigh")):
        config = v2["categories"][category]
        require(f"{category}: default effort", config["default_effort"], default)
        if category == "Premium":
            order = deltas["premium_order"]
            require("Premium explicit-use inventory", set(order),
                    {model_id for model_id, rule in policy.items() if rule == "explicit_only"})
            preferences = {model_id: {"medium"} for model_id in order}
        else:
            preferences = {}
            for name in deltas["membership_sources"][category]:
                for entry in groups[name]:
                    preferences.setdefault(entry["model"], set()).add(entry["effort"])
            order = list(preferences)
        require(f"{category}: membership and order", [chip["id"] for chip in config["models"]], order)
        for chip in config["models"]:
            model_id = chip["id"]
            assigned.add(model_id)
            legacy = preferences[model_id]
            conflict_key = f"{category}:{model_id}"
            effective = chip.get("effort", default)
            if legacy != {effective}:
                conflict = deltas["effort_conflicts"].get(conflict_key, {})
                conflicts[conflict_key] = conflict
                require(f"{conflict_key}: legacy efforts", sorted(legacy), sorted(conflict.get("legacy", [])))
                require(f"{conflict_key}: reviewed effort", effective, conflict.get("selected"))
            elif default in legacy:
                require(f"{conflict_key}: inherited default", "effort" in chip, False)
    require("accounted effort conflicts", conflicts, deltas["effort_conflicts"])
    require("automatic IDs losing board placement", sorted(model_id for model_id in set(models) - assigned
                                                          if policy[model_id] == "automatic"),
            deltas["unassigned_automatic"])

    converter = bundle / "migrate.py"
    migrated = cwd / "rerun.json"
    roundtripped = cwd / "roundtrip.json"
    for src, dst in ((original, migrated), (migrated, roundtripped)):
        check = subprocess.run([sys.executable, str(converter), str(src), str(dst)],
                               cwd=cwd, capture_output=True, timeout=30, check=False)
        require("migration exit and streams", (check.returncode, check.stdout, check.stderr), (0, b"", b""))
        if dst.read_bytes() != candidate.read_bytes():
            raise ValueError(f"migration bytes differ for {dst.name}")
    print("compare: all catalog facts, migration rerun and v2 round-trip passed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--baseline", action="store_true", help="confirm the specific old behavior failures")
    modes.add_argument("--candidate", type=Path, metavar="DIR", help="verify the isolated v2 bundle")
    modes.add_argument("--compare", type=Path, metavar="DIR", help="verify both bundles and report intentional differences")
    args = parser.parse_args(argv)
    requested = args.compare or args.candidate
    if requested is not None:
        requested = requested.resolve()
        if not all((requested / member).is_file() for member in ("scripts/route.py", "reference/catalog.json")):
            parser.error(f"expected a routing bundle with scripts/route.py and reference/catalog.json: {requested}")
    try:
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="catalog-contract-") as temporary:
            cwd = Path(temporary)
            if args.compare or not args.candidate:
                verify(PUBLISHED, fixture, cwd, "baseline",
                       prove_red=bool(args.baseline or args.compare), compare=bool(args.compare))
            if requested is not None:
                verify(requested, fixture, cwd, "candidate")
                candidate_controls(requested, cwd, fixture)
            if args.compare:
                deltas = json.loads(DELTAS.read_bytes())
                require("reviewed route deltas",
                        {case["id"]: case["deltas"] for case in fixture["cases"] if "deltas" in case}, deltas["routes"])
                reconcile_catalog(requested, cwd, fixture, deltas)
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        print(f"catalog contract: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
