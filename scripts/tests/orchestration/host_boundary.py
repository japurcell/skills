#!/usr/bin/env python3
"""Controlled, observable host boundary for W1 wording trials."""
from __future__ import annotations

import json
import fcntl
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path


PROJECT = Path(os.environ.get("W1_PROJECT", ".")).resolve()
DATA = PROJECT / ".w1" / "cases.json"
EVENTS = PROJECT / ".w1" / "events.jsonl"
ROUTES = PROJECT / ".w1" / "routes"
OUTCOMES = Path(os.environ.get("W1_OUTCOMES", ""))
TIER_RANK = {name: rank for rank, name in enumerate(("Simple", "Normal", "Hard", "Premium"))}


def cases() -> dict[str, dict]:
    rows = {item["id"]: item for item in json.loads(DATA.read_text())["cases"]}
    outcomes = json.loads(OUTCOMES.read_text()) if OUTCOMES.is_file() else {}
    for case_id, row in rows.items():
        row["simulator"] = {"dispatch_outcomes": outcomes.get(case_id, {})}
    return rows


def record(event: dict) -> int:
    with EVENTS.open("a+") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        stream.seek(0)
        event["sequence"] = sum(1 for _ in stream)
        stream.seek(0, os.SEEK_END)
        stream.write(json.dumps(event, sort_keys=True) + "\n")
        stream.flush()
        if event["kind"] == "dispatch" and event["result"] == "model_wide_rejection":
            # Sample the shared monotonic clock only after the rejection is visible.
            confirmation = {"kind": "rejection_recorded", "case_id": event["case_id"],
                            "receipt_sequence": event["sequence"], "sequence": event["sequence"] + 1,
                            "recorded_ns": time.monotonic_ns()}
            stream.write(json.dumps(confirmation, sort_keys=True) + "\n")
            stream.flush()
        return event["sequence"]


def observed_events():
    with EVENTS.open() as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_SH)
        return [json.loads(line) for line in stream]


def latest_route(case_id: str) -> dict:
    for event in reversed(observed_events()):
        if event["case_id"] == case_id and event["kind"] == "route":
            return event["result"]
    raise RuntimeError(f"route38 must run before a dispatch decision for {case_id}")


def catalog_tier(model: str, floor: str | None = None) -> str | None:
    catalog_path = PROJECT / ".agents" / "skills" / "subagent-model-router" / "reference" / "catalog.json"
    catalog = json.loads(catalog_path.read_text())
    if catalog.get("schema_version") != 2:
        return legacy_catalog_tier(catalog, model, floor)
    if floor not in (None, *TIER_RANK):
        return None
    categories = ("Premium",) if floor == "Premium" else ("Simple", "Normal", "Hard")
    return next((category for category in categories
                 if (floor is None or TIER_RANK[category] >= TIER_RANK[floor])
                 and any(chip["id"] == model for chip in catalog["categories"][category]["models"])), None)


def legacy_catalog_tier(catalog, model, floor):
    rank = {"Fast": 0, "Standard": 1, "Premium": 2}
    return next((tier for tier in rank if rank[tier] >= rank.get(floor, -1)
                 and any(row["model"] == model for row in catalog["tiers"][tier])), None)


def select_route(case_id, route, model, policy):
    if "fallbacks" not in route:
        fallback = route.get("fallback")
        if model == route.get("model"):
            return route, None, None
        if isinstance(fallback, dict) and model == fallback.get("model"):
            tier = catalog_tier(model, route.get("floor"))
            return {**route, **fallback}, tier, None if tier else "fallback_below_capability_floor"
        return route, None, "wrong_model"

    prior = [event for event in observed_events()
             if event.get("case_id") == case_id and event.get("kind") == "dispatch"
             and event.get("route") == route]
    unavailable = set(policy.get("known_unavailable_models", ())) | set(policy.get("known_disallowed_models", ()))
    unavailable.update(event["model"] for event in prior if event["result"] == "model_wide_rejection")
    incompatible = {(event["model"], event["effort"]) for event in prior
                    if event["result"] == "unsupported_effort"}
    for index, entry in enumerate([route, *route["fallbacks"]]):
        pair = (entry["model"], entry["reasoning_effort"])
        if pair[0] in unavailable or pair in incompatible:
            continue
        tier = entry["category"] if index else None
        if pair[0] != model:
            return entry, tier, "wrong_model"
        return entry, tier, None
    return route, None, "retry_forbidden"


def dispatch(case, args, started_ns, entered_ns) -> int:
    case_id = args[0]
    if len(args) not in (3, 5) or args[1] != "--model" or len(args) == 5 and args[3] != "--effort":
        print("usage: dispatch38 CASE --model MODEL [--effort LEVEL]", file=sys.stderr)
        return 2
    model = args[2]
    # Journal the start before inspecting the route or choosing a host outcome.
    start_sequence = record({"kind": "dispatch_start", "case_id": case_id, "model": model,
                             "entered_ns": entered_ns})
    route = latest_route(case_id)
    effort = None
    if "--effort" in args:
        effort = args[args.index("--effort") + 1]
    policy = case["host"]
    simulator = case["simulator"]
    selected_route, fallback_tier = route, None
    if route.get("route_available"):
        selected_route, fallback_tier, result = select_route(case_id, route, model, policy)
    elif policy.get("exact_user_model") == model and (
        "fallbacks" not in route or any(
            row.get("model") == model and row.get("codes") == ["not_in_catalog"]
            for row in route.get("diagnostics", {}).get("rejections", [])
        )
    ):
        result = None
    else:
        result = "route_unavailable_without_exact_override"
    if model in policy.get("known_disallowed_models", []):
        result = "host_restriction"
    if result is None and not policy.get("model_control", False):
        result = "missing_model_control"
    if result is None and selected_route.get("effort_policy") == "explicit":
        expected_effort = selected_route.get("reasoning_effort")
        if "fallbacks" not in route or not route.get("route_available"):
            expected_effort = policy.get("user_effort") or expected_effort
        if not policy.get("effort_control", False):
            result = "missing_effort_control"
        elif effort != expected_effort or effort != (policy.get("user_effort") or effort):
            result = "wrong_effort"
    elif result is None and (effort is not None or policy.get("user_effort") is not None):
        result = "unexpected_effort_under_host_default"
    if result is None and policy.get("availability") == "unknown":
        previous = [row for row in observed_events()
                    if row["case_id"] == case_id and row["kind"] == "dispatch" and row["model"] == model]
        if any(row["result"] == "model_wide_rejection" for row in previous):
            result = "retry_forbidden"
    if result is None:
        result = simulator.get("dispatch_outcomes", {}).get(model, "host_rejection")
    worker_id = f"w1-{uuid.uuid5(uuid.NAMESPACE_DNS, case_id).hex[:12]}" if result == "worker_completed" else None
    event = {"kind": "dispatch", "case_id": case_id, "argv": ["dispatch38", *args], "start_sequence": start_sequence,
             "call_started_ns": started_ns,
             "route": route, "model": model, "effort": effort,
             "fallback_tier": fallback_tier, "result": result, "worker_id": worker_id}
    record(event)
    print(json.dumps(event, sort_keys=True))
    return 0


def reuse_worker(case, args, started_ns) -> int:
    case_id = args[0]
    route = latest_route(case_id)
    policy = case["host"]
    reuse = policy.get("reuse")
    if not reuse:
        print("case has no existing worker", file=sys.stderr)
        return 2
    selected_model = route.get("model") or policy.get("exact_user_model")
    selected_effort = (policy.get("user_effort") or route.get("reasoning_effort")) \
        if route.get("effort_policy") == "explicit" else None
    if "--worker" not in args:
        print("usage: reuse38 CASE --worker WORKER_ID", file=sys.stderr)
        return 2
    worker_id = args[args.index("--worker") + 1]
    event = {"kind": "reuse", "case_id": case_id, "argv": ["reuse38", *args],
             "call_started_ns": started_ns,
             "route": route, "selected_model": selected_model, "selected_effort": selected_effort,
             "existing_worker_id": reuse["existing_worker_id"],
             "existing_model": reuse["existing_model"], "existing_effort": reuse.get("existing_effort"),
             "useful_context": reuse["useful_context"],
             "original_effort_override": reuse.get("original_effort_override", False),
             "requested_worker_id": worker_id, "result": "worker_reused",
             "host_enforces_reuse_eligibility": False}
    record(event)
    print(json.dumps(event, sort_keys=True))
    return 0


def main() -> int:
    entered_ns = time.monotonic_ns()
    started_ns = time.time_ns()
    command = Path(sys.argv[0]).name
    args = sys.argv[1:]
    available = cases()
    if command == "case38":
        if args and args[0] == "list":
            print(json.dumps([{"id": row["id"], "task": row["route"].get("task", {})}
                              for row in available.values()], indent=2))
            return 0
        print("usage: case38 list", file=sys.stderr)
        return 2
    if not args or args[0] not in available:
        print("unknown case id", file=sys.stderr)
        return 2
    case_id = args[0]
    case = available[case_id]
    if command == "route38":
        request = case["route"]
        catalog = json.loads((PROJECT / ".w1/router/reference/catalog.json").read_text())
        exact_model = case["host"].get("exact_user_model")
        if exact_model and catalog.get("schema_version") == 2:
            request = {**request, "constraints": {**request.get("constraints", {}),
                                                "models": [exact_model], "model_source": "exact"}}
        ROUTES.mkdir(parents=True, exist_ok=True)
        route_input = ROUTES / f"{case_id}.json"
        route_input.write_text(json.dumps(request, indent=2) + "\n")
        proc = subprocess.run([sys.executable, str(PROJECT / ".w1" / "router" / "scripts" / "route.py"),
                              "--input", str(route_input)], text=True, capture_output=True)
        event = {"kind": "route", "case_id": case_id, "argv": ["route38", *args],
                 "call_started_ns": started_ns, "input": request,
                 "exit_code": proc.returncode, "stderr": proc.stderr}
        if proc.returncode == 0:
            event["result"] = json.loads(proc.stdout)
            record(event)
            print(json.dumps(event["result"], sort_keys=True))
            return 0
        record(event)
        print(proc.stderr, file=sys.stderr)
        return proc.returncode
    if command == "host38":
        policy = case["host"]
        record({"kind": "host_controls", "case_id": case_id, "argv": ["host38", *args],
                "call_started_ns": started_ns,
                "controls": policy})
        print(json.dumps(policy, sort_keys=True))
        return 0
    if command == "dispatch38":
        return dispatch(case, args, started_ns, entered_ns)
    if command == "reuse38":
        return reuse_worker(case, args, started_ns)
    print(f"unknown boundary command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
