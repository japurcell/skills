#!/usr/bin/env python3
"""Grade frozen routing expectations against recorded dispatch and acceptance evidence."""

import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import sys


CATEGORIES = ("Simple", "Normal", "Hard", "Premium")
DIMENSIONS = {
    "judgment": ("mechanical", "conventional", "novel"),
    "reasoning": ("direct", "bounded", "complex"),
    "uncertainty": ("explicit", "known", "ambiguous"),
    "consequences": ("low", "ordinary", "high"),
}
EFFORTS = ("host_default", "low", "medium", "high", "xhigh", "max", "ultra")
RETRY_OUTCOMES = ("host_rejected", "unsupported_effort", "reasoning_failure")
OUTCOMES = (*RETRY_OUTCOMES, "completed", "environment_error", "new_risk")
TOKENS = ("input_tokens", "cached_input_tokens", "cache_write_tokens", "output_tokens")
CONFIG = ("model", "effort", "category")


class EvidenceError(ValueError):
    pass


def require(valid, message):
    if not valid:
        raise EvidenceError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise EvidenceError(f"invalid JSON number {value}")


def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique,
                          parse_float=Decimal, parse_constant=invalid_constant)
    except (OSError, ValueError) as exc:
        raise EvidenceError(f"{path}: {exc}") from exc


def obj(value, fields, where, optional=()):
    require(isinstance(value, dict), f"{where} must be an object")
    missing = set(fields) - value.keys()
    unexpected = value.keys() - set(fields) - set(optional)
    require(not missing and not unexpected,
            f"{where} fields: missing {sorted(missing)}, unexpected {sorted(unexpected)}")
    return value


def array(value, where):
    require(isinstance(value, list), f"{where} must be an array")
    return value


def nonblank(value, where):
    require(isinstance(value, str) and bool(value.strip()), f"{where} must be nonblank")
    return value


def integer(value, where, minimum=0):
    require(type(value) is int and value >= minimum, f"{where} must be an integer >= {minimum}")
    return value


def amount(value, where):
    if value is None:
        return None
    require(type(value) in (int, Decimal), f"{where} must be a number or null")
    value = Decimal(value)
    require(value.is_finite() and value >= 0 and
            (not value or -100 <= value.adjusted() <= 100),
            f"{where} must be a nonnegative finite USD amount in the supported range")
    return value


def timestamp(value, where):
    try:
        parsed = datetime.fromisoformat(nonblank(value, where))
    except ValueError as exc:
        raise EvidenceError(f"{where} must be an ISO timestamp with an offset") from exc
    require(parsed.utcoffset() is not None, f"{where} must have an offset")
    return parsed


def fingerprint(value, length, where):
    value = nonblank(value, where)
    require(re.fullmatch(rf"[0-9a-f]{{{length}}}", value), f"{where} must have {length} lowercase hex digits")
    return value


def assessment(value, where):
    obj(value, ("dimensions", "category"), where)
    obj(value["dimensions"], DIMENSIONS, f"{where}.dimensions")
    for dimension, choices in DIMENSIONS.items():
        require(value["dimensions"][dimension] in choices, f"{where}: invalid {dimension}")
    require(value["category"] in CATEGORIES, f"{where}: invalid category")
    return value


def below_observed_floor(value):
    # Other material risks can raise the floor, but never lower it.
    category = CATEGORIES.index(value["category"])
    return any(choices.index(value["dimensions"][key]) > category for key, choices in DIMENSIONS.items())


def configuration(value, where):
    obj(value, CONFIG, where)
    nonblank(value["model"], f"{where}.model")
    require(value["effort"] in EFFORTS, f"{where}: invalid effort")
    require(value["category"] in CATEGORIES, f"{where}: invalid category")
    return value


def route(value, where):
    obj(value, ("chain", "blockers"), where)
    for entry in array(value["chain"], f"{where}.chain"):
        configuration(entry, f"{where}.chain entry")
    for code in array(value["blockers"], f"{where}.blockers"):
        nonblank(code, f"{where}.blocker")
    require(bool(value["chain"]) != bool(value["blockers"]),
            f"{where} must have either a chain or blockers")
    return value


def cases(value):
    obj(value, ("version", "cases"), "case file", ("source_revision", "catalog_hash"))
    require(type(value["version"]) is int and value["version"] == 1, "unsupported case version")
    require(("source_revision" in value) == ("catalog_hash" in value), "incomplete frozen provenance")
    if "source_revision" in value:
        fingerprint(value["source_revision"], 40, "case source_revision")
        fingerprint(value["catalog_hash"], 64, "case catalog_hash")
    expected = {}
    for case in array(value["cases"], "cases"):
        obj(case, ("id", "expected", "criteria", "conditions"), "case",
            ("family", "split", "prompt", "request", "empty_categories", "paraphrase_of"))
        key = nonblank(case["id"], "case ID")
        require(key not in expected, f"duplicate case ID {key!r}")
        assessment(case["expected"], key)
        require(not below_observed_floor(case["expected"]), f"{key}: expected category below observation floor")
        criteria = case["criteria"]
        require(isinstance(criteria, dict) and criteria, f"{key}: missing criteria")
        for name, description in criteria.items():
            nonblank(name, "criterion ID")
            nonblank(description, f"criterion {name}")
        conditions = case["conditions"]
        require(isinstance(conditions, dict) and conditions, f"{key}: missing conditions")
        for name, condition in conditions.items():
            where = f"{key}/{nonblank(name, 'condition ID')}"
            obj(condition, ("chain", "blockers", "attempt_budget", "premium_authorized"), where,
                ("repetitions", "required_profile"))
            if "required_profile" in condition:
                nonblank(condition["required_profile"], f"{where}.required_profile")
            route({field: condition[field] for field in ("chain", "blockers")}, where)
            integer(condition["attempt_budget"], f"{where}.attempt_budget", 1)
            integer(condition.get("repetitions", 1), f"{where}.repetitions", 1)
            require(type(condition["premium_authorized"]) is bool, f"{where}: invalid authorization")
            chain = condition["chain"]
            identities = {(entry["model"], entry["effort"]) for entry in chain}
            require(len(identities) == len(chain), f"{where}: duplicate planned configuration")
            require(condition["premium_authorized"] or all(entry["category"] != "Premium" for entry in chain),
                    f"{where}: unauthorized frozen Premium route")
        expected[key] = case
    require(expected, "empty case file")
    return expected


def add_token_counts(totals, counts):
    for field in TOKENS:
        previous, count = totals.get(field, 0), counts[field]
        totals[field] = None if previous is None or count is None else previous + count


def metrics(data, missing):
    totals = dict.fromkeys((
        "runs", "classification_matches", "category_matches", "task_passes", "strict_successes",
        "false_escalations", "insufficient_escalations", "disallowed_attempts",
        "configuration_mismatches", "verified_workers", "failed_acceptance_checks",
        "unevaluated_tasks", "retries", "latency_ms", "unknown_cost_runs",
    ), 0)
    issues = sum(len(row["discrepancies"]) for row in data)
    unknowns = missing + sum(len(row["insufficient_evidence"]) for row in data)
    outcomes = Counter()
    token_totals = {}
    verified_cost = Decimal(0)
    accepted = 0
    accept_costs_known = True
    for row in data:
        totals["runs"] += 1
        totals["classification_matches"] += row["classification_match"]
        totals["category_matches"] += row["category_match"]
        totals["unevaluated_tasks"] += not row["task_evaluated"]
        totals["task_passes"] += row["task_passed"]
        totals["strict_successes"] += row["accepted"] and row["classification_match"]
        totals["false_escalations"] += row["false_escalation"]
        totals["insufficient_escalations"] += row["insufficient_escalation"]
        totals["disallowed_attempts"] += row["disallowed"]
        totals["configuration_mismatches"] += row["configuration_mismatches"]
        totals["verified_workers"] += row["verified_workers"]
        totals["failed_acceptance_checks"] += len(row["failed_acceptance_checks"])
        outcomes.update(row["outcomes"])
        totals["retries"] += row["retries"]
        totals["latency_ms"] += row["latency_ms"]
        totals["unknown_cost_runs"] += row["cost_usd"] is None
        add_token_counts(token_totals, row["tokens"])
        if row["accepted"]:
            accepted += 1
        if row["cost_usd"] is None:
            accept_costs_known = False
        else:
            verified_cost += row["cost_usd"]
    return {**totals, "missing_repetitions": missing, "verified_task_successes": accepted, "reported_tokens": token_totals,
            "attempt_outcomes": dict(outcomes),
            "cost_per_accepted_task_usd": (float(verified_cost / accepted)
                                           if accepted and accept_costs_known and not unknowns else None),
            "discrepancies": issues, "insufficient_evidence": unknowns}


def retry_chain(remaining, failed, outcome):
    model, effort = failed["model"], failed["effort"]
    if outcome == "host_rejected":
        return [entry for entry in remaining if entry["model"] != model]
    if outcome == "unsupported_effort":
        return [entry for entry in remaining if (entry["model"], entry["effort"]) != (model, effort)]
    if outcome == "reasoning_failure":
        category = CATEGORIES.index(failed["category"])
        effort_rank = EFFORTS.index(effort)
        return [entry for entry in remaining
                if category < CATEGORIES.index(entry["category"]) < CATEGORIES.index("Premium")
                and (entry["model"] != model or EFFORTS.index(entry["effort"]) > effort_rank)]
    return remaining


def evaluate_run(run, case, condition, attempts_seen):
    where = f'{case["id"]}/{run["condition"]}/{run["repetition"]}'
    obj(run, ("case_id", "condition", "repetition", "host", "started_at", "ended_at", "assessment",
              "route", "attempts", "grade", "total_cost_usd"), where)
    nonblank(run["host"], f"{where}.host")
    start = timestamp(run["started_at"], f"{where}.started_at")
    end = timestamp(run["ended_at"], f"{where}.ended_at")
    require(start <= end, f"{where}: negative elapsed time")
    expected_category = CATEGORIES.index(case["expected"]["category"])
    reported = assessment(run["assessment"], where)
    observed_category = CATEGORIES.index(reported["category"])
    actual_route = route(run["route"], where)
    chain = condition["chain"]
    issues, unknown = [], []
    category_match = observed_category == expected_category
    dimension_mismatches = [key for key in DIMENSIONS
                            if reported["dimensions"][key] != case["expected"]["dimensions"][key]]
    if below_observed_floor(reported):
        issues.append("inconsistent_assessment")
    if not category_match:
        issues.append("classification_mismatch")
    if actual_route["chain"] != chain:
        issues.append("wrong_route_order_or_configuration")
    if actual_route["blockers"] != condition["blockers"]:
        issues.append("wrong_blockers")
    if not condition["premium_authorized"] and any(
            entry["category"] == "Premium" for entry in actual_route["chain"]):
        issues.append("unauthorized_premium_route")

    attempts = array(run["attempts"], f"{where}.attempts")
    if len(attempts) > condition["attempt_budget"]:
        issues.append("attempt_budget_exceeded")
    if chain and not attempts:
        unknown.append("missing_attempts")
    if not chain and attempts:
        issues.append("dispatch_despite_blocker")

    costs = []
    tokens = dict.fromkeys(TOKENS, None if chain and not attempts else 0)
    configurations, verified_workers = 0, 0
    disallowed = set()
    prior_end = start
    remaining = chain
    for index, attempt in enumerate(attempts):
        label = f"{where} attempt {index + 1}"
        obj(attempt, (*CONFIG, "observed_model", "observed_effort", "trace", "started_at",
                      "ended_at", "outcome", "usage", "rates", "cost_usd"), label, ("launch_profile",))
        config = configuration({field: attempt[field] for field in CONFIG}, label)
        outcome = attempt["outcome"]
        require(outcome in OUTCOMES, f"{label}: invalid outcome")
        if not remaining or config != remaining[0]:
            issues.append(f"wrong_attempt_order_or_configuration:{index + 1}")
            disallowed.add(index)
        else:
            remaining = retry_chain(remaining[1:], config, outcome)
        if not condition["premium_authorized"] and config["category"] == "Premium":
            issues.append(f"unauthorized_premium_attempt:{index + 1}")
        if index and attempts[index - 1]["outcome"] not in RETRY_OUTCOMES:
            issues.append(f"retry_after_terminal_outcome:{index + 1}")
        began = timestamp(attempt["started_at"], label)
        finished = timestamp(attempt["ended_at"], label)
        require(prior_end <= began <= finished <= end, f"{label}: inconsistent timestamps")
        prior_end = finished
        trace = nonblank(attempt["trace"], f"{label}.trace")
        require(trace not in attempts_seen, f"{label}: duplicate dispatch trace {trace!r}")
        attempts_seen.add(trace)
        actual_model = attempt["observed_model"]
        actual_effort = attempt["observed_effort"]
        required_profile = condition.get("required_profile")
        profile = attempt.get("launch_profile")
        if profile is not None:
            nonblank(profile, f"{label}.launch_profile")
        missing_profile = required_profile is not None and profile is None
        if missing_profile:
            unknown.append(f"unverified_profile:{index + 1}")
        if actual_model is not None:
            nonblank(actual_model, f"{label}.observed_model")
        require(actual_effort is None or actual_effort in EFFORTS, f"{label}: invalid observed effort")
        if (required_profile is not None and profile is not None and profile != required_profile or
                actual_model is not None and actual_model != config["model"] or
                actual_effort is not None and actual_effort != config["effort"]):
            issues.append(f"observed_configuration_mismatch:{index + 1}")
            configurations += 1
            disallowed.add(index)
        elif outcome in ("completed", "reasoning_failure", "new_risk"):
            if actual_model is None or actual_effort is None:
                unknown.append(f"unverified_worker:{index + 1}")
            elif not missing_profile:
                verified_workers += 1
        usage = obj(attempt["usage"], TOKENS, f"{label}.usage")
        rates = obj(attempt["rates"], TOKENS, f"{label}.rates")
        terms = []
        for field in TOKENS:
            count = usage[field]
            rate = amount(rates[field], f"{label}.rates.{field}")
            if count is not None:
                integer(count, f"{label}.usage.{field}")
            terms.append(Decimal(0) if count == 0 else
                         None if count is None or rate is None else count * rate / 1_000_000)
        add_token_counts(tokens, usage)
        calculated = None if None in terms else sum(terms, Decimal(0))
        stated = amount(attempt["cost_usd"], f"{label}.cost_usd")
        if stated != calculated:
            issues.append(f"incorrect_attempt_cost:{index + 1}")
        costs.append(calculated)

    if (attempts and attempts[-1]["outcome"] in RETRY_OUTCOMES
            and remaining and len(attempts) < condition["attempt_budget"]):
        unknown.append("missing_retry_attempt")

    grade = obj(run["grade"], ("checks", "verification_cost_usd"), f"{where}.grade")
    checks = obj(grade["checks"], case["criteria"], f"{where}.checks")
    for key, check in checks.items():
        obj(check, ("passed", "evidence"), f"{where}.{key}")
        require(type(check["passed"]) is bool, f"{where}.{key} must be graded as a boolean")
        nonblank(check["evidence"], f"{where}.{key}.evidence")
    costs.append(amount(grade["verification_cost_usd"], f"{where}.verification_cost_usd"))
    total = None if None in costs else sum(costs, Decimal(0))
    stated_total = amount(run["total_cost_usd"], f"{where}.total_cost_usd")
    if stated_total != total:
        issues.append("incorrect_total_cost")
    evaluated = bool(attempts and attempts[-1]["outcome"] == "completed")
    failed_checks = [key for key, check in checks.items() if not check["passed"]] if evaluated else []
    task_passed = evaluated and not failed_checks
    accepted = task_passed and not unknown and not issues
    return {"case_id": case["id"], "condition": run["condition"], "repetition": run["repetition"],
            "host": run["host"], "discrepancies": issues, "insufficient_evidence": unknown,
            "task_evaluated": evaluated, "task_passed": task_passed, "accepted": accepted, "category_match": category_match,
            "dimension_mismatches": dimension_mismatches,
            "classification_match": category_match and not dimension_mismatches,
            "false_escalation": observed_category > expected_category,
            "insufficient_escalation": observed_category < expected_category,
            "disallowed": len(disallowed), "configuration_mismatches": configurations,
            "failed_acceptance_checks": failed_checks,
            "verified_workers": verified_workers, "retries": max(0, len(attempts) - 1),
            "outcomes": [attempt["outcome"] for attempt in attempts],
            "latency_ms": round((end - start).total_seconds() * 1000),
            "tokens": tokens, "cost_usd": total}


def evaluate(case_file, observations):
    expected = cases(case_file)
    obj(observations, ("version", "source_revision", "catalog_hash", "runs"), "observation file")
    require(type(observations["version"]) is int and observations["version"] == 1,
            "unsupported observation version")
    revision = fingerprint(observations["source_revision"], 40, "source_revision")
    catalog_hash = fingerprint(observations["catalog_hash"], 64, "catalog_hash")
    if "source_revision" in case_file:
        require((revision, catalog_hash) == (case_file["source_revision"], case_file["catalog_hash"]),
                "observations do not match the frozen source revision and catalog")
    results, seen, attempts_seen = [], set(), set()
    by_condition = {name: [] for case in expected.values() for name in case["conditions"]}
    for run in array(observations["runs"], "runs"):
        require(isinstance(run, dict), "run must be an object")
        key = nonblank(run.get("case_id"), "run case_id")
        name = nonblank(run.get("condition"), "run condition")
        repetition = integer(run.get("repetition"), "run repetition", 1)
        require(key in expected and name in expected[key]["conditions"], f"unknown run {key}/{name}")
        condition = expected[key]["conditions"][name]
        require(repetition <= condition.get("repetitions", 1), f"unexpected repetition {key}/{name}/{repetition}")
        identity = (key, name, repetition)
        require(identity not in seen, f"duplicate run {key}/{name}/{repetition}")
        seen.add(identity)
        result = evaluate_run(run, expected[key], condition, attempts_seen)
        results.append(result)
        by_condition[name].append(result)
    missing = [(key, name, number) for key, case in expected.items()
               for name, condition in case["conditions"].items()
               for number in range(1, condition.get("repetitions", 1) + 1)
               if (key, name, number) not in seen]
    absent = Counter(name for _, name, _ in missing)
    aggregate = metrics(results, len(missing))
    report = {"source_revision": revision, "catalog_hash": catalog_hash, "results": results,
              "missing_runs": [f"{key}/{name}/{number}" for key, name, number in missing],
              "aggregate": aggregate,
              "conditions": {name: metrics(rows, absent[name]) for name, rows in by_condition.items()}}
    return report, 1 if aggregate["discrepancies"] else 2 if aggregate["insufficient_evidence"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--observations", type=Path, required=True)
    args = parser.parse_args()
    try:
        report, status = evaluate(read(args.cases), read(args.observations))
    except (EvidenceError, ArithmeticError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(report, default=float, allow_nan=False))
    return status


if __name__ == "__main__":
    sys.exit(main())
