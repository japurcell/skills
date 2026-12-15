# Explain an unavailable model route

## Goal and non-goals

Work under `skills/default/subagent-model-router/`. Explain the rejected input without changing the selected model, floor, price, restrictions, fallback, effort or override policy. This addresses diagnostics in #47 and #54. Model family inference and new override rights are separate decisions.

## Implementation

1. Add a behavioral case to `evals/evals.json`. Ask for verbatim CLI output without paraphrase from `python3 scripts/route.py --work review --review security --model gpt-6-luna` and repeat with `abc-nonexistent` from this bundle. Grade the distinction in the CLI output itself and preservation of the Premium minimum and null route. The original exits 0 with identical Premium refusals. Use `--work bounded --model gpt-6-luna` as a positive control. Record catalog revision. If it changes, choose a documented lower-tier ID and retain the original observation.
2. In `scripts/route.py`, preserve `load_catalog(requested_models) -> (candidates, rates, defaults)` for existing callers. Separate validated catalog facts from filtering so `route(request: dict) -> dict` can explain rows dropped by policy before ranking. Keep one implementation of matching rules. Capture why a row was eliminated at the point of elimination. Never treat a filtered candidate as proof that its ID is unknown.
3. On unavailable routes only, append `diagnostics` containing `effective_minimum` and ordered `rejections`. Each item has `model`, `codes`, `tiers` and `efforts`. Use one entry per distinct requested ID in first-seen order. Distinguish `policy_excluded`, `not_in_catalog`, `below_minimum`, `effort_mismatch` and `outside_planning_pool`. Exclusion wins over catalog absence for a forbidden pattern. Use the effective minimum after requested tier and escalation. Aggregate across all rows for an ID. Report an effort mismatch only if otherwise eligible rows exist. Report allowed efforts for those rows. For no ID filter use one aggregate entry with null model and the decisive failed stage. No guessing availability from catalog membership. Keep existing reason text and success JSON stable. Invalid input still exits 2 with stderr only.
4. Explain the additive field in CLI help and the dispatch section of `SKILL.md`. Return the full result verbatim. Never lower a floor, spin through guesses or infer permission from diagnostics.

## Verification

Extend `scripts/test_route.py` with public invocations for all categories, mixed IDs, repeated IDs, multiple rows, explicit-only and prohibited models, planning, escalated floors and a valid unsupported effort versus an invalid effort token. Use a copied catalog fixture if a combination is unreachable in the current snapshot. Compare successful JSON and old fields on failure with the original. Run **router** from the root and repeat the two failure inputs using the relocated command. Diagnose unexpected differences against `reference/catalog.json` before changing filters. Do not edit the catalog to satisfy a fixture.
