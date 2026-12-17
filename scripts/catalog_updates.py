"""Read the three Copilot articles and propose explicitly reviewed draft changes."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ORIGIN = "https://docs.github.com"
SOURCES = {
    "model_catalog": "/en/copilot/reference/ai-models/supported-models",
    "comparison": "/en/copilot/reference/ai-models/model-comparison",
    "pricing": "/en/copilot/reference/copilot-billing/models-and-pricing",
}
RATE_FIELDS = {"input": "input", "cached_input": "cached input",
               "cache_write": "cache write", "output": "output"}
MAX_ARTICLE = 512 * 1024
CHECK_INTERVAL = timedelta(hours=1)
REFRESH_LOCK = Lock()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def headings(markdown):
    sections = {}
    matches = list(re.finditer(r"^(#{1,6})[ \t]+(.+?)\s*$", markdown, re.M))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        label = match[2].strip("# ").casefold()
        if label in sections:
            label = f"{label} ({i})"
        sections[label] = markdown[match.end():end]
    return sections


def columns(line):
    return [v.strip().replace(r"\|", "|")
            for v in re.split(r"(?<!\\)\|", line.strip()[1:-1])]


def table(sections, label, required, *, allow_empty=False):
    def bad(reason):
        return ValueError(f"{label}: {reason}")
    if label not in sections:
        raise bad("missing section")
    lines = [line.strip() for line in sections[label].splitlines()
             if line.lstrip().startswith("|")]
    if len(lines) < 3 or any(not line.endswith("|") for line in lines):
        raise bad("missing or broken table")
    keys = [" ".join(value.casefold().split()) for value in columns(lines[0])]
    divider = columns(lines[1])
    if (len(set(keys)) != len(keys) or not required <= set(keys)
            or len(divider) != len(keys) or not all(re.fullmatch(r":?-{3,}:?", x) for x in divider)):
        raise bad("unexpected columns")
    result = []
    for row in map(columns, lines[2:]):
        if len(row) != len(keys):
            raise bad("broken row")
        if any(row):
            result.append(dict(zip(keys, row)))
    if not result and not allow_empty:
        raise bad("empty table")
    return result


def name_and_notes(label, notes):
    keys = re.findall(r"\[\^([^\]]+)\]", label)
    if any(key not in notes for key in keys):
        raise ValueError("missing footnote definition")
    name = re.sub(r"\[\^([^\]]+)\]", "", label).strip()
    name = re.sub(r"^\[([^]]+)\]\([^)]*\)$", r"\1", name).strip("*` ")
    if not name:
        raise ValueError("missing model name")
    return name, [notes[key] for key in keys]


def status_cell(value):
    label = re.search(r'aria-label="([^"]+)"', value)
    if label:
        return label[1] + " " + re.sub(r"<svg\b.*?</svg>", "", value).strip()
    return value


def read_models(sections, notes):
    output = {}
    rules = {
        "models": ("supported ai models in copilot", "model name", {"provider", "release status"}),
        "surfaces": ("supported ai models per client", "model", {"copilot cli"}),
        "plans": ("supported ai models per copilot plan", "available models", {"copilot pro"}),
        "capabilities": ("models with extended capabilities", "model", {"configurable reasoning"}),
        "retirements": ("model retirement history", "model name", {"retirement date", "suggested alternative"}),
    }
    for key, (section, name_key, needed) in rules.items():
        rows = table(sections, section, needed | {name_key})
        output[key] = []
        for row in rows:
            try:
                name, qualifiers = name_and_notes(row.pop(name_key), notes)
                fields = {}
                for column, value in row.items():
                    if value:
                        value, extra = name_and_notes(status_cell(value), notes)
                        qualifiers.extend(extra)
                    fields[column] = value
                if key == "retirements":
                    fields["retirement date"] = date.fromisoformat(fields["retirement date"]).isoformat()
            except ValueError as error:
                raise ValueError(f"{section}: {error}") from error
            output[key].append({"name": name, "qualifiers": qualifiers, **fields})
    output["administrative_notes"] = {label: body.strip() for label, body in sections.items()
                                      if label in {"models eligible for default enablement", "model support",
                                                   "fallback and long-term support (lts) models"}}
    output["administrative_notes"]["capabilities"] = re.findall(
        r"^>[ \t]*[*-][ \t]+(.+)$", sections["models with extended capabilities"], re.M)
    return output


def read_comparison(sections, notes):
    section = "recommended models by task"
    rows = table(sections, section, {"model", "task area", "excels at (primary use case)", "further reading"})
    try:
        pairs = [name_and_notes(row.pop("model"), notes) for row in rows]
        for name, qualifiers in pairs:
            details = sections.get(name.casefold(), "").strip()
            if details:
                qualifiers.append(details)
    except ValueError as error:
        raise ValueError(f"{section}: {error}") from error
    return {"models": [dict(row, name=name, qualifiers=qualifiers)
                       for row, (name, qualifiers) in zip(rows, pairs)],
            "considerations": {name: body.strip() for name, body in sections.items()
                               if name.startswith("task:") or name == "model-specific considerations"}}


def money(value):
    if value.casefold() in ("not applicable", "n/a", "\u2014", "-"):
        return None
    if not re.fullmatch(r"\$\d+(?:\.\d+)?", value):
        raise ValueError(f"ambiguous USD price {value!r}")
    result = float(value[1:])
    if not math.isfinite(result):
        raise ValueError("price exceeds supported range")
    return result


def promotion(qualifier, rate):
    first = re.search(r"\b(until|through|before) ([A-Z][a-z]+ \d{1,2}, \d{4})", qualifier)
    if not first or rate["condition"] != "default":
        raise ValueError("unsupported promotion terms")
    def day(value):
        return datetime.strptime(value, "%B %d, %Y").date()
    expiry = day(first[2])
    inclusive = first[1] == "through"
    current = {**rate, "condition": f"promotional {'through' if inclusive else 'before'} {expiry}"}
    remainder = qualifier[first.end():].strip(". ")
    if not remainder:
        return [current]
    next_period = re.fullmatch(r"Starting ([A-Z][a-z]+ \d{1,2}, \d{4}), pricing is (.+)", remainder)
    if not next_period or day(next_period[1]) != expiry + timedelta(days=int(inclusive)):
        raise ValueError("ambiguous promotion replacement date")
    # Index by the rate name so identical prices can be represented independently.
    values = {kind: money(value) for value, kind in re.findall(
        r"(\$\d+(?:\.\d+)?) per 1M (input|cached input|cache write|output) tokens", next_period[2])}
    if {"input", "output"} - values.keys():
        raise ValueError("incomplete promotion replacement")
    return [current, {"condition": "default", **{key: values.get(column) for key, column in RATE_FIELDS.items()}}]


def read_pricing(sections, notes, markdown):
    intro = re.sub(r"[*_]", "", sections.get("pricing tables", ""))
    if (not re.search(r"\bprices are per 1 million tokens\b", intro, re.I)
            or not re.search(r"\bUSD\b", markdown)):
        raise ValueError("pricing tables: unknown currency or price unit")
    parent = re.search(r"^(#{1,6})[ \t]+Pricing tables[ \t#]*$", markdown, re.M | re.I)
    if parent is None:
        raise ValueError("pricing tables: missing section")
    nested = markdown[parent.end():]
    boundary = re.search(r"^#{1," + str(len(parent[1])) + r"}[ \t]+", nested, re.M)
    providers = headings(nested[:boundary.start()] if boundary else nested)
    groups = {}
    for provider in providers:
        if provider == "image generation models":
            continue
        for row in table(providers, provider, {"model", "release status", "category", "input", "output"},
                         allow_empty=provider == "fine-tuned (github)"):
            try:
                name, qualifiers = name_and_notes(row["model"], notes)
                threshold = row.get("threshold (input tokens)", "Not applicable")
                if threshold.casefold() == "not applicable":
                    condition = "default"
                    if row.get("tier", "Default").casefold() != "default":
                        raise ValueError("ambiguous pricing mode")
                else:
                    match = re.fullmatch(r"(≤|>)\s*([1-9]\d{0,8})(K|M)", threshold)
                    tiers = {"≤": "default", ">": "long context"}
                    if not match or row["tier"].casefold() != tiers[match[1]]:
                        raise ValueError("ambiguous input token threshold")
                    thousands = int(match[2]) * (1000 if match[3] == "M" else 1)
                    if thousands >= 1_000_000_000:
                        raise ValueError("input token threshold exceeds the supported range")
                    condition = f"{match[1]}{thousands}K"
                rate = {"condition": condition, **{key: money(row[column]) if column in row else None
                                                   for key, column in RATE_FIELDS.items()}}
                group = groups.setdefault((provider, name), {
                    "name": name, "provider": provider, "qualifiers": [], "rates": [], "conditions": [],
                })
                group["qualifiers"].extend(qualifiers)
                group["conditions"].append({**row, "condition": condition})
                dated = [note for note in qualifiers if re.search(r"\bpromotional pricing\b", note, re.I)]
                if len(dated) > 1:
                    raise ValueError("conflicting promotion terms")
                group["rates"].extend(promotion(dated[0], rate) if dated else [rate])
            except (ValueError, KeyError) as error:
                raise ValueError(f"pricing tables / {provider}: {error}") from error
    if not groups:
        raise ValueError("pricing tables: empty price tables")
    for group in groups.values():
        conditions = [row["condition"] for row in group["rates"]]
        thresholds = [condition[1:] for condition in conditions if condition.startswith(("≤", ">"))]
        if thresholds and (len(thresholds) != 2 or len(set(thresholds)) != 1
                           or any(condition == "default" for condition in conditions)):
            raise ValueError(f"pricing tables: ambiguous context range for {group['name']}")
        if len(conditions) != len(set(conditions)):
            raise ValueError(f"pricing tables: duplicate mode for {group['name']}")
        group["rates"].sort(key=lambda row: (row["condition"] == "default", row["condition"].startswith(">"),
                                              row["condition"]))
    return {"models": list(groups.values()), "currency": "USD", "unit": "1M tokens",
            "special_modes": {label: body.strip() for label, body in sections.items()
                              if label in {"image generation models", "code completions",
                                           "model multipliers for annual copilot pro and copilot pro+ subscribers"}}}


def parse_article(source: str, markdown: str) -> dict:
    sections = headings(markdown)
    notes = dict(re.findall(r"^\[\^([^\]]+)\]:\s*(.+)$", markdown, re.M))
    try:
        if source == "model_catalog":
            return read_models(sections, notes)
        if source == "comparison":
            return read_comparison(sections, notes)
        if source == "pricing":
            return read_pricing(sections, notes, markdown)
        raise ValueError("unknown article")
    except ValueError as error:
        raise ValueError(f"{source}: {error}") from error


class RefuseRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(source, previous, force):
    url = f"{ORIGIN}/api/article/body?pathname={SOURCES[source]}"
    headers = {"Accept": "text/markdown", "User-Agent": "model-catalog-editor"}
    if force:
        headers["Cache-Control"] = "no-cache"
    else:
        for key, header in (("etag", "If-None-Match"), ("modified", "If-Modified-Since")):
            if previous.get(key):
                headers[header] = previous[key]
    # Use no proxy from the host environment. Reject every HTTP redirect.
    opener = build_opener(ProxyHandler({}), RefuseRedirects())
    started = monotonic()
    try:
        response = opener.open(Request(url, headers=headers), timeout=5)
    except HTTPError as error:
        with error:
            if error.code == 304 and previous.get("facts"):
                return None, {}
            raise
    with response:
        blocks = []
        size = 0
        while size <= MAX_ARTICLE:
            if monotonic() - started > 10:
                raise TimeoutError("Article transfer exceeded the time limit.")
            block = response.read1(min(16_384, MAX_ARTICLE + 1 - size))
            if not block:
                return b"".join(blocks), {"etag": response.headers.get("ETag"),
                                          "modified": response.headers.get("Last-Modified")}
            blocks.append(block)
            size += len(block)
    raise ValueError("Article exceeds the size limit.")


def read_local(path, default):
    try:
        with path.open("rb") as stream:
            return json.loads(stream.read(4 * MAX_ARTICLE + 1))
    except (OSError, ValueError, RecursionError):
        return default


def write_local(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(json.dumps(data, ensure_ascii=False, allow_nan=False).encode())
            stream.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def source_status(cache_dir):
    results = {}
    for source, path in SOURCES.items():
        cached = read_local(cache_dir / f"{source}.json", {})
        empty = {"status": "unchecked", "stale": True, "url": ORIGIN + path}
        try:
            checked = cached.get("checked_at")
            verified = cached.get("verified_at")
            if any(cached.get(key) is not None and not isinstance(cached[key], str)
                   for key in ("etag", "modified", "markdown", "error")):
                raise ValueError("Invalid cache metadata.")
            for stamp in (checked, verified):
                if stamp is not None:
                    instant = datetime.fromisoformat(stamp)
                    if instant.tzinfo is None:
                        raise ValueError("Invalid cache timestamp.")
            markdown = cached.get("markdown")
            values = {key: cached[key] for key in ("checked_at", "verified_at", "status", "stale",
                                                  "content_hash", "markdown", "etag", "modified", "error")
                      if key in cached}
            if markdown is not None:
                if digest(markdown.encode()) != cached.get("content_hash"):
                    raise ValueError("Cached article hash mismatch.")
                values["facts"] = parse_article(source, markdown)
            if "previous_markdown" in cached:
                try:
                    values["previous_markdown"] = cached["previous_markdown"]
                    values["previous_facts"] = parse_article(source, cached["previous_markdown"])
                except (TypeError, ValueError):
                    values.pop("previous_markdown", None)
            results[source] = {**empty, **values}
        except (TypeError, ValueError, AttributeError):
            results[source] = empty
    return results


def suspicious(before, after):
    for group, rows in after.items():
        if not isinstance(rows, list) or not isinstance(before.get(group), list):
            continue
        old = {identity(row["name"]) for row in before[group]}
        new = {identity(row["name"]) for row in rows}
        if len(old) >= 5 and len(old - new) > len(old) / 2:
            return group
    return None


def refresh(cache_dir: Path, now: datetime, force: bool, *, stop=None) -> dict:
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    with REFRESH_LOCK:
        results = source_status(cache_dir)
        for source, prior in results.items():
            if stop is not None and stop.is_set():
                break
            checked = prior.get("checked_at")
            if checked and now - datetime.fromisoformat(checked) < CHECK_INTERVAL and not force:
                continue
            try:
                raw, headers = fetch(source, prior, force)
                current = {**prior}
                if raw is not None:
                    markdown = raw.decode("utf-8")
                    facts = parse_article(source, markdown)
                    changed = suspicious(prior.get("facts", {}), facts)
                    if changed:
                        raise ValueError(f"{source}: suspicious bulk removal in {changed}")
                    if prior.get("facts") and prior["facts"] != facts:
                        current["previous_facts"] = prior["facts"]
                        current["previous_markdown"] = prior["markdown"]
                    current.update(facts=facts, content_hash=digest(raw), markdown=markdown, **headers)
                current.update(status="current", stale=False, error=None, verified_at=now.isoformat())
            except (OSError, ValueError, http.client.HTTPException) as error:
                current = {**prior, "status": "error", "stale": True, "error": str(error)}
            current["checked_at"] = now.isoformat()
            results[source] = current
            write_local(cache_dir / f"{source}.json", {
                key: value for key, value in current.items() if key not in ("facts", "previous_facts")
            })
        return results


def identity(name):
    return re.sub(r"[\s-]+", "-", name.strip().casefold())


def duplicate_names(names):
    return {name for name, count in Counter(names).items() if count > 1}


def dated_names(model, today):
    # Optional maintained alias intervals use an inclusive start and exclusive end.
    aliases = model.get("aliases")
    return {identity(alias["name"]) for alias in (aliases if isinstance(aliases, list) else [])
            if isinstance(alias, dict) and isinstance(alias.get("name"), str)
            and isinstance(alias.get("from"), str)
            and isinstance(alias.get("until", "9999-12-31"), str)
            and alias["from"] <= today.isoformat() < alias.get("until", "9999-12-31")}


def ranks(catalog, model_id):
    return {category: position for category, lane in catalog.get("categories", {}).items()
            for position, chip in enumerate(lane["models"], 1) if chip["id"] == model_id}


def model_profiles(draft, suggestions, facts, today):
    """Supply read-only context for assignment, independent of update fingerprints."""
    names = {key: {identity(key)} | dated_names(model, today) for key, model in draft["models"].items()}
    ambiguous = duplicate_names(name for group in names.values() for name in group)
    catalog = facts.get("model_catalog", {}).get("facts", {})
    catalog_notes = catalog.get("administrative_notes", {}).get("capabilities", [])
    tables = {}
    for source, groups in (("comparison", ("models",)), ("pricing", ("models",)),
                           ("model_catalog", ("models", "capabilities", "surfaces", "plans"))):
        snapshot = facts.get(source, {})
        for group in groups:
            rows = snapshot.get("facts", {}).get(group, [])
            duplicates = duplicate_names(identity(row["name"]) for row in rows)
            tables[source, group] = {identity(row["name"]): row for row in rows
                                     if identity(row["name"]) not in duplicates}

    def describe(keys, provider):
        registry = tables["model_catalog", "models"]
        if any(identity(registry[key]["provider"]) != identity(provider) for key in keys & registry.keys()):
            return None
        profile = {}
        sources, notes = [], []
        for (source, group), table in tables.items():
            matches = keys & table.keys()
            if len(matches) != 1:
                continue
            row = table[next(iter(matches))]
            if "provider" in row and identity(row["provider"]) != identity(provider):
                continue
            if source == "comparison":
                profile["task"] = row["task area"]
                profile["strength"] = row["excels at (primary use case)"]
            elif source == "pricing":
                classes = {entry.get("category") for entry in row["conditions"]} - {None, ""}
                if len(classes) != 1:
                    continue
                profile["pricing_class"] = classes.pop()
            elif group != "models":
                profile[group] = {k: v for k, v in row.items() if k not in ("name", "qualifiers") and v}
                if group == "capabilities":
                    notes.extend(catalog_notes)
            elif not row["qualifiers"]:
                continue
            notes.extend(row["qualifiers"])
            if source not in sources:
                sources.append(source)
        return {**profile, "sources": sources, "notes": list(dict.fromkeys(notes))} if sources else None

    for item in suggestions:
        if item["kind"] == "new model":
            item["profile"] = describe({identity(item["name"])}, item["evidence"]["provider"])
    return {key: profile for key, group in names.items()
            if (profile := describe(group - ambiguous, draft["models"][key]["provider"]))}


def deltas(previous, updated):
    result = []
    for key in previous | updated:
        for field in RATE_FIELDS:
            former = previous.get(key, {}).get(field)
            proposed = updated.get(key, {}).get(field)
            if former == proposed:
                continue
            result.append({"condition": key, "rate": field, "old": former, "new": proposed,
                           "percent": round(100 * (proposed - former) / former, 2)
                           if former and proposed is not None else None})
    return result


def propose(base: dict, draft: dict, facts: dict, today: date) -> list[dict]:
    """Compare trusted catalog identities and cached facts. Leave adoption to the board."""
    suggestions = []
    base_models = base.get("models", {})
    draft_models = draft.get("models", {})

    retired = base.get("retired_models", {}) | draft.get("retired_models", {})
    models = base_models | draft_models
    index = {}
    for model_id, record in models.items():
        for name in {identity(model_id)} | dated_names(record, today):
            index.setdefault(name, set()).add(model_id)
    retired_names = set()
    for model_id, record in retired.items():
        retired_names.update((identity(model_id), identity(record["display_name"])))
        retired_names.update(dated_names(record, today))

    def add(source, kind, row, model_id=None, *, old=None, proposed=None, action=None, conflict=None):
        snapshot = facts[source]
        affected = ranks(draft, model_id)
        signature = json.dumps([source, kind, model_id, row], sort_keys=True, ensure_ascii=False)
        fingerprint = digest(signature.encode())
        if conflict or snapshot.get("stale"):
            action = None
        suggestions.append({
            "fingerprint": fingerprint, "kind": kind, "name": row["name"], "model_id": model_id,
            "old": old, "proposed": row if proposed is None else proposed, "evidence": row,
            "source": source, "url": ORIGIN + SOURCES[source],
            "verified_at": snapshot.get("verified_at"), "stale": snapshot.get("stale", False),
            "categories": affected, "confidence": "conflict" if conflict else "verified" if action else "review",
            "conflict": conflict, "action": action, "preselected": bool(action and kind == "price"),
        })

    def resolve(source, row, name, duplicates):
        matches = index.get(name, set())
        if name in duplicates or len(matches) > 1:
            add(source, "identity", row, conflict="Multiple rows or catalog identities match this name.")
            return False, None
        return True, next(iter(matches), None)

    def matched_rows(source, rows):
        names = [identity(row["name"]) for row in rows]
        duplicates = duplicate_names(names)
        for row, name in zip(rows, names):
            if name in retired_names:
                continue
            unambiguous, model_id = resolve(source, row, name, duplicates)
            if unambiguous:
                yield row, name, model_id

    catalog = facts.get("model_catalog", {}).get("facts", {})
    pricing = facts.get("pricing", {})
    price_rows = list(matched_rows("pricing", pricing.get("facts", {}).get("models", [])))
    new_prices = {name: row for row, name, model_id in price_rows if not model_id}
    verified = pricing.get("verified_at")

    def price_conflict(model, row):
        if identity(model["provider"]) != identity(row["provider"]):
            return "The pricing provider differs from the verified catalog provider."
        if any("promotional" not in note.casefold() for note in row["qualifiers"]):
            return "Review the published price qualifier before applying rates."
        return None

    comparison = facts.get("comparison", {}).get("facts", {})
    retirement_names = {identity(row["name"]) for row in catalog.get("retirements", [])}
    for group in ("retirements", "models", "surfaces", "plans", "capabilities"):
        for row, name, model_id in matched_rows("model_catalog", catalog.get(group, [])):
            original = base_models.get(model_id, {})
            current = draft_models.get(model_id, {})
            if group == "retirements":
                if not current:
                    continue
                cutoff = row["retirement date"]
                existing = current["eligibility"].get("retired_for_most_users_on")
                saved = original.get("eligibility", {}).get("retired_for_most_users_on")
                if cutoff > today.isoformat() and cutoff == existing:
                    continue
                action = ({"type": "retire", "id": model_id, "date": cutoff} if cutoff <= today.isoformat()
                          else {"type": "cutoff", "id": model_id, "date": cutoff})
                conflict = None
                if row["qualifiers"]:
                    action = None
                    conflict = "The published retirement has access exceptions. Review the qualifiers."
                elif existing != saved or (action["type"] == "retire"
                                            and (current != original or ranks(base, model_id) != ranks(draft, model_id))):
                    conflict = "This model or its assignments changed in the draft."
                add("model_catalog", "retirement", row, model_id, old=existing, action=action, conflict=conflict)
            elif group == "models" and not model_id and name not in retirement_names:
                predecessors = [item["name"] for item in catalog.get("retirements", [])
                                if identity(item["suggested alternative"]) == name]
                evidence = {**row, "predecessors": predecessors, "placement": "Not assigned"}
                price = new_prices.get(name)
                if price and verified and not pricing.get("stale") and not price_conflict(row, price):
                    evidence["rates"] = price["rates"]
                add("model_catalog", "new model", evidence)
                if "rates" in evidence:
                    suggestions[-1]["pricing_verified"] = verified[:10]
            elif current and group == "models" and (row["release status"] != current["availability"] or row["qualifiers"]):
                add("model_catalog", "availability", row, model_id, old=current["availability"],
                    conflict="Availability changed in the draft."
                    if original.get("availability") != current["availability"] else None)
            elif current and group in ("surfaces", "plans", "capabilities"):
                baseline = facts["model_catalog"].get("previous_facts", {}).get(group, [])
                prior = next((item for item in baseline if identity(item["name"]) == name), None)
                if (prior and prior != row) or row["qualifiers"]:
                    add("model_catalog", group, row, model_id, old=prior)

    known = {identity(row["name"]) for row in catalog.get("models", [])}
    if known:
        for model_id, record in draft_models.items():
            names = {identity(model_id)} | dated_names(record, today)
            if not names & (known | retirement_names) and record.get("verification", {}).get("model_catalog"):
                add("model_catalog", "investigate disappearance", {"name": record["display_name"]}, model_id)

    for row, name, model_id in price_rows:
        current = draft_models.get(model_id)
        if name in retirement_names:
            continue
        if not current:
            if not model_id and name not in known:
                add("pricing", "unrecognized price model", row)
            continue
        former = current["rates"]
        proposed = row["rates"]
        previous = {rate["condition"]: rate for rate in former}
        updated = {rate["condition"]: rate for rate in proposed}
        if previous == updated:
            continue
        conflict = price_conflict(current, row)
        if former != base_models.get(model_id, {}).get("rates", []):
            conflict = "Rates changed in the draft."
        action = {"type": "prices", "id": model_id, "rates": proposed, "verified": verified[:10]} if verified else None
        add("pricing", "price", row, model_id, old=former, proposed=proposed,
            action=action, conflict=conflict)
        change = suggestions[-1]
        change["deltas"] = deltas(previous, updated)
        if (previous.keys() != updated.keys()
                or any(delta["new"] is None for delta in change["deltas"])):
            change["preselected"] = False

    for row in comparison.get("models", []):
        name = identity(row["name"])
        prior = facts["comparison"].get("previous_facts", {}).get("models", [])
        baseline = next((item for item in prior if identity(item["name"]) == name), None)
        if baseline is not None and row != baseline:
            _, model_id = resolve("comparison", row, name, set())
            add("comparison", "comparison evidence", row, model_id, old=baseline)

    return sorted({item["fingerprint"]: item for item in suggestions}.values(),
                  key=lambda item: (item["kind"] != "price", item["kind"], item["name"].casefold(),
                                    item["fingerprint"]))
