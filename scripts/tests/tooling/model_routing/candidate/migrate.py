#!/usr/bin/env python3
"""Convert the frozen v1 routing facts into a standalone v2 candidate."""

import argparse
from datetime import date
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
from route import (CatalogInputError, CATEGORIES, EFFORT_ORDER, FAMILY_POLICIES,
                   _invalid, _json, _nonblank, _policy, _promotion_active,
                   _rate_condition, parse_catalog)

MIGRATION_DATE = date(2026, 12, 16)
EXPECTED_INPUT_FIELDS = {
    "schema_version", "sources", "tiers", "rates", "task_defaults",
    "retired_models", "notes", "credits", "special_conditions", "routing_policy",
}
LEGACY_POLICIES = {
    "never_route": ["gemini-*-argon", "gemini-*-hydrogen", "gemini-*-carbon"],
    "explicit_only": ["claude-fable-*", "gpt-*-astra"],
}
PREFERENCE_ORDER = {
    "Simple": ("Bounded work",),
    "Normal": ("General work", "Budget review"),
    "Hard": ("Planning", "Demanding review", "Demanding autonomous work"),
}
SPECIAL_NAMES = {"mai": "MAI", "gpt": "GPT", "codex": "Codex", "kimi": "Kimi"}

# Retirement evidence from the 2026-11-25 routing skill snapshot. Use the
# legacy display name when the frozen sources do not provide an exact ID.
SNAPSHOT_RETIREMENTS = (
    ("claude-sonnet-4", "Claude Sonnet 4", "2026-05-01"),
    ("Opus 4.7", "Opus 4.7", "2026-10-02"),
    ("Gemini 3.5 Flash", "Gemini 3.5 Flash", "2026-10-02"),
    ("Gemini 3.6 Flash", "Gemini 3.6 Flash", "2026-10-02"),
    ("Kimi K2.7 Code", "Kimi K2.7 Code", "2026-10-02"),
    ("GPT-5 mini", "GPT-5 mini", "2026-10-19"),
    ("GPT-5.4", "GPT-5.4", "2026-10-19"),
    ("GPT-5.4 mini", "GPT-5.4 mini", "2026-10-19"),
    ("GPT-5.5", "GPT-5.5", "2026-10-19"),
    ("Gemini 3.7 Flash", "Gemini 3.7 Flash", "2026-10-19"),
    ("GPT-5.6 Terra", "GPT-5.6 Terra", "2026-11-16"),
    ("Claude Opus 5", "Claude Opus 5", "2026-11-16"),
)


class UnmappedFacts(ValueError):
    """A v1 fact needs interpretation before it can be migrated."""


def _display_name(model_id):
    return " ".join(SPECIAL_NAMES.get(piece, piece.title()) for piece in model_id.split("-"))


def _family(model_id):
    for pattern, name in (
        (r"(gpt)-[\d.]+-([a-z]+)", 2), (r"claude-([a-z]+)-[\d.]+(?:-fast)?", 1),
        (r"gemini-[\d.]+-([a-z]+)", 1), (r"(mai-code)-[\d.]+(?:-flash)?", 1),
        (r"(grok)-[\d.]+", 1), (r"(kimi)-k\d+", 1),
    ):
        match = re.fullmatch(pattern, model_id)
        if match:
            return match[name]
    raise UnmappedFacts(f"{model_id}: unmapped model family")


def _model(model_id, provider, availability, snapshot):
    return {
        "display_name": _display_name(model_id),
        "provider": provider,
        "family": _family(model_id),
        "availability": availability,
        "eligibility": {},
        "effort_eligibility": {},
        "efforts": [],
        "effort_evidence": {},
        "routing_policy": "automatic",
        "rates": [],
        "verification": {"model_catalog": snapshot} if availability != "unknown" else {},
    }


def _validate_v1_shape(old):
    if not isinstance(old, dict) or type(old.get("schema_version")) is not int or old["schema_version"] != 1:
        raise CatalogInputError("expected a v1 or v2 JSON catalog object")
    if set(old) - EXPECTED_INPUT_FIELDS:
        raise UnmappedFacts(f"unknown v1 fields: {sorted(set(old) - EXPECTED_INPUT_FIELDS)}")
    if EXPECTED_INPUT_FIELDS - set(old):
        raise CatalogInputError(f"missing v1 fields: {sorted(EXPECTED_INPUT_FIELDS - set(old))}")
    for key in EXPECTED_INPUT_FIELDS - {"schema_version", "task_defaults"}:
        if not isinstance(old[key], dict):
            raise CatalogInputError(f"{key} must be an object")
    if not isinstance(old["task_defaults"], list):
        raise CatalogInputError("task_defaults must be an array")
    if old["routing_policy"] != LEGACY_POLICIES:
        raise UnmappedFacts("routing_policy has unfamiliar patterns or restrictions")
    if set(old["tiers"]) != {"Fast", "Standard", "Premium"}:
        raise UnmappedFacts("unknown legacy tier configuration")


def _merge_eligibility(model_id, model, records, special):
    effort_conditions = {effort: conditions for effort, conditions in records.items() if effort in EFFORT_ORDER}
    if effort_conditions:
        first = next(iter(effort_conditions.values()))
        common = {key: value for key, value in first.items()
                  if all(conditions.get(key) == value for conditions in records.values())}
        model["eligibility"] = common
        for effort, conditions in effort_conditions.items():
            override = {key: value for key, value in conditions.items() if key not in common}
            if override:
                model["effort_eligibility"][effort] = override
    else:
        scopes = list(records.values())
        if any(scope != scopes[0] for scope in scopes):
            raise UnmappedFacts(f"{model_id}: incompatible eligibility for unverified effort ranges")
        model["eligibility"] = dict(scopes[0])
    if special is not None:
        if not _nonblank(special):
            raise CatalogInputError(f"{model_id}: invalid special conditions")
        model["eligibility"]["special_conditions"] = special


def _legacy_effort_range(spec):
    base = spec.rstrip("+")
    return set(EFFORT_ORDER[EFFORT_ORDER.index(base):] if spec.endswith("+") else (base,))


def _active_models(old, snapshot):
    models, scopes = {}, {}
    for tier in old["tiers"].values():
        if not isinstance(tier, list):
            raise CatalogInputError("tier rows must be arrays")
        for row in tier:
            if not isinstance(row, dict):
                raise CatalogInputError("each tier row must be an object")
            model_id, provider, status, effort = (row[key] for key in ("model", "provider", "status", "effort_spec"))
            conditions = row["eligibility"]
            if not all(map(_nonblank, (model_id, provider, status, effort))) or not isinstance(conditions, dict):
                raise CatalogInputError("invalid v1 model identity, status, effort or eligibility")
            if effort.rstrip("+") not in EFFORT_ORDER or effort.count("+") > 1:
                raise UnmappedFacts(f"{model_id}: unrecognized effort specification {effort!r}")
            if model_id not in models:
                models[model_id] = _model(model_id, provider, status, snapshot)
            elif models[model_id]["provider"] != provider or models[model_id]["availability"] != status:
                raise UnmappedFacts(f"{model_id}: contradictory provider or availability")
            records = scopes.setdefault(model_id, {})
            if effort in records and records[effort] != conditions:
                raise UnmappedFacts(f"{model_id}: contradictory restrictions for {effort}")
            if any(_legacy_effort_range(configured) & _legacy_effort_range(effort) and existing != conditions
                   for configured, existing in records.items()):
                raise UnmappedFacts(f"{model_id}: overlapping effort policies have different restrictions")
            records[effort] = conditions
    for model_id, model in models.items():
        records = scopes[model_id]
        _merge_eligibility(model_id, model, records, old["special_conditions"].get(model_id))
        model["efforts"] = [effort for effort in EFFORT_ORDER if effort in records]
        model["effort_evidence"] = dict.fromkeys(model["efforts"], "legacy_routing")
    if old["special_conditions"].keys() - models.keys():
        raise UnmappedFacts("special conditions refer to IDs absent from the active inventory")
    return models


def _seed_categories(old, catalog):
    models = catalog["models"]
    categories = catalog["categories"]
    preferences = {}
    for group in old["task_defaults"]:
        name = group["name"]
        if name in preferences:
            raise UnmappedFacts(f"duplicate legacy preference group {name!r}")
        preferences[name] = [group["starting"], *group["alternatives"]]
        for entry in preferences[name]:
            if entry["model"] not in models or entry["effort"] not in EFFORT_ORDER:
                raise UnmappedFacts(f"{name}: unmapped model or effort {entry!r}")
    expected = {name for groups in PREFERENCE_ORDER.values() for name in groups}
    if set(preferences) != expected:
        raise UnmappedFacts("unfamiliar legacy preference groups")
    for category, groups in PREFERENCE_ORDER.items():
        rows = [entry for name in groups for entry in preferences[name]]
        default = categories[category]["default_effort"]
        model_ids = dict.fromkeys(row["model"] for row in rows)
        for model_id in model_ids:
            model = models[model_id]
            if _policy(catalog, model_id, model) != "automatic":
                continue
            supported = model["efforts"]
            preferred = [row["effort"] for row in rows if row["model"] == model_id and row["effort"] in supported]
            if default in supported:
                effort = default
            elif preferred:
                effort = max(preferred, key=EFFORT_ORDER.index) if category == "Hard" else preferred[0]
            else:
                continue
            chip = {"id": model_id}
            if effort != default:
                chip["effort"] = effort
            categories[category]["models"].append(chip)
    for model_id, model in models.items():
        if _policy(catalog, model_id, model) == "explicit_only" and "medium" in model["efforts"]:
            categories["Premium"]["models"].append({"id": model_id, "effort": "medium"})


def convert(old):
    _validate_v1_shape(old)
    sources = old["sources"]
    snapshot = sources["model_catalog"]["snapshot"]
    models = _active_models(old, snapshot)
    names = old["retired_models"]["names"]
    if not isinstance(names, list) or not all(map(_nonblank, names)):
        raise CatalogInputError("retired model names must be an array of nonempty strings")
    if len(set(names)) != len(names):
        raise UnmappedFacts("duplicate retired model names")
    retired = {name: {"display_name": name} for name in names}
    for identity, display_name, retired_on in SNAPSHOT_RETIREMENTS:
        if identity != display_name:
            retired.pop(display_name, None)
        retired[identity] = {"display_name": display_name, "retired_on": retired_on}
    by_slug = {identity.casefold().replace(" ", "-"): identity for identity in retired}
    for model_id, rows in old["rates"].items():
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise CatalogInputError(f"{model_id}: price rows must be objects")
        rates = []
        for row in rows:
            operator, when = _rate_condition(row["condition"])
            if operator is None:
                raise UnmappedFacts(f"{model_id}: unmapped price condition {row['condition']!r}")
            if operator in ("through", "before") and not _promotion_active(operator, when, MIGRATION_DATE):
                continue
            rates.append(row)
        if model_id in by_slug:
            record = retired[by_slug[model_id]]
        elif model_id in models:
            record = models[model_id]
        else:
            raise UnmappedFacts(f"{model_id}: rate-only identity needs availability evidence")
        record["rates"] = rates
        if rates and "verification" in record:
            record["verification"]["pricing"] = sources["pricing"]["snapshot"]
    categories = {category: {"default_effort": "xhigh" if category in ("Hard", "Premium") else "medium",
                             "models": []} for category in CATEGORIES}
    catalog = {
        "schema_version": 2,
        "models": models,
        "categories": categories,
        "family_policies": FAMILY_POLICIES,
        "retired_models": retired,
        "pricing_units": {key: sources["pricing"][key] for key in ("currency", "unit_tokens")},
        "credits": old["credits"],
        "sources": {
            **{key: {field: value[field] for field in ("url", "snapshot")}
               for key, value in sources.items() if key != "model_comparison"},
            "legacy_routing": {"url": "urn:subagent-model-router:catalog-v1", "snapshot": snapshot},
        },
    }
    _seed_categories(old, catalog)
    if not categories["Hard"]["models"]:
        raise UnmappedFacts("no automatically usable Hard route")
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_json", type=Path)
    parser.add_argument("new_json", type=Path)
    args = parser.parse_args()
    try:
        if args.new_json.resolve() == args.old_json.resolve():
            raise CatalogInputError("use a separate destination in the candidate directory")
        raw = args.old_json.read_bytes()
        old = _json(raw.decode("utf-8"))
        already_v2 = isinstance(old, dict) and old.get("schema_version") == 2
        result = raw if already_v2 else (json.dumps(convert(old), indent=2, ensure_ascii=False) + "\n").encode()
        _, issues = parse_catalog(result, MIGRATION_DATE)
        if _invalid(issues):
            for issue in issues:
                if issue["severity"] == "error":
                    print(f"migrate: {issue['path']}: {issue['message']}", file=sys.stderr)
            return 2 if already_v2 else 1
        args.new_json.write_bytes(result)
    except UnmappedFacts as error:
        print(f"migrate: {error}", file=sys.stderr)
        return 1
    except (CatalogInputError, OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        print(f"migrate: invalid input or destination: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
