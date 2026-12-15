#!/usr/bin/env python3
"""Apply subagent-model-router policy to one JSON request."""

from __future__ import annotations

import json
import argparse
from datetime import date
from fnmatch import fnmatchcase
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reference" / "catalog.json"
TIERS = ("Fast", "Standard", "Premium")
TIER_RANK = {tier: index for index, tier in enumerate(TIERS)}
EFFORT_ORDER = ("low", "medium", "high", "xhigh", "max", "ultra")
EFFORTS = set(EFFORT_ORDER)
WORK_CHOICES = ("bounded", "standard", "coding", "exploration", "planning", "execplan", "review")
REVIEW_CHOICES = ("mechanical", "substantive", "security")
RISK_CHOICES = (
    "security_sensitive", "high_stakes", "unusually_difficult", "repeated_reasoning_failures",
    "user_requested_best_quality", "new_evidence_raises_floor", "stakes_or_ambiguity_increased",
    "important_review_miss",
)
FAILURE_CHOICES = (
    "reasoning_gap", "repeated_constraints_missed", "repeated_reasoning_failures",
    "new_evidence_raises_floor", "context_does_not_fit",
)


class RouteError(ValueError):
    pass


class CatalogInputError(RouteError):
    """The catalog cannot be read or parsed."""


def _object(value, name, allowed):
    if not isinstance(value, dict):
        raise RouteError(f"{name} must be an object")
    unknown = set(value) - set(allowed)
    if unknown:
        raise RouteError(f"{name} has unknown fields: {', '.join(sorted(unknown))}")


class _StoreNamedFlag(argparse.Action):
    def __init__(self, option_strings, dest, value, **kwargs):
        self.value = value
        super().__init__(option_strings, dest, **kwargs)

    def __call__(self, parser, namespace, name, option_string=None):
        flags = getattr(namespace, self.dest, None)
        if flags is None:
            flags = {}
        flags[name] = self.value
        setattr(namespace, self.dest, flags)


def _validate_request(request):
    _object(request, "request", ("task", "constraints", "usage"))
    task = request.get("task", {})
    _object(task, "task", ("work", "review", "risks", "failure", "selected_tier", "prior_important_miss"))
    if task.get("work", "standard") not in WORK_CHOICES:
        raise RouteError("task.work is invalid")
    if task.get("review") not in (None, *REVIEW_CHOICES):
        raise RouteError("task.review is invalid")
    flag_sets = {
        "risks": RISK_CHOICES,
        "failure": FAILURE_CHOICES,
    }
    for name, allowed in flag_sets.items():
        flags = task.get(name, {})
        _object(flags, f"task.{name}", allowed)
        if any(not isinstance(value, bool) for value in flags.values()):
            raise RouteError(f"task.{name} values must be booleans")
    if "prior_important_miss" in task and not isinstance(task["prior_important_miss"], bool):
        raise RouteError("task.prior_important_miss must be a boolean")
    if task.get("selected_tier") is not None and task["selected_tier"] not in TIERS:
        raise RouteError("task.selected_tier must be Fast, Standard, Premium, or null")
    constraints = request.get("constraints", {})
    _object(constraints, "constraints", ("models", "efforts", "model_source"))
    for key in ("models", "efforts"):
        if key in constraints and (not isinstance(constraints[key], list) or
                                   not all(isinstance(item, str) and item for item in constraints[key])):
            raise RouteError(f"constraints.{key} must be an array of nonempty strings")
        if key == "efforts" and key in constraints and any(item not in EFFORT_ORDER for item in constraints[key]):
            raise RouteError(f"constraints.efforts must contain only: {', '.join(EFFORT_ORDER)}")
    if "model_source" in constraints:
        source = constraints["model_source"]
        if source not in ("family", "exact"):
            raise RouteError("constraints.model_source must be family or exact")
        models = constraints.get("models", [])
        if not models or any(not model.strip() for model in models):
            raise RouteError("constraints.models must contain nonblank IDs when model_source is set")
        if source == "exact" and len(models) != 1:
            raise RouteError("constraints.models must contain exactly one ID with model_source exact")
    usage = request.get("usage", {})
    fields = ("input_tokens", "cached_input_tokens", "cache_write_tokens", "output_tokens")
    _object(usage, "usage", (*fields, "cache_reuse_confirmed"))
    for key in fields:
        value = usage.get(key)
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            raise RouteError(f"usage.{key} must be a non-negative integer or null")
    if "cache_reuse_confirmed" in usage and not isinstance(usage["cache_reuse_confirmed"], bool):
        raise RouteError("usage.cache_reuse_confirmed must be a boolean")


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError(f"invalid JSON constant {value!r}")


def _load_catalog_facts(*, strict_json=False):
    try:
        catalog = json.loads(
            DATA.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_json_object if strict_json else None,
            parse_constant=_reject_json_constant if strict_json else None,
        )
    except (OSError, ValueError, RecursionError) as error:
        raise CatalogInputError(f"cannot load {DATA.name}: {error}") from None
    if not isinstance(catalog, dict) or catalog.get("schema_version") != 1:
        raise RouteError(f"{DATA.name}: unsupported schema_version")
    if not isinstance(catalog.get("sources"), dict):
        raise RouteError(f"{DATA.name}: sources metadata is missing")
    retired = catalog.get("retired_models")
    if not isinstance(retired, dict) or not isinstance(retired.get("names"), list) or not all(isinstance(name, str) for name in retired["names"]):
        raise RouteError(f"{DATA.name}: invalid retired model list")
    retired_ids = {name.casefold().replace(" ", "-") for name in retired["names"]}
    tier_data = catalog.get("tiers")
    if not isinstance(tier_data, dict) or set(tier_data) != set(TIERS):
        raise RouteError(f"{DATA.name}: tiers must contain Fast, Standard, and Premium")
    policy = catalog.get("routing_policy")
    if not isinstance(policy, dict) or any(
        not isinstance(policy.get(key), list) or
        not all(isinstance(pattern, str) and pattern for pattern in policy[key])
        for key in ("never_route", "explicit_only")
    ):
        raise RouteError(f"{DATA.name}: invalid routing_policy")
    candidates = []
    for tier in TIERS:
        rows = tier_data[tier]
        if not isinstance(rows, list) or not rows:
            raise RouteError(f"{DATA.name}: {tier} candidates must be a non-empty array")
        for row in rows:
            required = {"provider", "model", "status", "capability", "eligibility", "effort_spec"}
            if not isinstance(row, dict) or not required.issubset(row):
                raise RouteError(f"{DATA.name}: malformed {tier} candidate")
            if not all(isinstance(row[key], str) and row[key] for key in ("provider", "model", "status", "capability")):
                raise RouteError(f"{DATA.name}: invalid candidate text fields in {tier}")
            if row["model"].casefold() in retired_ids:
                raise RouteError(f"{DATA.name}: retired model {row['model']!r} is a candidate")
            eligibility, spec = row["eligibility"], row["effort_spec"]
            if not isinstance(eligibility, dict):
                raise RouteError(f"{DATA.name}: invalid eligibility metadata for {row['model']!r}")
            allowed_eligibility_fields = {
                "surface_any_of", "plan_any_of", "retired_for_most_users_on",
                "special_retention_confirmation_required", "enterprise_default_enabled",
                "enterprise_admin_enablement_required",
            }
            if set(eligibility) - allowed_eligibility_fields:
                raise RouteError(f"{DATA.name}: unknown eligibility metadata for {row['model']!r}")
            for key in ("surface_any_of", "plan_any_of"):
                if key in eligibility and (not isinstance(eligibility[key], list) or
                                           not all(isinstance(value, str) for value in eligibility[key])):
                    raise RouteError(f"{DATA.name}: invalid {key} for {row['model']!r}")
            for key in ("special_retention_confirmation_required", "enterprise_default_enabled",
                        "enterprise_admin_enablement_required"):
                if key in eligibility and not isinstance(eligibility[key], bool):
                    raise RouteError(f"{DATA.name}: invalid {key} for {row['model']!r}")
            if "retired_for_most_users_on" in eligibility:
                try:
                    date.fromisoformat(eligibility["retired_for_most_users_on"])
                except (TypeError, ValueError):
                    raise RouteError(f"{DATA.name}: invalid retirement date for {row['model']!r}") from None
            if not isinstance(spec, str) or spec.rstrip("+") not in EFFORTS or spec.count("+") > 1:
                raise RouteError(f"{DATA.name}: invalid effort_spec for {row['model']!r}")
            floor_effort = spec.rstrip("+")
            efforts = list(EFFORT_ORDER[EFFORT_ORDER.index(floor_effort):]) if spec.endswith("+") else [spec]
            candidates.append({**row, "tier": tier, "efforts": efforts,
                               "catalog_order": len(candidates)})

    raw_rates = catalog.get("rates")
    if not isinstance(raw_rates, dict) or not raw_rates:
        raise RouteError(f"{DATA.name}: rates must be a non-empty object")
    rates = {}
    for model, rows in raw_rates.items():
        if not isinstance(model, str) or not isinstance(rows, list) or not rows:
            raise RouteError(f"{DATA.name}: malformed rate rows for {model!r}")
        rates[model] = []
        for row in rows:
            required = {"condition", "input", "cached_input", "cache_write", "output"}
            if not isinstance(row, dict) or not required.issubset(row):
                raise RouteError(f"{DATA.name}: malformed price row for {model!r}")
            condition = row["condition"]
            match = re.fullmatch(r"([≤>])([0-9]+)K", condition) if isinstance(condition, str) else None
            promo = re.fullmatch(r"promotional (through|before) ([0-9]{4}-[0-9]{2}-[0-9]{2})", condition) if isinstance(condition, str) else None
            if condition != "default" and match is None and promo is None:
                raise RouteError(f"{DATA.name}: unsupported price condition {condition!r}")
            values = {key: row[key] for key in ("input", "cached_input", "cache_write", "output")}
            if any(
                value is not None and
                (type(value) not in (int, float) or not 0 <= value <= sys.float_info.max)
                for value in values.values()
            ):
                raise RouteError(f"{DATA.name}: invalid rate for {model!r}")
            expiry = promo.group(2) if promo else None
            if expiry:
                try:
                    date.fromisoformat(expiry)
                except ValueError:
                    raise RouteError(f"{DATA.name}: invalid promotion expiry for {model!r}") from None
            try:
                limit = int(match.group(2)) * 1000 if match else None
            except ValueError:
                raise RouteError(f"{DATA.name}: invalid price threshold for {model!r}") from None
            rates[model].append({"condition": condition, "limit": limit,
                                 "operator": match.group(1) if match else None, "expires": expiry,
                                 "expiry_inclusive": promo.group(1) == "through" if promo else False, **values})
    defaults = catalog.get("task_defaults")
    if not isinstance(defaults, list):
        raise RouteError(f"{DATA.name}: task_defaults must be an array")
    return candidates, rates, defaults, policy


def _matches_policy(model, patterns):
    return any(fnmatchcase(model, pattern) for pattern in patterns)


def _filter_catalog_rows(candidates, policy, requested_models, rejected=None):
    filtered = []
    for candidate in candidates:
        model = candidate["model"]
        if _matches_policy(model, policy["never_route"]):
            if rejected is not None:
                rejected.setdefault(model, []).append(("policy_excluded", candidate))
            continue
        if model not in requested_models and _matches_policy(model, policy["explicit_only"]):
            if rejected is not None:
                rejected.setdefault(model, []).append(("policy_excluded", candidate))
            continue
        filtered.append({**candidate, "catalog_order": len(filtered)})
    return filtered


def load_catalog(requested_models):
    """Return the historical filtered tuple for existing callers."""
    candidates, rates, defaults, policy = _load_catalog_facts()
    return _filter_catalog_rows(candidates, policy, requested_models), rates, defaults


def _applicable_rate(rows, input_tokens):
    if not rows:
        return None
    if input_tokens is not None:
        for row in rows:
            operator = row["operator"]
            limit = row["limit"]
            if operator == "≤" and input_tokens <= limit:
                return row
            if operator == ">" and input_tokens > limit:
                return row
    today = date.today().isoformat()
    for row in rows:
        if row["expires"] and (today < row["expires"] or row["expiry_inclusive"] and today == row["expires"]):
            return row
    return next((row for row in rows if row["condition"] == "default"), None)


def _floor(task):
    work = task.get("work", "standard")
    review = task.get("review")
    risks = task.get("risks", {})
    failure = task.get("failure", {})
    if not isinstance(risks, dict) or not isinstance(failure, dict):
        raise RouteError("task risks and failure must be objects")
    if review == "security":
        return "Premium", "security review floor"
    premium_flags = (
        "security_sensitive", "high_stakes", "unusually_difficult",
        "repeated_reasoning_failures", "user_requested_best_quality",
        "new_evidence_raises_floor", "stakes_or_ambiguity_increased",
    )
    if any(risks.get(flag) is True for flag in premium_flags) or any(
        failure.get(flag) is True for flag in (
            "repeated_reasoning_failures", "new_evidence_raises_floor",
        )
    ):
        return "Premium", "task facts require Premium"
    if review is not None:
        if review not in ("mechanical", "substantive", "security"):
            raise RouteError("task.review must be mechanical, substantive, security, or null")
        if task.get("prior_important_miss") is True or risks.get("important_review_miss") is True:
            return "Premium", "prior important review miss establishes Premium floor"
        return ("Fast", "mechanical review") if review == "mechanical" else ("Standard", "ordinary review")
    if work in ("planning", "execplan"):
        return "Standard", "planning work"
    if work in ("bounded", "exploration"):
        return "Fast", "bounded low-risk work"
    if work in ("standard", "coding"):
        return "Standard", "substantive task"
    raise RouteError("task.work must be bounded, standard, coding, exploration, planning, or execplan")


def _cost(candidate, rates, usage):
    if usage.get("input_tokens") is None or usage.get("output_tokens") is None:
        return None, ["input and output token estimates were not both supplied"]
    if any(key in usage and usage[key] is None for key in ("cached_input_tokens", "cache_write_tokens")):
        return None, ["cache token estimate is unknown"]
    cached = usage.get("cached_input_tokens") or 0
    written = usage.get("cache_write_tokens") or 0
    uncached = usage["input_tokens"]
    row = _applicable_rate(rates.get(candidate["model"], []), uncached + cached + written)
    if row is None:
        return None, ["no applicable bundled price row; a promotion may have expired"]
    if not usage.get("cache_reuse_confirmed", False):
        uncached += cached
        cached = 0
    total = 0.0
    for amount, field in ((uncached, "input"), (cached, "cached_input"),
                          (written, "cache_write"), (usage["output_tokens"], "output")):
        if amount and row[field] is None:
            return None, [f"{field} rate is not listed"]
        total += amount * (row[field] or 0) / 1_000_000
    return round(total, 10), []


def _default_pairs(defaults, name):
    matching = [item for item in defaults if isinstance(item, dict) and item.get("name") == name]
    if len(matching) != 1 or not isinstance(matching[0].get("alternatives"), list):
        raise RouteError(f"{DATA.name}: exactly one valid {name} default is required")
    pairs = [matching[0].get("starting"), *matching[0]["alternatives"]]
    if any(not isinstance(pair, dict) or set(pair) != {"model", "effort"} or
           not isinstance(pair["model"], str) or pair["effort"] not in EFFORT_ORDER for pair in pairs):
        raise RouteError(f"{DATA.name}: invalid {name} configuration")
    return [(pair["model"], pair["effort"]) for pair in pairs]


def validate_catalog() -> list[str]:
    """Report preference drift without changing request-time catalog filtering."""
    try:
        candidates, _, defaults, policy = _load_catalog_facts(strict_json=True)
    except CatalogInputError:
        raise
    except RouteError as error:
        return [str(error)]
    errors = []
    known_models = {row["model"] for row in candidates}
    positions = {tier: {} for tier in TIERS}
    for row in candidates:
        tier, model = row["tier"], row["model"]
        if model in positions[tier]:
            errors.append(f"{tier} tier: duplicate model {model!r}")
        positions[tier].setdefault(model, row["catalog_order"])

    eligible = _filter_catalog_rows(candidates, policy, ())
    eligible_models = {row["model"] for row in eligible}
    for name in ("Planning", "Bounded work", "Budget review", "General work",
                 "Demanding review", "Demanding autonomous work"):
        try:
            pairs = _default_pairs(defaults, name)
        except RouteError as error:
            errors.append(str(error))
            continue
        default = next(item for item in defaults if isinstance(item, dict) and item.get("name") == name)
        tier = default.get("tier")
        if tier not in TIERS:
            errors.append(f"{DATA.name}: invalid tier for {name} default")
            continue
        supported = {
            (row["model"], effort)
            for row in eligible if TIER_RANK[row["tier"]] >= TIER_RANK[tier]
            for effort in row["efforts"]
        }
        seen = set()
        for model, effort in pairs:
            if model in seen:
                errors.append(f"{name} default: duplicate preference for {model!r}")
            seen.add(model)
            if model not in known_models:
                errors.append(f"{name} default: unknown model {model!r}")
            elif model not in eligible_models:
                errors.append(f"{name} default: {model!r} excluded by routing policy")
            elif (model, effort) not in supported:
                errors.append(
                    f"{name} default: {model!r} does not support {effort} at {tier} or higher"
                )
        for row_tier, order in positions.items():
            shared = [model for model in dict.fromkeys(model for model, _ in pairs) if model in order]
            if shared != sorted(shared, key=order.__getitem__):
                errors.append(f"{name} default: preference order disagrees with {row_tier} tier: "
                              + ", ".join(shared))
    return errors


def _rank_candidates(selected, rates, preferences, prefer_defaults):
    order = {model: index for index, (model, _) in enumerate(preferences)}
    def baseline(item):
        row = _applicable_rate(rates.get(item["model"], []), 0)
        if row is None or row["input"] is None or row["output"] is None:
            return float("inf")
        return row["input"] + row["output"]

    selected.sort(key=lambda item: (
        item["estimated_cost_usd"] is None,
        item["estimated_cost_usd"] if item["estimated_cost_usd"] is not None else baseline(item),
        order.get(item["model"], len(order)), bool(item["eligibility"]), item["catalog_order"], item["effort"],
    ))
    if not prefer_defaults:
        family = re.fullmatch(r"(.*?)(\d+(?:\.\d+)?)(.*)", selected[0]["model"])
        if family:
            def comparable(item):
                match = re.fullmatch(r"(.*?)(\d+(?:\.\d+)?)(.*)", item["model"])
                return (match and (match.group(1), match.group(3)) == (family.group(1), family.group(3))
                        and item["estimated_cost_usd"] == selected[0]["estimated_cost_usd"]
                        and (item["estimated_cost_usd"] is not None or baseline(item) == baseline(selected[0])))
            peers = [item for item in selected if comparable(item)]
            newest = max(peers, key=lambda item: tuple(int(part) for part in
                         re.fullmatch(r"(.*?)(\d+(?:\.\d+)?)(.*)", item["model"]).group(2).split(".")))
            selected.remove(newest)
            selected.insert(0, newest)
    else:
        efforts = dict(preferences)
        selected.sort(key=lambda item: (
            order.get(item["model"], len(order)),
            item["effort"] != efforts.get(item["model"]),
        ))


def _format_diagnostics(requested_models, catalog_models, policy_rejections,
                        candidate_rejections, policy):
    def format_item(model, records):
        codes = []
        row_tiers = set()
        row_efforts = set()
        for code, row in records:
            if code not in codes:
                codes.append(code)
            if row is not None:
                row_tiers.add(row["tier"])
                if code != "below_minimum":
                    row_efforts.update(row["efforts"])
        return {"model": model, "codes": codes,
                "tiers": [tier for tier in TIERS if tier in row_tiers],
                "efforts": [effort for effort in EFFORT_ORDER if effort in row_efforts]}

    if requested_models:
        results = []
        seen = set()
        for model in requested_models:
            if model in seen:
                continue
            seen.add(model)
            if _matches_policy(model, policy["never_route"]):
                results.append(format_item(
                    model, policy_rejections.get(model) or [("policy_excluded", None)]))
            elif model not in catalog_models:
                results.append(format_item(model, [("not_in_catalog", None)]))
            else:
                records = policy_rejections.get(model) or candidate_rejections.get(model, [])
                if not records:
                    records = [("not_in_catalog", None)]
                results.append(format_item(model, records))
        return results

    if requested_models is not None and not requested_models:
        return [format_item(None, [("not_in_catalog", None)])]

    all_policy_rows = [record for rows in policy_rejections.values() for record in rows]
    if not catalog_models:
        code = "policy_excluded" if all_policy_rows else "not_in_catalog"
        return [format_item(None, all_policy_rows or [(code, None)])]
    if policy_rejections and not candidate_rejections:
        evidence = all_policy_rows
        return [format_item(None, evidence)]

    stage_rank = {"below_minimum": 0, "effort_mismatch": 1, "outside_planning_pool": 2}
    records = [record for rows in candidate_rejections.values() for record in rows]
    if not records:
        # An explicitly empty model allowlist has no candidate row to explain.
        return [format_item(None, [("not_in_catalog", None)])]
    decisive = max(records, key=lambda record: stage_rank[record[0]])[0]
    evidence = [record for record in records if record[0] == decisive]
    return [format_item(None, evidence)]


def route(request):
    _validate_request(request)
    task = request.get("task", {})
    constraints = request.get("constraints", {})
    usage = request.get("usage", {})
    floor, reason = _floor(task)
    start = max((floor, task.get("selected_tier") or floor), key=TIER_RANK.get)
    failure = task.get("failure", {})
    if ((task.get("prior_important_miss") is True and task.get("review") is None) or
            failure.get("reasoning_gap") is True or failure.get("repeated_constraints_missed") is True or
            failure.get("context_does_not_fit") is True):
        floor = TIERS[min(TIER_RANK[start] + 1, len(TIERS) - 1)]
        start = max((floor, start), key=TIER_RANK.get)
        reason += "; one-tier escalation for a diagnosed capability gap"
    work = task.get("work", "standard")
    effort_required = (work in ("planning", "execplan") or
                       task.get("review") in ("substantive", "security") or
                       "efforts" in constraints)
    effort_policy = "explicit" if effort_required else "host_default"
    all_candidates, rates, defaults, policy = _load_catalog_facts()
    model_source = constraints.get("model_source")
    requested_models = constraints.get("models")
    exact = model_source == "exact"
    policy_rejections = {}
    policy_models = [] if model_source == "family" else requested_models or []
    candidates = _filter_catalog_rows(all_candidates, policy, policy_models,
                                     policy_rejections)
    planning = work in ("planning", "execplan")
    eligible = []
    candidate_rejections = {}
    for candidate in candidates:
        if requested_models is not None and candidate["model"] not in requested_models:
            continue
        if not exact and TIER_RANK[candidate["tier"]] < TIER_RANK[start]:
            candidate_rejections.setdefault(candidate["model"], []).append(("below_minimum", candidate))
            continue
        matching_efforts = [effort for effort in candidate["efforts"]
                            if "efforts" not in constraints or effort in constraints["efforts"]]
        if not matching_efforts:
            candidate_rejections.setdefault(candidate["model"], []).append(("effort_mismatch", candidate))
            continue
        for effort in matching_efforts:
            item = {**candidate, "effort": effort}
            item["estimated_cost_usd"], item["cost_unknowns"] = _cost(item, rates, usage)
            eligible.append(item)
    if planning and (requested_models is None or model_source == "family"):
        models = {model for model, _ in _default_pairs(defaults, "Planning")}
        in_pool = []
        recorded = set()
        for item in eligible:
            if item["model"] in models:
                in_pool.append(item)
            elif item["catalog_order"] not in recorded:
                candidate_rejections.setdefault(item["model"], []).append(("outside_planning_pool", item))
                recorded.add(item["catalog_order"])
        eligible = in_pool
    eligible_tiers = {item["tier"] for item in eligible}
    tier = next((name for name in TIERS[TIER_RANK[start]:] if name in eligible_tiers), None)
    if tier is None and exact and eligible_tiers:
        tier = max(eligible_tiers, key=TIER_RANK.get)
        reason += f"; exact model choice overrides the {start} minimum and routes at {tier}"
    if tier is None:
        diagnostics = _format_diagnostics(
            constraints.get("models"), {candidate["model"] for candidate in all_candidates},
            policy_rejections, candidate_rejections, policy)
        return {"route_available": False, "availability_verified": False, "floor": floor,
                "tier": None, "model": None, "reasoning_effort": None,
                "effort_policy": effort_policy, "capability_at_host_default_verified": False,
                "reason": reason + "; no catalog configuration meets the floor and constraints",
                "fallback": "none", "estimated_cost_usd": None, "cost_minimum_verified": False,
                "diagnostics": {"effective_minimum": start, "rejections": diagnostics}}
    selected = [item for item in eligible if item["tier"] == tier]
    if planning:
        name = "Planning"
    elif tier == "Fast":
        name = "Bounded work"
    elif task.get("review"):
        name = "Budget review" if tier == "Standard" else "Demanding review"
    else:
        name = "General work" if tier == "Standard" else "Demanding autonomous work"
    preferences = _default_pairs(defaults, name)
    prefer_defaults = "models" not in constraints or not all(
        usage.get(key) is not None for key in ("input_tokens", "output_tokens")
    )
    _rank_candidates(selected, rates, preferences, prefer_defaults)
    chosen = selected[0]
    alternative = next((item for item in selected[1:]
                        if effort_policy == "explicit" or item["model"] != chosen["model"]), None)
    reason += "; provisional catalog fit; live availability is not verified"
    if prefer_defaults and chosen["model"] in dict(preferences):
        reason += f"; {name} catalog order is preferred"
    reason += "; GitHub Copilot token estimates exclude retries, verification, and other overhead"
    if chosen["estimated_cost_usd"] is None:
        reason += "; token estimates or applicable rates are incomplete; price comparisons use equal uncached input and output unit rates at ordinary context"
    if TIER_RANK[tier] > TIER_RANK[floor]:
        reason += f"; selected {tier} from requested tier {start}; task floor remains {floor}"
    fallback = ({"model": alternative["model"],
                 "reasoning_effort": alternative["effort"] if effort_required else None,
                 "effort_policy": effort_policy,
                 "capability_at_host_default_verified": False} if alternative else "none")
    return {"route_available": True, "availability_verified": False, "floor": floor, "tier": tier,
            "model": chosen["model"], "reasoning_effort": chosen["effort"] if effort_required else None,
            "effort_policy": effort_policy, "capability_at_host_default_verified": False, "reason": reason,
            "escalation_trigger": "verification reveals a reasoning gap",
            "fallback": fallback,
            "catalog_restrictions": chosen["eligibility"],
            "fallback_restrictions": alternative["eligibility"] if alternative else {},
            "estimated_cost_usd": chosen["estimated_cost_usd"], "cost_minimum_verified": False,
            }


def main():
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Select a model and effort policy from task facts, constraints, and optional token estimates.",
        epilog=(
            "JSON fields and defaults:\n"
            "  task.work: standard; task.review and task.selected_tier: unset.\n"
            "  task.risks and task.failure: all supported flags default false.\n"
            "  task.prior_important_miss: false. Model/effort constraints are unrestricted\n"
            "  when omitted. Planning uses its catalog pool by default. Model lists tagged\n"
            "  model_source=family retain normal policy. model_source=exact requires one ID and\n"
            "  overrides the tier minimum for that ID while retaining effort constraints.\n"
            "  Legacy untagged lists retain their existing Planning-pool override.\n"
            "  Gemini Argon, Hydrogen and Carbon are excluded. Claude Fable and GPT Astra\n"
            "  require their exact model ID in the user model constraints.\n"
            "  Missing input/output token counts make cost unknown. Omitted cache token\n"
            "  counts are zero; cache reuse confirmation defaults false.\n"
            "\n"
            "Choice meanings:\n"
            "  work: bounded (narrow), standard (ordinary), coding (substantive code),\n"
            "  exploration (bounded, low-risk exploration), planning, execplan, review\n"
            "  (supply --review with it).\n"
            "  review: mechanical (non-semantic changes, straightforward verification),\n"
            "  substantive (judgment), security (security).\n"
            "  risks: security_sensitive (security), high_stakes (serious consequences),\n"
            "  unusually_difficult (hard task), repeated_reasoning_failures (recurring),\n"
            "  user_requested_best_quality (explicit request), new_evidence_raises_floor\n"
            "  (new facts), stakes_or_ambiguity_increased (higher uncertainty),\n"
            "  important_review_miss (prior review error).\n"
            "  failures: reasoning_gap (reasoning failed), repeated_constraints_missed\n"
            "  (constraints missed again), repeated_reasoning_failures (recurring),\n"
            "  new_evidence_raises_floor (new facts), context_does_not_fit (only when no\n"
            "  suitable same-tier configuration fits).\n"
            "  efforts: low, medium, high, xhigh, max, ultra; each step raises effort.\n"
            "  Token counts are non-negative integers: input-tokens is uncached input;\n"
            "  cached-input-tokens and cache-write-tokens are separate cache amounts.\n"
            "  The rate threshold uses their sum. Output tokens are separate.\n"
            "\n"
            "Input and precedence:\n"
            "  With no flags or --input, read one JSON request from stdin. --input FILE\n"
            "  reads a file; --input - explicitly combines stdin JSON with flags. Flags\n"
            "  alone use an empty request and do not read stdin. Supplied flags override\n"
            "  only their JSON fields. Each --risk/--no-risk or --failure/--no-failure\n"
            "  occurrence sets that value; the last occurrence wins. Repeated --model/--effort\n"
            "  replace the JSON list. --model replaces the model source too, and\n"
            "  --model-source requires --model. JSON is validated before any override.\n"
            "\n"
            "Output and limits:\n"
            "  Success writes one JSON object to stdout (exit 0). Errors go to stderr\n"
             "  (exit 2). route_available=false is a valid result with exit 0 and\n"
             "  includes the effective minimum and rejection details; diagnostics do\n"
             "  not verify live availability or grant dispatch permission. effort_policy\n"
             "  is explicit for planning,\n"
            "  execplan, substantive/security review, or a user effort constraint; otherwise\n"
            "  it is host_default and reasoning_effort is null. The caller omits the effort\n"
            "  argument in host_default mode. Host-default capability is unverified.\n"
            "  Task defaults rank eligible models unless an allowlist and input/output\n"
            "  estimates request price comparison. Live availability is not verified, and\n"
            "  estimated cost is not a verified minimum. If token estimates or rates\n"
            "  are incomplete, price comparisons assume equal uncached input/output unit rates\n"
            "  at ordinary context. GitHub Copilot estimates exclude retries, verification,\n"
            "  and other overhead. The caller checks the returned model and\n"
            "  checks the required model control and, for explicit policy, the exact effort\n"
            "  control before dispatch.\n"
            "\n"
            "Examples:\n"
            "  python3 route.py --work bounded\n"
            "  python3 route.py --input request.json --review substantive --risk high_stakes\n"
            "  cat request.json | python3 route.py --input - --no-risk high_stakes"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--validate-catalog", action="store_true",
                        help="standalone bundled catalog check (exit 1 for preference drift)")
    parser.add_argument("-i", "--input", metavar="FILE", default=None,
                        help="JSON request file; use - to explicitly read stdin with flags")
    task = parser.add_argument_group("Task fields")
    task.add_argument("--work", choices=WORK_CHOICES,
                      help="task.work (default: standard; see choice meanings below)")
    task.add_argument("--review", choices=REVIEW_CHOICES,
                      help="task.review; omit for no review")
    task.add_argument("--selected-tier", choices=TIERS,
                      help="task.selected_tier minimum tier (Fast, Standard, Premium)")
    task.add_argument("--risk", dest="risk_flags", action=_StoreNamedFlag, value=True,
                      choices=RISK_CHOICES, metavar="NAME",
                      help="set task.risks.NAME true; repeatable")
    task.add_argument("--no-risk", dest="risk_flags", action=_StoreNamedFlag, value=False,
                      choices=RISK_CHOICES, metavar="NAME",
                      help="set task.risks.NAME false; repeatable")
    task.add_argument("--failure", dest="failure_flags", action=_StoreNamedFlag, value=True,
                      choices=FAILURE_CHOICES, metavar="NAME",
                      help="set task.failure.NAME true; repeatable")
    task.add_argument("--no-failure", dest="failure_flags", action=_StoreNamedFlag, value=False,
                      choices=FAILURE_CHOICES, metavar="NAME",
                      help="set task.failure.NAME false; repeatable")
    for flag, value in (("--prior-important-miss", True), ("--no-prior-important-miss", False)):
        task.add_argument(flag, dest="prior_important_miss", action="store_const", const=value,
                          default=None, help=f"set task.prior_important_miss {str(value).lower()}")

    constraints = parser.add_argument_group("Constraints")
    constraints.add_argument("--model", action="append", metavar="ID",
                             help="add ID to constraints.models; repeatable and replaces JSON list")
    constraints.add_argument("--model-source", choices=("family", "exact"),
                             help="source of IDs supplied with --model")
    constraints.add_argument("--effort", action="append", choices=EFFORT_ORDER, metavar="LEVEL",
                             help="add LEVEL to constraints.efforts; repeatable and replaces JSON list (see meanings below)")

    usage = parser.add_argument_group("Token usage")
    for option, field in (("--input-tokens", "input_tokens"),
                          ("--cached-input-tokens", "cached_input_tokens"),
                          ("--cache-write-tokens", "cache_write_tokens"),
                          ("--output-tokens", "output_tokens")):
        usage.add_argument(option, dest=field, type=_nonnegative_int, metavar="COUNT",
                           help=f"usage.{field}; non-negative integer (see token semantics below)")
    cache_group = usage.add_mutually_exclusive_group()
    cache_group.add_argument("--cache-reuse-confirmed", dest="cache_reuse_confirmed",
                             action="store_const", const=True, default=None,
                             help="set usage.cache_reuse_confirmed true")
    cache_group.add_argument("--no-cache-reuse-confirmed", dest="cache_reuse_confirmed",
                             action="store_const", const=False,
                             help="set usage.cache_reuse_confirmed false")
    args = parser.parse_args()
    options = vars(args).copy()
    options.pop("input")
    options.pop("validate_catalog")
    has_flags = any(value is not None for value in options.values())
    if args.validate_catalog:
        if args.input is not None or has_flags:
            parser.error("--validate-catalog must be used as a standalone command")
        try:
            errors = validate_catalog()
        except CatalogInputError as error:
            print(f"route: {error}", file=sys.stderr)
            return 2
        print(json.dumps({"valid": not errors, "errors": errors}, sort_keys=True))
        return int(bool(errors))
    if ((args.input is None and not has_flags) or args.input == "-") and sys.stdin.isatty():
        print("route: no JSON on stdin; use --input FILE or pipe a JSON request", file=sys.stderr)
        return 2
    try:
        if args.input == "-" or (args.input is None and not has_flags):
            request = json.load(sys.stdin)
        elif args.input is None:
            request = {}
        else:
            try:
                with open(args.input, encoding="utf-8") as request_file:
                    request = json.load(request_file)
            except OSError as error:
                raise RouteError(f"cannot read {args.input!r}: {error.strerror or error}") from None
        _validate_request(request)
        _apply_flags(request, args)
        print(json.dumps(route(request), sort_keys=True))
        return 0
    except (json.JSONDecodeError, RouteError, OSError, KeyError, ValueError) as error:
        label = "invalid JSON" if isinstance(error, json.JSONDecodeError) else str(error)
        print(f"route: {label}", file=sys.stderr)
        return 2


def _nonnegative_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a non-negative integer") from None
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def _apply_flags(request, args):
    task_flags = {
        "work": args.work,
        "review": args.review,
        "selected_tier": args.selected_tier,
        "prior_important_miss": args.prior_important_miss,
    }
    has_task_flags = (any(value is not None for value in task_flags.values()) or
                      args.risk_flags or args.failure_flags)
    task = request.setdefault("task", {}) if has_task_flags else None
    if task is not None:
        for key, value in task_flags.items():
            if value is not None:
                task[key] = value
        for key, flags in (("risks", args.risk_flags), ("failure", args.failure_flags)):
            if flags:
                task.setdefault(key, {}).update(flags)
    if args.model_source is not None and args.model is None:
        raise RouteError("--model-source requires --model")
    if args.model is not None:
        constraints = request.setdefault("constraints", {})
        constraints["models"] = args.model
        if args.model_source is None:
            constraints.pop("model_source", None)
        else:
            constraints["model_source"] = args.model_source
    if args.effort is not None:
        request.setdefault("constraints", {})["efforts"] = args.effort
    usage_fields = {"input_tokens": args.input_tokens, "cached_input_tokens": args.cached_input_tokens,
                    "cache_write_tokens": args.cache_write_tokens, "output_tokens": args.output_tokens,
                    "cache_reuse_confirmed": args.cache_reuse_confirmed}
    if any(value is not None for value in usage_fields.values()):
        usage = request.setdefault("usage", {})
        for key, value in usage_fields.items():
            if value is not None:
                usage[key] = value


if __name__ == "__main__":
    raise SystemExit(main())
