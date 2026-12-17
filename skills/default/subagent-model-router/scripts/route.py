#!/usr/bin/env python3
"""Apply subagent-model-router policy to one JSON request."""

from __future__ import annotations

import json
import argparse
from datetime import date
from fnmatch import fnmatchcase
import math
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reference" / "catalog.json"
CATEGORIES = ("Simple", "Normal", "Hard", "Premium")
AUTOMATIC_CATEGORIES = CATEGORIES[:-1]
TIER_ALIASES = {"Fast": "Simple", "Standard": "Normal", "Premium": "Premium"}
DIMENSIONS = {
    "judgment": ("mechanical", "conventional", "novel"),
    "reasoning": ("direct", "bounded", "complex"),
    "uncertainty": ("explicit", "known", "ambiguous"),
    "consequences": ("low", "ordinary", "high"),
}
POLICIES = ("automatic", "explicit_only", "prohibited")
FAMILY_POLICIES = {
    "gemini-*-argon*": "prohibited",
    "gemini-*-hydrogen*": "prohibited",
    "gemini-*-carbon*": "prohibited",
    "claude-fable-*": "explicit_only",
    "gpt-*-astra*": "explicit_only",
}
RATE_FIELDS = ("input", "cached_input", "cache_write", "output")
ELIGIBILITY_LISTS = ("plan_any_of", "surface_any_of", "retirement_exception_plans")
ELIGIBILITY_FLAGS = (
    "special_retention_confirmation_required", "enterprise_default_enabled",
    "enterprise_admin_enablement_required",
)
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
    "model_unavailable", "unsupported_effort", "environment_error",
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
    _object(task, "task", ("work", "review", "risks", "failure", "selected_tier", "prior_important_miss",
                           "dimensions", "selected_category", "exact_category", "premium_authorized",
                           "previous_category", "failed_model", "failed_effort"))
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
    for key in ("prior_important_miss", "exact_category", "premium_authorized"):
        if key in task and not isinstance(task[key], bool):
            raise RouteError(f"task.{key} must be a boolean")
    for key in ("selected_category", "previous_category"):
        if task.get(key) not in (None, *CATEGORIES):
            raise RouteError(f"task.{key} must be a category or null")
    if "dimensions" in task:
        dimensions = task["dimensions"]
        _object(dimensions, "task.dimensions", DIMENSIONS)
        for key, choices in DIMENSIONS.items():
            if dimensions.get(key) not in choices:
                raise RouteError(f"task.dimensions.{key} must be one of {', '.join(choices)}")
    if "failed_model" in task and not _nonblank(task["failed_model"]):
        raise RouteError("task.failed_model must be a nonblank model ID")
    if task.get("failed_effort") not in (None, *EFFORT_ORDER):
        raise RouteError("task.failed_effort must be an explicit effort or null")
    failure = task.get("failure", {})
    if (failure.get("model_unavailable") or failure.get("unsupported_effort")) and "failed_model" not in task:
        raise RouteError("task.failed_model is required for a model or effort failure")
    if task.get("selected_tier") is not None and task["selected_tier"] not in tuple(TIER_ALIASES):
        raise RouteError("task.selected_tier must be Fast, Standard, Premium, or null")
    selected = task.get("selected_category")
    alias = TIER_ALIASES.get(task.get("selected_tier"))
    if selected and alias and selected != alias:
        raise RouteError("task.selected_category conflicts with deprecated task.selected_tier")
    if task.get("exact_category") and not selected and not alias:
        raise RouteError("task.exact_category requires a selected category")
    constraints = request.get("constraints", {})
    _object(constraints, "constraints", ("models", "efforts", "model_source", "plan",
                                         "surface", "admin_enabled", "special_retention_confirmed"))
    for key in ("plan", "surface"):
        if key in constraints and not _nonblank(constraints[key]):
            raise RouteError(f"constraints.{key} must be a nonblank string")
    for key in ("admin_enabled", "special_retention_confirmed"):
        if key in constraints and not isinstance(constraints[key], bool):
            raise RouteError(f"constraints.{key} must be a boolean")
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


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON number {value}")
    return number


def _json(raw):
    return json.loads(raw, object_pairs_hook=_unique_json_object,
                      parse_constant=_reject_json_constant, parse_float=_finite_float)


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def _iso(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def _rate_condition(condition):
    if condition == "default":
        return ("default", None)
    if isinstance(condition, str):
        threshold = re.fullmatch(r"(≤|>)([1-9][0-9]{0,8})K", condition)
        if threshold:
            return (threshold[1], int(threshold[2]) * 1000)
        promo = re.fullmatch(r"promotional (through|before) (\d{4}-\d{2}-\d{2})", condition)
        if promo and _iso(promo[2]):
            return (promo[1], promo[2])
    return (None, None)


def _issue(issues, code, path, message, severity="error"):
    issues.append({"severity": severity, "code": code, "path": path, "message": message})


def _require_object(container, key, path, issues):
    value = container.get(key)
    if not isinstance(value, dict):
        _issue(issues, "expected_object", path, "Expected an object.")
        return {}
    return value


def _check_eligibility(value, path, issues):
    if not isinstance(value, dict):
        _issue(issues, "invalid_eligibility", path, "Expected an eligibility object.")
        return
    for key, item in value.items():
        if key in ELIGIBILITY_LISTS:
            valid = isinstance(item, list) and bool(item) and all(map(_nonblank, item))
            if key == "retirement_exception_plans":
                valid = valid and _iso(value.get("retired_for_most_users_on"))
        elif key in ELIGIBILITY_FLAGS:
            valid = isinstance(item, bool)
        elif key == "retired_for_most_users_on":
            valid = _iso(item)
        elif key == "special_conditions":
            valid = _nonblank(item)
        else:
            valid = False
        if not valid:
            _issue(issues, "invalid_eligibility", f"{path}.{key}", "Invalid eligibility condition.")


def _validate_rates(rows, path, today, issues):
    if not isinstance(rows, list):
        _issue(issues, "invalid_rates", path, "Expected an array of price rows.")
        return
    seen = set()
    for index, row in enumerate(rows):
        item_path = f"{path}.{index}"
        if not isinstance(row, dict):
            _issue(issues, "invalid_rate", item_path, "Expected a price row object.")
            continue
        operator, value = _rate_condition(row.get("condition"))
        if operator is None or operator in seen:
            _issue(issues, "invalid_rate_condition", item_path, "Unknown or overlapping price condition.")
        seen.add(operator)
        if operator in ("through", "before") and not _promotion_active(operator, value, today):
            _issue(issues, "expired_promotion", item_path, "This promotional rate has expired.", "warning")
        if any(field not in row or (row[field] is not None and
               (type(row[field]) not in (int, float) or not 0 <= row[field] <= sys.float_info.max))
               for field in RATE_FIELDS):
            _issue(issues, "invalid_rate", item_path, "Each price must be a nonnegative number or null.")
    thresholds = {operator: value for row in rows if isinstance(row, dict)
                  for operator, value in [_rate_condition(row.get("condition"))] if operator in ("≤", ">")}
    if len(thresholds) == 2 and thresholds["≤"] != thresholds[">"]:
        _issue(issues, "invalid_rate_threshold", path, "Both threshold rows must share the same limit.")


def _policy(catalog, model_id, model):
    policies = [model.get("routing_policy", "automatic")]
    policies.extend(policy for pattern, policy in catalog["family_policies"].items()
                    if fnmatchcase(model_id.casefold(), pattern.casefold()))
    return max(policies, key=POLICIES.index)


def _validate_models(models, retired, sources, today, issues):
    for model_id, model in models.items():
        path = f"models.{model_id}"
        if not _nonblank(model_id) or not isinstance(model, dict):
            _issue(issues, "invalid_model", path, "Expected a nonempty model ID and record.")
            continue
        if _retired(retired, model_id):
            _issue(issues, "active_retired_overlap", path, "An active ID also appears in retirement history.")
        for key in ("display_name", "provider", "family", "availability"):
            if not _nonblank(model.get(key)):
                _issue(issues, "missing_identity", f"{path}.{key}", "Expected a nonempty string.")
        if model.get("routing_policy") not in POLICIES:
            _issue(issues, "invalid_policy", f"{path}.routing_policy", "Unknown model routing policy.")
        _check_eligibility(model.get("eligibility"), f"{path}.eligibility", issues)
        efforts = model.get("efforts")
        if not isinstance(efforts, list) or any(effort not in (*EFFORT_ORDER, "host_default") for effort in efforts):
            _issue(issues, "invalid_efforts", f"{path}.efforts", "Expected an array of supported efforts.")
            efforts = []
        elif len(set(efforts)) != len(efforts):
            _issue(issues, "duplicate_effort", f"{path}.efforts", "An effort appears more than once.")
        overrides = _require_object(model, "effort_eligibility", f"{path}.effort_eligibility", issues)
        for effort, conditions in overrides.items():
            if effort not in efforts:
                _issue(issues, "unknown_effort", f"{path}.effort_eligibility.{effort}", "Effort is not supported.")
            _check_eligibility(conditions, f"{path}.effort_eligibility.{effort}", issues)
        evidence = _require_object(model, "effort_evidence", f"{path}.effort_evidence", issues)
        for effort in efforts:
            source = evidence.get(effort)
            if not isinstance(source, str) or source not in sources:
                _issue(issues, "missing_effort_evidence", f"{path}.effort_evidence.{effort}", "Expected a known source.")
        verification = _require_object(model, "verification", f"{path}.verification", issues)
        for key, when in verification.items():
            if key not in sources or not _iso(when):
                _issue(issues, "invalid_verification", f"{path}.verification.{key}", "Expected a source and verification date.")
        _validate_rates(model.get("rates"), f"{path}.rates", today, issues)


def _validate_categories(categories, models, issues):
    if set(categories) != set(CATEGORIES):
        _issue(issues, "invalid_categories", "categories", "Expected Simple, Normal, Hard and Premium.")
    for name, category in categories.items():
        path = f"categories.{name}"
        if not isinstance(category, dict):
            _issue(issues, "invalid_category", path, "Expected a category object.")
            continue
        default = category.get("default_effort")
        if default not in (*EFFORT_ORDER, "host_default"):
            _issue(issues, "invalid_default_effort", f"{path}.default_effort", "Unknown effort.")
        chips = category.get("models")
        if not isinstance(chips, list):
            _issue(issues, "invalid_chips", f"{path}.models", "Expected an ordered array of model chips.")
            continue
        seen = set()
        for index, chip in enumerate(chips):
            chip_path = f"{path}.models.{index}"
            if not isinstance(chip, dict) or set(chip) - {"id", "effort"} or not _nonblank(chip.get("id")):
                _issue(issues, "invalid_chip", chip_path, "Expected a model ID and optional effort override.")
                continue
            model_id = chip["id"]
            if model_id in seen:
                _issue(issues, "duplicate_membership", chip_path, "The model already appears in this category.")
            seen.add(model_id)
            model = models.get(model_id)
            if not isinstance(model, dict):
                _issue(issues, "unknown_model", chip_path, "The model ID is absent from the active catalog.")
                continue
            if model.get("availability") == "unknown":
                _issue(issues, "unverified_catalog_availability", chip_path, "Catalog availability needs evidence.")
            effort = chip.get("effort", default)
            supported = model.get("efforts")
            if not isinstance(supported, list) or effort not in supported:
                _issue(issues, "unsupported_effort", chip_path, "The chip's effective effort lacks support.")


def _retired(retired, model_id):
    normalized = model_id.casefold().replace(" ", "-")
    return any(key.casefold().replace(" ", "-") == normalized for key in retired)


def parse_catalog(raw: bytes, today: date) -> tuple[dict, list[dict]]:
    """Parse a catalog into its source representation and collect semantic issues."""
    try:
        catalog = _json(raw.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise CatalogInputError(f"cannot parse catalog.json: {error}") from None
    issues = []
    if not isinstance(catalog, dict) or type(catalog.get("schema_version")) is not int or catalog["schema_version"] != 2:
        _issue(issues, "unsupported_schema", "schema_version", "Expected a version 2 catalog object.")
        return catalog if isinstance(catalog, dict) else {}, issues
    sources = _require_object(catalog, "sources", "sources", issues)
    for key, source in sources.items():
        if not isinstance(source, dict) or not _iso(source.get("snapshot")) or not _nonblank(source.get("url")):
            _issue(issues, "invalid_source", f"sources.{key}", "Expected a source URL and snapshot date.")
    if catalog.get("pricing_units") != {"currency": "USD", "unit_tokens": 1_000_000}:
        _issue(issues, "invalid_pricing_units", "pricing_units", "Expected USD per million tokens.")
    credits = catalog.get("credits")
    if not isinstance(credits, dict) or not _nonblank(credits.get("unit")) or (
            type(credits.get("usd_per_credit")) not in (int, float) or credits["usd_per_credit"] <= 0):
        _issue(issues, "invalid_credits", "credits", "Expected a positive USD conversion.")
    policies = _require_object(catalog, "family_policies", "family_policies", issues)
    for pattern, policy in policies.items():
        if not _nonblank(pattern) or policy not in POLICIES:
            _issue(issues, "invalid_family_policy", f"family_policies.{pattern}", "Expected a pattern and routing policy.")
    for pattern, policy in FAMILY_POLICIES.items():
        if policies.get(pattern) != policy:
            _issue(issues, "missing_family_restriction", f"family_policies.{pattern}", "Required family restriction changed.")
    retired = _require_object(catalog, "retired_models", "retired_models", issues)
    for model_id, record in retired.items():
        path = f"retired_models.{model_id}"
        if not _nonblank(model_id) or not isinstance(record, dict) or not _nonblank(record.get("display_name")):
            _issue(issues, "invalid_retirement", path, "Expected a retired identity and display name.")
            continue
        if "retired_on" in record and not _iso(record["retired_on"]):
            _issue(issues, "invalid_retirement_date", path, "Expected an ISO retirement date.")
        if "rates" in record:
            _validate_rates(record["rates"], f"{path}.rates", today, issues)
    models = _require_object(catalog, "models", "models", issues)
    categories = _require_object(catalog, "categories", "categories", issues)
    _validate_models(models, retired, sources, today, issues)
    _validate_categories(categories, models, issues)
    return catalog, issues


def _invalid(issues):
    return any(issue["severity"] == "error" for issue in issues)


def _read_catalog(today):
    try:
        raw = DATA.read_bytes()
    except OSError as error:
        raise CatalogInputError(f"cannot read {DATA}: {error}") from None
    return parse_catalog(raw, today)


def _valid_catalog(today):
    catalog, issues = _read_catalog(today)
    if _invalid(issues):
        errors = [f"{issue['path']}: {issue['message']}" for issue in issues if issue["severity"] == "error"]
        raise RouteError("; ".join(errors))
    return catalog


def validate_catalog() -> list[str]:
    _, issues = _read_catalog(date.today())
    return [f"{issue['path']}: {issue['message']}" for issue in issues if issue["severity"] == "error"]


def _promotion_active(operator, deadline, today):
    return today.isoformat() < deadline or (operator == "through" and today.isoformat() == deadline)


def _applicable_rate(rows, input_tokens, today):
    candidates = {}
    for row in rows:
        operator, value = _rate_condition(row["condition"])
        if operator in ("through", "before") and _promotion_active(operator, value, today):
            candidates["promotion"] = row
        if input_tokens is not None and (
                operator == "≤" and input_tokens <= value or operator == ">" and input_tokens > value):
            candidates["threshold"] = row
        if operator == "default":
            candidates["default"] = row
    return next((candidates[key] for key in ("threshold", "promotion", "default") if key in candidates), None)


def quote(model: dict, usage: dict, today: date) -> dict:
    """Get the applicable Copilot rate and estimate without influencing priority."""
    _validate_request({"usage": usage})
    uncached = usage.get("input_tokens")
    cached = usage.get("cached_input_tokens", 0)
    written = usage.get("cache_write_tokens", 0)
    output = usage.get("output_tokens")
    input_counts_known = all(value is not None for value in (uncached, cached, written))
    total_input = uncached + cached + written if input_counts_known else None
    row = _applicable_rate(model.get("rates", []), total_input, today)
    unknowns = []
    if uncached is None or output is None:
        unknowns.append("Input and output token estimates were not both supplied.")
    if cached is None or written is None:
        unknowns.append("A cache token estimate is unknown.")
    if row is None:
        unknowns.append("No applicable bundled price row.")
    result = {"rate": row, "estimated_cost_usd": None, "unknowns": unknowns}
    if unknowns:
        return result
    if not usage.get("cache_reuse_confirmed", False):
        uncached += cached
        cached = 0
    amounts = dict(zip(RATE_FIELDS, (uncached, cached, written, output)))
    for field, amount in amounts.items():
        if amount and row[field] is None:
            unknowns.append(f"The {field} rate is unknown.")
    if not unknowns:
        try:
            total = sum(amount * (row[field] or 0) for field, amount in amounts.items() if amount) / 1_000_000
            if not math.isfinite(total):
                raise OverflowError
            result["estimated_cost_usd"] = round(total, 10)
        except OverflowError:
            unknowns.append("Token estimate exceeds the supported price range.")
    return result


def rubric() -> dict:
    return {
        "categories": list(CATEGORIES),
        "dimensions": {name: list(values) for name, values in DIMENSIONS.items()},
        "labels": {name: name.title() for name in DIMENSIONS},
        "decision_order": ["authorized_premium", "hard_trigger", "all_simple", "normal"],
        "descriptions": {
            "Premium": "User-authorized selection of the Premium category.",
            "Hard": "A material risk or any Hard observation.",
            "Normal": "Routine work without four Simple observations.",
            "Simple": "Mechanical, direct work with explicit requirements and low consequences.",
        },
    }


def classify(task: dict) -> dict:
    """Assess the assignment using its own task facts."""
    _validate_request({"task": task})
    work = task.get("work", "standard")
    review = task.get("review")
    failure = task.get("failure", {})
    risk = (review == "security" or task.get("prior_important_miss") or
            any(task.get("risks", {}).values()) or failure.get("new_evidence_raises_floor") or
            failure.get("repeated_reasoning_failures"))
    if "dimensions" in task:
        observations = dict(task["dimensions"])
    else:
        bounded = review == "mechanical" or (review is None and work in ("bounded", "exploration"))
        level = 0 if bounded else 1
        observations = {name: values[level] for name, values in DIMENSIONS.items()}
        if review == "security" or task.get("risks", {}).get("high_stakes"):
            observations["consequences"] = "high"
        if work in ("planning", "execplan"):
            observations["reasoning"] = "complex"
    hard = [name for name, values in DIMENSIONS.items() if observations[name] == values[2]]
    if risk:
        base, reason = "Hard", "Task facts identify material risk or a repeated failure."
    elif hard:
        base, reason = "Hard", f"Hard observations: {', '.join(hard)}."
    elif all(observations[name] == values[0] for name, values in DIMENSIONS.items()):
        base, reason = "Simple", "All four observations support Simple."
    else:
        base, reason = "Normal", "The assignment needs routine judgment or reasoning."
    selected = _selected(task)
    minimum = base
    if selected == "Premium" and task.get("premium_authorized"):
        minimum = "Premium"
    elif selected in AUTOMATIC_CATEGORIES:
        minimum = max(base, selected, key=CATEGORIES.index)
    return {"observations": observations, "base_category": base, "minimum": minimum, "reason": reason}


def _selected(task):
    return task.get("selected_category") or TIER_ALIASES.get(task.get("selected_tier"))


def _restrictions(model, effort):
    base = model["eligibility"]
    override = model["effort_eligibility"].get(effort, {})
    restrictions = {**base, **override}
    for key in ("plan_any_of", "surface_any_of"):
        if key in base and key in override:
            restrictions[key] = [item for item in base[key] if item in override[key]]
    for key in ELIGIBILITY_FLAGS:
        if key in base and key in override:
            values = (base[key], override[key])
            restrictions[key] = all(values) if key == "enterprise_default_enabled" else any(values)
    if "special_conditions" in base and "special_conditions" in override:
        restrictions["special_conditions"] = "\n".join(dict.fromkeys(
            (base["special_conditions"], override["special_conditions"])
        ))

    cutoff_key = "retired_for_most_users_on"
    exception_key = "retirement_exception_plans"
    cutoffs = sorted(
        ({key: scope[key] for key in (cutoff_key, exception_key) if key in scope}
         for scope in (base, override) if cutoff_key in scope),
        key=lambda cutoff: cutoff[cutoff_key],
    )
    if cutoffs:
        restrictions.pop(exception_key, None)
        restrictions.update(cutoffs[0])
        if len(cutoffs) == 2:
            earlier, later = cutoffs
            if earlier[cutoff_key] == later[cutoff_key]:
                exceptions = [plan for plan in earlier.get(exception_key, ())
                              if plan in later.get(exception_key, ())]
                if exceptions:
                    restrictions[exception_key] = exceptions
                else:
                    restrictions.pop(exception_key, None)
            else:
                restrictions["additional_retirement_cutoffs"] = [later]
    return restrictions


def _eligible(restrictions, constraints, today):
    for rule in (restrictions, *restrictions.get("additional_retirement_cutoffs", ())):
        cutoff = rule.get("retired_for_most_users_on")
        if (cutoff and today >= date.fromisoformat(cutoff) and
                constraints.get("plan") not in rule.get("retirement_exception_plans", ())):
            return "retirement_cutoff_reached"
    for required, actual in (("plan_any_of", "plan"), ("surface_any_of", "surface")):
        if required in restrictions and (
                not restrictions[required] or
                actual in constraints and constraints[actual] not in restrictions[required]
        ):
            return f"{actual}_mismatch"
    if (restrictions.get("enterprise_admin_enablement_required") and
            constraints.get("plan") in (None, "copilot-enterprise") and
            constraints.get("admin_enabled") is False):
        return "admin_enablement_required"
    if restrictions.get("special_retention_confirmation_required") and not constraints.get("special_retention_confirmed"):
        return "retention_confirmation_required"
    return None


def _choices(category, name):
    return [(chip["id"], name, chip.get("effort", category["default_effort"])) for chip in category["models"]]


def _pin_choices(catalog, model_id, base, minimum, previous, exact_category):
    categories = catalog["categories"]
    memberships = [item for name in CATEGORIES for item in _choices(categories[name], name) if item[0] == model_id]
    if exact_category:
        return [item for item in memberships if item[1] == minimum]
    if previous is not None:
        memberships = [item for item in memberships if CATEGORIES.index(item[1]) >= CATEGORIES.index(previous)]
        return sorted(memberships, key=lambda item: CATEGORIES.index(item[1]))
    return sorted(memberships, key=lambda item: (
        abs(CATEGORIES.index(item[1]) - CATEGORIES.index(base)), -CATEGORIES.index(item[1])
    )) or [(model_id, base, categories[base]["default_effort"])]


def _choose_effort(model, configured, constraints):
    if "efforts" not in constraints:
        return [configured] if configured in model["efforts"] else []
    allowed = [item for item in dict.fromkeys(constraints["efforts"]) if item in model["efforts"]]
    return allowed


def _entry(model_id, category, effort, model, restrictions, usage, today):
    price = quote(model, usage, today)
    unknowns = ["Live host availability and controls are unverified."]
    if effort == "host_default":
        unknowns.append("Capability at the host's default effort is unverified.")
    return {
        "model": model_id,
        "category": category,
        "effort_policy": "host_default" if effort == "host_default" else "explicit",
        "reasoning_effort": None if effort == "host_default" else effort,
        "catalog_restrictions": restrictions,
        "availability_verified": False,
        "capability_at_host_default_verified": False,
        "estimated_cost_usd": price["estimated_cost_usd"],
        "unknowns": unknowns + price["unknowns"],
    }


def _attempts(catalog, candidates, constraints, task, usage, today, reject):
    models = catalog["models"]
    requested = constraints.get("models")
    exact = constraints.get("model_source") == "exact"
    failure = task.get("failure", {})
    failed_model = task.get("failed_model")
    failed_effort = task.get("failed_effort")
    seen = set()
    for model_id, category, configured in candidates:
        if not exact and requested is not None and model_id not in requested:
            reject(model_id, "outside_allowlist", category)
            continue
        model = models.get(model_id)
        if _retired(catalog["retired_models"], model_id):
            reject(model_id, "retired", category)
            continue
        policy = _policy(catalog, model_id, model or {})
        if policy == "prohibited" or policy == "explicit_only" and not exact:
            reject(model_id, "policy_excluded", category)
            continue
        if model is None:
            reject(model_id, "not_in_catalog", category)
            continue
        if model["availability"] == "unknown":
            reject(model_id, "unverified_catalog_availability", category)
            continue
        if model_id == failed_model and failure.get("model_unavailable"):
            reject(model_id, "model_unavailable", category)
            continue
        if model_id == failed_model and failure.get("context_does_not_fit"):
            reject(model_id, "context_does_not_fit", category)
            continue
        efforts = _choose_effort(model, configured, constraints)
        if not efforts:
            reject(model_id, "effort_mismatch", category, model["efforts"])
        for effort in efforts:
            if (model_id, effort) in seen:
                continue
            if model_id == failed_model and (
                    failure.get("unsupported_effort") and (failed_effort or "host_default") == effort or
                    (failure.get("reasoning_gap") or failure.get("repeated_constraints_missed")) and
                    (failed_effort is not None and
                     (effort == "host_default" or EFFORT_ORDER.index(effort) <= EFFORT_ORDER.index(failed_effort)))):
                reject(model_id, "failed_effort", category, [effort])
                continue
            restrictions = _restrictions(model, effort)
            code = _eligible(restrictions, constraints, today)
            if code:
                reject(model_id, code, category, [effort])
                continue
            seen.add((model_id, effort))
            yield _entry(model_id, category, effort, model, restrictions, usage, today)
            if exact:
                return


def decide(catalog: dict, request: dict, today: date, *,
           rejection_collector: list[dict] | None = None) -> dict:
    """Apply chip order and policy, optionally collecting ordered rejection evidence."""
    _validate_request(request)
    task = request.get("task", {})
    constraints = request.get("constraints", {})
    usage = request.get("usage", {})
    assessment = classify(task)
    base = assessment["base_category"]
    minimum = assessment["minimum"]
    selected = _selected(task)
    previous = task.get("previous_category")
    failure = task.get("failure", {})
    exact_category = task.get("exact_category", False)
    exact_model = constraints.get("model_source") == "exact"
    rejections = []
    blocker = None

    def reject(model_id, code, category=None, efforts=()):
        evidence = {"model": model_id, "codes": [code], "category": category,
                    "tiers": [category] if category else [], "efforts": list(efforts)}
        if rejection_collector is not None and evidence not in rejection_collector:
            rejection_collector.append(evidence)
        if code != "outside_allowlist" and evidence not in rejections:
            rejections.append(evidence)

    if selected == "Premium" and not task.get("premium_authorized"):
        blocker = ("premium_authorization_required", "Premium selection requires explicit user authorization.")
    elif exact_category and CATEGORIES.index(selected) < CATEGORIES.index(base):
        blocker = ("below_minimum", f"The exact {selected} category is below the {base} minimum.")
    elif failure.get("environment_error"):
        blocker = ("environment_repair_required", "Repair the environment before retrying.")
    retry = bool(previous and any(failure.values()))
    if retry:
        if previous == "Premium" and minimum != "Premium":
            if exact_model:
                minimum = "Premium"
            else:
                blocker = ("premium_authorization_required", "Continuing a Premium retry requires authorization.")
        minimum = max(minimum, previous, key=CATEGORIES.index)
    reasoning_gap = failure.get("reasoning_gap") or failure.get("repeated_constraints_missed")
    if reasoning_gap and blocker is None:
        failed_category = previous or minimum
        if failed_category in ("Hard", "Premium"):
            blocker = ("category_exhausted", f"{failed_category} is the highest available category for this retry.")
        else:
            raised = CATEGORIES[CATEGORIES.index(failed_category) + 1]
            minimum = max(minimum, raised, key=CATEGORIES.index)
    if exact_category and minimum != selected and blocker is None:
        blocker = ("below_minimum", f"The exact {selected} category cannot meet the {minimum} retry minimum.")

    result = {
        "route_available": False,
        "floor": base,
        "classification": assessment,
        "effective_minimum": minimum,
        "reason": assessment["reason"],
        "category": None,
        "tier": None,
        "model": None,
        "reasoning_effort": None,
        "effort_policy": "explicit",
        "availability_verified": False,
        "capability_at_host_default_verified": False,
        "catalog_restrictions": {},
        "fallback_restrictions": {},
        "fallback": "none",
        "fallbacks": [],
        "estimated_cost_usd": None,
        "cost_minimum_verified": False,
    }
    categories = catalog["categories"]
    requested = constraints.get("models")
    if blocker:
        reject(requested[0] if exact_model else None, blocker[0])
        reason = blocker[1]
    else:
        if exact_model:
            candidates = _pin_choices(
                catalog, requested[0], base, minimum,
                minimum if retry or reasoning_gap else None,
                exact_category or (minimum == "Premium" and selected == "Premium"),
            )
        else:
            category_names = (minimum,) if exact_category or minimum == "Premium" else (
                AUTOMATIC_CATEGORIES[CATEGORIES.index(minimum):]
            )
            candidates = [item for name in category_names for item in _choices(categories[name], name)]
        entries = list(_attempts(catalog, candidates, constraints, task, usage, today, reject))
        if entries:
            chosen, *fallbacks = entries
            category = chosen["category"]
            result.update(chosen, tier=category, route_available=True, fallbacks=fallbacks)
            if fallbacks:
                result.update(fallback=fallbacks[0], fallback_restrictions=fallbacks[0]["catalog_restrictions"])
            if exact_model and category != minimum:
                reason = f"The exact pin uses {category} while the routing minimum is {minimum}."
            elif exact_model:
                reason = "Selected the exact model pin."
            else:
                reason = f"Selected the first eligible chip in {category}."
            result["reason"] += f" {reason}"
            return result
        reason = "No catalog configuration meets the assignment and constraints."
        for model_id in dict.fromkeys(requested or ()):
            if any(item["model"] == model_id for item in rejections):
                continue
            model = catalog["models"].get(model_id)
            policy = _policy(catalog, model_id, model or {})
            if _retired(catalog["retired_models"], model_id):
                code = "retired"
            elif policy == "prohibited" or policy == "explicit_only" and not exact_model:
                code = "policy_excluded"
            elif model is None:
                code = "not_in_catalog"
            elif not any(chip["id"] == model_id for data in categories.values() for chip in data["models"]):
                code = "unassigned"
            else:
                code = "below_minimum"
            reject(model_id, code)
        if not rejections:
            reject(None, "empty_allowlist" if requested == [] else "no_eligible_chips")
    result["reason"] += f" {reason}"
    result["diagnostics"] = {"effective_minimum": minimum, "rejections": rejections}
    return result


def route(request: dict) -> dict:
    today = date.today()
    _validate_request(request)
    return decide(_valid_catalog(today), request, today)


def load_catalog(requested_models: list[str]) -> tuple[list, dict, list]:
    """Project model rows, rates and ordered defaults for transitional callers."""
    catalog = _valid_catalog(date.today())
    rows, defaults = [], []
    for name in CATEGORIES:
        preferences = []
        for model_id, category, effort in _choices(catalog["categories"][name], name):
            model = catalog["models"][model_id]
            policy = _policy(catalog, model_id, model)
            if policy == "prohibited" or policy == "explicit_only" and requested_models != [model_id]:
                continue
            preferences.append({"model": model_id, "effort": effort})
            rows.append({
                "model": model_id,
                "provider": model["provider"],
                "status": model["availability"],
                "capability": model.get("capability", ""),
                "effort_spec": effort,
                "efforts": list(model["efforts"]),
                "eligibility": _restrictions(model, effort),
                "tier": category,
                "catalog_order": len(rows),
            })
        if preferences:
            defaults.append({"name": name, "tier": name, "starting": preferences[0],
                             "alternatives": preferences[1:], "alternative_notes": []})
    rates = {model_id: model["rates"] for model_id, model in catalog["models"].items() if model["rates"]}
    return rows, rates, defaults


def main():
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Select a model and effort policy from task facts, constraints, and optional token estimates.",
        epilog="With flags, use --input - to merge stdin JSON with supplied options.",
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
    task.add_argument("--selected-tier", choices=tuple(TIER_ALIASES),
                      help="deprecated minimum tier alias (Fast, Standard, Premium)")
    task.add_argument("--selected-category", choices=CATEGORIES)
    task.add_argument("--previous-category", choices=CATEGORIES)
    task.add_argument("--failed-model")
    task.add_argument("--failed-effort", choices=EFFORT_ORDER)
    for name in ("exact-category", "premium-authorized"):
        task.add_argument(f"--{name}", action=argparse.BooleanOptionalAction, default=None)
    for name, choices in DIMENSIONS.items():
        task.add_argument(f"--{name}", choices=choices)
    for name, field, choices in (("risk", "risks", RISK_CHOICES), ("failure", "failure", FAILURE_CHOICES)):
        for prefix, value in (("", True), ("no-", False)):
            task.add_argument(f"--{prefix}{name}", dest=f"{name}_flags", action=_StoreNamedFlag,
                              value=value, choices=choices, metavar="NAME",
                              help=f"set task.{field}.NAME {str(value).lower()}; repeatable")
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
            _, issues = _read_catalog(date.today())
        except CatalogInputError as error:
            print(f"route: {error}", file=sys.stderr)
            return 2
        print(json.dumps({"valid": not _invalid(issues), "errors": issues}, sort_keys=True))
        return int(_invalid(issues))
    if ((args.input is None and not has_flags) or args.input == "-") and sys.stdin.isatty():
        print("route: no JSON on stdin; use --input FILE or pipe a JSON request", file=sys.stderr)
        return 2
    try:
        if args.input == "-" or (args.input is None and not has_flags):
            request = _json(sys.stdin.read())
        elif args.input is None:
            request = {}
        else:
            try:
                with open(args.input, encoding="utf-8") as request_file:
                    request = _json(request_file.read())
            except OSError as error:
                raise RouteError(f"cannot read {args.input!r}: {error.strerror or error}") from None
        _validate_request(request)
        _apply_flags(request, args)
        _validate_request(request)
        today = date.today()
        catalog, issues = _read_catalog(today)
        if _invalid(issues):
            print(json.dumps({"valid": False, "errors": issues}))
            return 1
        print(json.dumps(decide(catalog, request, today), sort_keys=True))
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
    task_flags.update({key: getattr(args, key) for key in (
        "selected_category", "previous_category", "exact_category", "premium_authorized",
        "failed_model", "failed_effort",
    )})
    dimensions = {key: getattr(args, key) for key in DIMENSIONS if getattr(args, key) is not None}
    has_task_flags = (any(value is not None for value in task_flags.values()) or
                      args.risk_flags or args.failure_flags or dimensions)
    task = request.setdefault("task", {}) if has_task_flags else None
    if task is not None:
        if dimensions:
            task.setdefault("dimensions", {}).update(dimensions)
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
