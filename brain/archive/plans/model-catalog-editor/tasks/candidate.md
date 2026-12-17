# candidate - Make chip order the routing preference

## Goal and non-goals

Build the isolated replacement specified by [the graph](../plan.json). Keep the CLI, simulator and price display on the same catalog and date. The parent interprets the assignment. No model calls, document retrieval, automatic benchmarking or price-based ranking occur inside the router.

## Implementation notes

Use `scripts/tests/tooling/model_routing/candidate/` until promotion. Mirror the final `scripts/route.py` and `reference/catalog.json` under that directory. Create a one-use `migrate.py OLD_JSON NEW_JSON` there. Read a pinned v1 file and write only to the candidate location. Exit 0 for a deterministic conversion, 1 for contradictory or unmapped facts, 2 for invalid input. Already-converted input must validate and round-trip unchanged. Pin the date for reproducibility. Remove this helper at promotion.

### Catalog v2

Set `schema_version` to 2. Keep `models` keyed by exact ID, `categories` keyed by `Premium`, `Hard`, `Normal` and `Simple`, dated `sources` and shared pricing units. One active record contains display name, provider, family, availability and eligibility (including plan, surface, admin and special conditions), supported effort evidence, routing policy, conditional rates and verification dates. Reference common sources by key. Preserve necessary per-effort restrictions when two legacy rows disagree. Do not widen eligibility by flattening them. Keep distinct IDs for fast modes. Derive inherited values, priority, primary, Not assigned and UI labels when reading.

A category value has the following shape. A missing chip effort inherits the category setting.

```json
{
  "default_effort": "medium",
  "models": [
    {"id": "gpt-6.1-terra"},
    {"id": "gpt-6-luna", "effort": "high"}
  ]
}
```

Store each membership once per category. Memberships and overrides in different categories are independent. Use `automatic`, `explicit_only` and `prohibited`. Preserve the old family exclusions for Gemini Argon, Hydrogen and Carbon and exact-only handling for Astra and Fable, including new versions. Represent the rules once as family defaults. Changes to an individual model's policy require deliberate editing with an explicit diff. Neither a discovery nor a drag may relax a family restriction. Keep retired IDs or unambiguous legacy names, retirement dates when known and only the identity, rate and capability facts needed for restoration. Restore unassigned after rechecking restrictions. A price row is never proof of life.

### Minimal conversion

1. Inventory every ID in `tiers`, `rates`, `task_defaults`, `special_conditions`, `routing_policy` and retirement history. Resolve name variants only with evidence. Consolidate duplicate rows while preserving scopes. Old `high+` expresses a range in the old policy. Treat runtime support as unknown until independently verified. Do not invent missing efforts or infer a provider's model IDs from display names.
2. Seed Simple from Bounded work, Normal from General work then Budget review, Hard from Planning then Demanding review and Demanding autonomous work. Use stable first occurrence by model. If preferences disagree on effort, prefer a verified compatible setting for the category, retain the conflict in the comparison and use a supported explicit override where needed. Start Premium with only verified explicit-use premium candidates such as Astra or Fable. Keep other active records unassigned until the maintainer places them. Report any loss of automatic eligibility. For these inputs the initial first choices should be Luna for Simple and Sol 6.2 for both Normal and Hard if compatible. The prototype's sample ranking is illustrative.
3. Set defaults to `xhigh` for Premium and Hard, `medium` for Normal and Simple. Unsupported combinations are invalid. For example, the old snapshot lists Sol 6.2 at high and medium. If high is supported and xhigh is unverified, give its Hard chip an explicit high override. A model without a usable setting stays unassigned with a review item. Require an automatically usable Hard route before promotion.
4. Keep relevant USD-per-million input, output, cache-read and cache-write rates, threshold and validity conditions, credits conversion and applicable legacy multipliers. Drop expired promotions, obsolete recommendations, repeated source prose and the old preference structures. Missing replacement price stays unknown. Git owns superseded content. Never create a second maintained database.

### Router interface

Keep `main()`, `route(request: dict) -> dict`, `validate_catalog() -> list[str]` and `load_catalog(requested_models: list[str]) -> tuple[list, dict, list]` as existing entry points. Derive the latter's filtered rows, rate lookup and ordered default projections in memory during compatibility. Resolve the bundled file relative to `__file__`. Keep `--help` usable with only the copied script. The editor loads that script by its resolved source path with `importlib.util`. Neither adapter swaps a global file path.

| Pure function in `route.py` | Result |
| --- | --- |
| `parse_catalog(raw: bytes, today: date) -> tuple[dict, list[dict]]` | Strict JSON and validation issues with severity, stable code, field path and message. Reject duplicate keys and non-finite numbers. Raise `CatalogInputError` for unreadable JSON. Semantic errors prevent use. |
| `rubric() -> dict` | Allowed values, labels, decision order and descriptions shared with the simulator. |
| `classify(task: dict) -> dict` | Four observations, base category, minimum and short reason. No model lookup. |
| `quote(model: dict, usage: dict, today: date) -> dict` | Applicable rate, estimate in USD or null, and reasons for missing data. Apply the same threshold and promotion logic on the board. |
| `decide(catalog: dict, request: dict, today: date) -> dict` | Validate the request, classify, apply constraints and return one decision with an ordered chain or an explained blocker. Raise `RouteError` on invalid fields or combinations. |

Replace the old `_floor`, planning pool, preference reconciliation and `_rank_candidates` behavior. Adapt `_validate_request`, `_apply_flags`, `_format_diagnostics`, `_applicable_rate` and `_cost` to the interface above. Preserve CLI input precedence, explicit false values, negative token checks, no interactive stdin waits and stdout/stderr separation. Keep `--validate-catalog` standalone. Valid results including a blocked route exit 0. Semantic catalog check failures exit 1 with a JSON report. Usage, IO and parsing failures exit 2 with an actionable diagnostic.

### Assignment contract

Extend JSON `task` with `dimensions`, `selected_category`, `exact_category` (boolean), `premium_authorized` (boolean) and optional `previous_category` for an evidenced retry. Expose equivalent flags `--judgment`, `--reasoning`, `--uncertainty`, `--consequences`, `--selected-category`, `--exact-category`, `--premium-authorized` and `--previous-category`. Preserve `--work`, `--review`, risk and failure flags, usage, `constraints.models`, `model_source` and `efforts`. For example, use the following input with `--input -`.

```json
{"task":{"work":"coding","dimensions":{"judgment":"conventional","reasoning":"bounded","uncertainty":"known","consequences":"ordinary"}}}
```

| Field | Simple | Normal | Hard |
| --- | --- | --- | --- |
| judgment | mechanical | conventional | novel |
| reasoning | direct | bounded | complex |
| uncertainty | explicit | known | ambiguous |
| consequences | low | ordinary | high |

Classify the child's deliverable independently. Require a complete set when dimensions are supplied. An explicit Premium selection with user authorization routes only there and preserves the underlying assessment. Otherwise any Hard value or material risk wins, all four Simple values permit Simple, and everything else is Normal. Security and consequential reviews, material new risks, repeated reasoning failures, best-quality requests and prior important review misses set Hard at most. Preserve real risks in narrow tasks. A long diff, task name, parent category or count of files alone cannot raise the result. Verified plans, reproduction steps and references can reduce uncertainty. They never remove consequences or authorize tool actions.

For requests without dimensions, infer conservative defaults from old fields. Bounded work, bounded exploration and mechanical review imply Simple absent risk. Planning, execplan and security review imply Hard. Ordinary coding, substantive review and other routine work imply Normal. Preserve existing explicit minimum semantics for `--selected-tier` and `task.selected_tier` with Fast → Simple and Standard → Normal. Premium only with explicit authorization. Reject conflicting aliases and return an explained blocker for missing authorization or an exact-category request below the required minimum. Migrate every maintained caller now. Mark aliases deprecated in help and keep through this transition until a caller audit supports removal.

### Selection order and failures

1. Exclude retired and prohibited entries. Apply eligibility, family or allowlist, supported effort and required controls to every candidate. Retain unknown host availability as unverified and surface restrictions for the caller to check. Explicit-only requires one user-named ID tagged `exact`. No family, untagged list, price setting or permission for a category supplies that ID.
2. A specific user pin is authority for that one model alone. Preserve the base category and report any mismatch. It can use a permitted unassigned model. If its only membership is Premium, that exact request permits only the pinned ID, never the wider Premium pool. For multiple memberships prefer the classified membership, then the closest eligible placement. Use supplied effort when supported, else configured effort for that placement, or the classified default for an unassigned pin. No substitution. Keep an unknown ID blocked in the catalog result and preserve the existing separately evidenced host exception for a user-named uncatalogued ID only.
3. For automatic routes walk Simple → Normal → Hard from the effective minimum, or only the selected category for exact-category and authorized Premium requests. In each, take eligible chips in order. User effort precedes chip override and category default. Only an allowed explicit effort may satisfy a user constraint. `host_default` means omit the host effort argument and output null effort. Preserve effort requirements across fallbacks. Report incompatibilities without silently lowering effort.
4. Emit the first choice and ordered `fallbacks[]`. Each entry includes model, category, effort policy, effective reasoning effort, restrictions, unknowns and estimate. Deduplicate model plus effective effort (including host default). Keep `model`, `floor`, `tier`, `reason`, `route_available`, verification flags, `catalog_restrictions` and compatibility `fallback` (first or `"none"`) plus `fallback_restrictions`. Use canonical category names in results. Add `classification`, `category` and `effective_minimum` so a higher route never hides the original demand. For blocked routes include `diagnostics.effective_minimum` and ordered rejections. Preserve the unmodified CLI JSON in dispatch records.
5. Unavailability skips every entry for that model. An unsupported effort skips that combination. Environmental errors require repair. A demonstrated reasoning gap raises one category from the failed assignment's actual level, allowing the same model at higher effort. Reassess material new risk immediately. Context exhaustion seeks a compatible choice before raising the floor. Never fall through to a lower level or automatically enter Premium. Stop with a blocker on exhaustion, including Hard or Premium. A new assignment gets a fresh classification.

## Verification

The graph's `candidate-contract` and `candidate-valid` checks must cover the table, every route transition, omitted effort, pin mismatch, empty categories, policy exclusions, family restrictions, unknowns, independent multi-membership order, duplicate inputs, threshold equality, promotion dates and error streams. Compare order with and without token estimates. Add a positive control for each important rejection. The unchanged v1 script still passes its own suites before promotion. If any fact cannot be reconciled, name the affected model or request and preserve the last working bundle.
