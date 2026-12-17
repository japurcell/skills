#!/usr/bin/env python3
"""Exercise the bundled routing CLI with frozen inputs from outside its checkout."""

import argparse
from copy import deepcopy
from datetime import date
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).with_name("model_routing") / "cases.json"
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


def verify(bundle, ordered, fixture, cwd):
    for case in fixture["cases"]:
        target = ordered if case["id"] in FIXTURE_CASES else bundle
        document = route(target, case, cwd, fixture["as_of"])
        failed = mismatches(case, document, "common") | mismatches(case, document, "candidate")
        if failed:
            raise ValueError(f"{case['id']}: mismatch (actual, expected): {failed}")
        print(f"{case['id']}: passed")


def require(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: {actual!r}, expected {expected!r}")


FIXTURE_CASES = {
    "bounded-order-with-prices", "bounded-order-without-prices", "luna-price-control", "haiku-price-control",
}

# USD per million tokens for historical pricing assertions.
FIXED_RATES = {
    "claude-haiku-5.5": [
        {"condition": "≤100K", "input": 0.1, "cached_input": 0.01, "cache_write": 0.125, "output": 0.5},
        {"condition": ">100K", "input": 0.5, "cached_input": 0.05, "cache_write": 0.625, "output": 2.5},
    ],
    "gpt-5.6-luna": [
        {"condition": "≤200K", "input": 0.2, "cached_input": 0.02, "cache_write": 0.25, "output": 1.2},
        {"condition": ">200K", "input": 0.4, "cached_input": 0.04, "cache_write": 0.5, "output": 1.8},
    ],
    "mai-code-2-flash": [
        {"condition": "promotional before 2027-05-17", "input": 0.05, "cached_input": 0.005, "cache_write": None, "output": 0.25},
        {"condition": "default", "input": 0.1, "cached_input": 0.01, "cache_write": None, "output": 0.5},
    ],
    "gemini-3.8-flash": [
        {"condition": "promotional through 2026-12-31", "input": 0.75, "cached_input": 0.075, "cache_write": None, "output": 3.75},
    ],
}


def ordered_fixture(bundle, cwd):
    target = cwd / "ordered"
    (target / "scripts").mkdir(parents=True)
    (target / "reference").mkdir()
    (target / "scripts/route.py").write_bytes((bundle / "scripts/route.py").read_bytes())
    path = bundle / "reference/catalog.json"
    catalog = json.loads(path.read_bytes())
    for model, rates in FIXED_RATES.items():
        catalog["models"][model]["rates"] = rates
    orders = {
        "Simple": ("claude-haiku-5.5", "gpt-5.6-luna"),
        "Normal": ("gpt-6.2-sol", "gpt-6.1-sol"),
        "Hard": ("gpt-6.2-sol",),
    }
    for category, models in orders.items():
        catalog["categories"][category]["models"] = [
            {"id": model, **({"effort": "high"} if category == "Hard" else {})} for model in models
        ]
    (target / "reference/catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    return target


def candidate_controls(bundle, ordered, cwd, route_fixture):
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
                  "failed_model": sol, "failed_effort": "medium"}, target=ordered)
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
                               "failure": {failure: True}}, target=ordered)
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
                usage={"input_tokens": tokens, "output_tokens": 1000}, target=ordered, as_of=as_of)
    for reuse, expected in ((False, 0.011525), (True, 0.010625)):
        request(f"cache rate {reuse}", {"estimated_cost_usd": expected},
                constraints=pin("claude-haiku-5.5"),
                usage={"input_tokens": 89_000, "cached_input_tokens": 10_000,
                       "cache_write_tokens": 1000, "output_tokens": 3000, "cache_reuse_confirmed": reuse},
                target=ordered)
    priced = next(case for case in route_fixture["cases"] if case["id"] == "bounded-order-with-prices")
    unpriced = next(case for case in route_fixture["cases"] if case["id"] == "bounded-order-without-prices")
    chains = []
    for case in (priced, unpriced):
        result = route(ordered, case, cwd, day)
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
    edited["categories"]["Normal"]["models"] = [{"id": "gpt-6-luna"}, {"id": sol}]
    edited["categories"]["Hard"]["models"] = [
        {"id": sol, "effort": "high"}, {"id": "gpt-6.1-sol", "effort": "high"},
    ]
    model = edited["models"]["gpt-6-luna"]
    model["efforts"].append("host_default")
    model["effort_evidence"]["host_default"] = "legacy_routing"
    edited["categories"]["Simple"]["models"] = [{"id": "gpt-6-luna", "effort": "host_default"}]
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="catalog-contract-") as temporary:
            cwd = Path(temporary)
            ordered = ordered_fixture(PUBLISHED, cwd)
            verify(PUBLISHED, ordered, fixture, cwd)
            candidate_controls(PUBLISHED, ordered, cwd, fixture)
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        print(f"catalog contract: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
