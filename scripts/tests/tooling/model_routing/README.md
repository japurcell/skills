# Routing benchmark

Run the offline suite from the repository root.

```sh
python3 scripts/tests/tooling/test_routing_benchmark.py
```

The fixture covers Simple, Normal and Hard in ten families. It includes a lookup paraphrase, held-out testing and migration prompts, and contrasts such as a prescribed coding edit and a documentation assignment that requires reconciling conflicting evidence. The suite passes known observations to the real routing CLI and checks deterministic ordering and blockers against a synthetic catalog with fixed chip order. Catalog edits can change real routes without changing these synthetic expectations. The grader tests use synthetic dispatch records and acceptance outcomes.

## Matched live comparisons

Freeze the source revision, catalog hash, cases, independent acceptance criteria, condition rules, eligible worker settings, retry limits, repetitions and decision threshold before launching workers. A minimal pilot uses Simple, Normal and Hard examples in one family plus easy coding and difficult documentation. Keep files, prompt, tools, permissions, grader, and allowed attempts the same across conditions. Use fresh sessions and randomize or rotate the condition order when practical. Record actual repetitions and preserve failed runs and control exclusions.

Compare the proposed policy, legacy automatic policy under current authorization, a fixed eligible model, and a role-only rule. Use a Codex Luna parent by default. Record exclusions where a legacy choice would spend unauthorized Premium. Use permitted models and reserve Copilot credits for separately authorized Copilot-specific questions. When policy or catalog changes, repeat the affected slice with current eligibility.

Give the parent the natural prompt and its working context. Keep the frozen observations, expected category, and grading criteria with the evaluator. Capture the parent's assessment independently of the expected route obtained from known observations. Compare dispatch arguments with the host's actual worker metadata and retain the trace references. For lookups require citations to files, for patches run hidden acceptance and existing regression checks, for reviews validate findings and false positives, and for analysis grade against independent criteria. Gather the costs of retries, the parent and verification when observed. Treat an unmeasured quantity as unknown.

## Grader files and result

```sh
python3 scripts/tests/tooling/model_routing/grade.py --cases frozen-cases.json --observations run-observations.json
```

Use JSON objects with version 1. Duplicate keys, mismatched provenance or unexpected fields are errors. The supplied `benchmark.json` is a synthetic policy fixture. For live runs create a separate case file with real frozen chains and criteria.

- The case file contains `version`, `cases` and optionally both frozen fingerprints, `source_revision` (40 lowercase hexadecimal digits) and `catalog_hash` (64 lowercase hexadecimal digits). Include both for a live comparison. Give each case an `id`, `expected` assessment, `criteria` object mapping criterion IDs to descriptions, and `conditions` object keyed by condition name. Each condition supplies `chain`, `blockers`, `attempt_budget`, `premium_authorized` and optionally `repetitions` (default 1). Route entries are objects with `model`, `effort` and `category`. Supply a nonempty chain for a route or a nonempty list of code strings for a blocker. Record excluded conditions with their reason in the comparison protocol, and use blocker observations for any blocked runs being graded.
- The observation file contains `version`, the two fingerprints and `runs`. Each run supplies `case_id`, `condition`, `repetition` (one-based), `host`, ISO 8601 `started_at` and `ended_at` with offsets, `assessment`, `route`, `attempts`, `grade` and `total_cost_usd`. Both assessment objects have `dimensions` (the four rubric observations) and `category` (the assessed floor). The observed route has `chain` and `blockers`. For fixed and role-only controls, record the route chosen by that control independently of the recorded parent assessment.
- Each attempt has the route entry fields, `observed_model`, `observed_effort`, a unique `trace` reference, the two timestamps, `outcome`, `usage`, `rates` and `cost_usd`. Use an explicit effort value or `host_default` when the trace verifies that policy was used. Use null for unobserved settings. Outcomes are `completed`, `host_rejected`, `unsupported_effort`, `environment_error`, `reasoning_failure` and `new_risk`. The attempts list records the ordered prefix of eligible configurations dispatched against the frozen chain. Blocked runs have no attempts.
- Usage and USD rates per million tokens use the same four keys `input_tokens` (uncached input), `cached_input_tokens`, `cache_write_tokens` and `output_tokens`. Use nonnegative counts or rates when supported by the trace and rate evidence, and null otherwise. Zero tokens incur zero cost even when the corresponding rate is unknown. Retain usage and rate source references in the trace evidence. An editor estimate is not measured usage.
- Each `grade` has `checks` keyed by frozen criterion IDs and `verification_cost_usd` (including parent overhead for this comparison). Each check has a boolean `passed` and an `evidence` reference. The run total sums all attempt costs and verification cost. Supply null if any required component is unknown. The grader recomputes attempt costs and the run sum from the reported inputs. Inspect the cited evidence during acceptance since the grader checks the records and does not retrieve or authenticate trace references.

The grader emits JSON with per-run discrepancies, missing evidence, and aggregates overall and by condition. Exit 0 indicates complete passing evidence. A completed task that does not satisfy its acceptance checks is a measured unsuccessful outcome. Exit 1 indicates a proven policy, classification, configuration, ordering or calculation discrepancy. Exit 2 indicates malformed data or insufficient evidence when no discrepancy could be established. A route recommendation alone does not verify a worker. Unknown prices remain null. The cost per accepted task includes spending on unsuccessful runs and is unknown when any component is missing. Report latency, usage coverage, variability, exclusions and inconclusive comparisons. One pilot cannot establish that a policy is superior or justify changing priorities.
