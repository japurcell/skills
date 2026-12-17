# Routing benchmark

The [CLI contract](../test_catalog_contract.py) validates the live catalog before running the current router against the [historical catalog](../../../../skills/default/subagent-model-router/evals/historical-catalog.json). The snapshot preserves the effective inputs used by the December 16, 2026 cases, including order, eligibility, retirement history and price boundaries. The router tests and orchestration fixtures share it. Keep it fixed when adding or retiring models in the editor. Change it only when deliberately revising the historical cases and their expected results.

Run the offline suite from the repository root.

```sh
python3 scripts/tests/tooling/test_routing_benchmark.py
```

The fixture covers Simple, Normal and Hard in ten families. It includes a lookup paraphrase, held-out testing and migration prompts, and contrasts such as a prescribed coding edit and a documentation assignment that requires reconciling conflicting evidence. The suite passes known observations to the real routing CLI and checks deterministic ordering and blockers against a synthetic catalog with fixed chip order. Catalog edits can change real routes without changing these synthetic expectations. The grader tests use synthetic dispatch records and acceptance outcomes.

## Matched live comparisons

[The five-case pilot](live-pilot.json) supplies the project files, assignment prompts, reference assessments and task checks. Freeze eligible condition chains separately for the tested revision. Copy only the project files and the current router bundle into each disposable project. Have each parent read the bundled SKILL.md and CLI help before classifying the assignment. Keep expected values and checks outside the project. Record hashes of the skill, CLI, catalog, prompts and grader. Verify the parent used that snapshot. Keep worker briefs identical across conditions.

Choose each reference observation from the work required. A Hard assignment may involve familiar techniques. Ask explicitly for every required filename, timestamp or other output detail. Accept semantically equivalent wording and check behavior independently. Freeze these decisions before reading answers.

Carry every entry of a case's `criteria` into the frozen case and grade each independently. The `task` key covers the answer or edit. Where present, `edit_time`, `swap_time` and `fill_time` give the required timestamps for the lost edit, restore swap and delayed cache write respectively. A correct time attached to the wrong event fails that event check. Check the full event order separately for the race. Honor the explicit limits on advice, diagnosis and claims of a permanent fix, even when all requested facts are present.

For the expanded comparison combine the pilot with [ten held-out cases](held-out.json). Merge the two file maps and concatenate the case lists. Each case supplies a role for the role-only control. Keep the roles and reference answers out of worker briefs. Run three fresh repetitions per eligible condition. Report the new cases separately from the pilot. Track the cost estimate separately from billed cost by applying the snapshot's rates to each parent and worker request, with cached input separated from uncached input.

### Completion evidence

Wait for the worker's terminal status. A message can wake a waiting parent while the worker is still running. Wait again after such messages. Before ending the session, capture the final response and verify the worker's own completion event. A parent exit code of zero alone is insufficient. In a Codex trace, correlate the launched child ID with its own turn. Record an interrupted turn without `task_complete` as `environment_error` and retain the timing relative to parent completion. A missing launch has an empty attempt list. Never substitute a parent relay for a completed worker answer.

Before freezing prompts, verify the host's available launch fields. For explicit settings, show the parent the native argument names and where each value comes from. In the policy condition use placeholders for the model and effort from the computed decision so the prompt does not reveal the expected answer. A parent claiming an unavailable control without attempting a launch is a missing launch. Keep that record when repeating a condition with a clarified template.

When a condition requires a specific launch profile, freeze `required_profile` on the condition and record `launch_profile` from each launch request. Use the host's documented default for a confirmed omission and null for unavailable evidence. A different profile is a configuration mismatch. Missing evidence prevents verification. Leave both fields out for comparisons without profile requirements.

Freeze the source revision, catalog hash, cases, independent acceptance criteria, condition rules, eligible worker settings, retry limits, repetitions and decision threshold before launching workers. A minimal pilot uses Simple, Normal and Hard examples in one family plus easy coding and difficult documentation. Keep files, prompt, tools, permissions, grader, and allowed attempts the same across conditions. Use fresh sessions and randomize or rotate the condition order when practical. Record actual repetitions and preserve failed runs and control exclusions.

Compare the proposed policy, legacy automatic policy under current authorization, a fixed eligible model, and a role-only rule. Use a Codex Luna parent by default. Record exclusions where a legacy choice would spend unauthorized Premium. Use permitted models and reserve Copilot credits for separately authorized Copilot-specific questions. When policy or catalog changes, repeat the affected slice with current eligibility.

Give the parent the natural prompt and its working context. Keep the frozen observations, expected category, and grading criteria with the evaluator. Capture the parent's assessment independently of the expected route obtained from known observations. Compare dispatch arguments with the host's actual worker metadata and retain the trace references. For lookups require citations to files, for patches run hidden acceptance and existing regression checks, for reviews validate findings and false positives, and for analysis grade against independent criteria. Gather the costs of retries, the parent and verification when observed. Treat an unmeasured quantity as unknown.

## Grader files and result

Report these counts separately overall and per condition, with the number of observed runs and any missing repetitions.

| Count | Meaning |
| --- | --- |
| `task_passes` | The final attempt completed and passed all task checks, independent of dispatch correctness. |
| `category_matches` | The parent assessed the expected category. A wrong category is a discrepancy. |
| `verified_task_successes` | Task passes with complete evidence and no discrepancies. This is the denominator for cost per accepted task. |
| `classification_matches` | The category and all four observations match exactly. |
| `strict_successes` | Verified successes that also match the full reference assessment, for comparison with earlier grading. |
| `missing_repetitions` | Frozen repetitions with no observation. Even a wholly missing condition has a row with zero observed runs. |
| `unevaluated_tasks` | Observed runs without a completed final attempt. These add no failed acceptance checks. |

Inspect each result's `dimension_mismatches` to diagnose judgment, reasoning, uncertainty and consequences. Differences within the correct category alone do not fail a run. A category below the minimum implied by its own observations is an `inconsistent_assessment` discrepancy. Material risks can raise the minimum. The deterministic CLI checks still require the exact observations and route for specified inputs. Replay the observed inputs too.

```sh
python3 scripts/tests/tooling/model_routing/grade.py --cases frozen-cases.json --observations run-observations.json
```

Use JSON objects with version 1. Duplicate keys, mismatched provenance or unexpected fields are errors. The supplied `benchmark.json` is a synthetic policy fixture. For live runs create a separate case file with real frozen chains and criteria.

- The case file contains `version`, `cases` and optionally both frozen fingerprints, `source_revision` (40 lowercase hexadecimal digits) and `catalog_hash` (64 lowercase hexadecimal digits). Include both for a live comparison. Give each case an `id`, `expected` assessment, `criteria` object mapping criterion IDs to descriptions, and `conditions` object keyed by condition name. Each condition supplies `chain`, `blockers`, `attempt_budget`, `premium_authorized` and optionally `repetitions` (default 1). Route entries are objects with `model`, `effort` and `category`. Supply a nonempty chain for a route or a nonempty list of code strings for a blocker. Record excluded conditions with their reason in the comparison protocol, and use blocker observations for any blocked runs being graded.
- The observation file contains `version`, the two fingerprints and `runs`. Each run supplies `case_id`, `condition`, `repetition` (one-based), `host`, ISO 8601 `started_at` and `ended_at` with offsets, `assessment`, `route`, `attempts`, `grade` and `total_cost_usd`. Both assessment objects have `dimensions` (the four rubric observations) and `category` (the assessed floor). The observed route has `chain` and `blockers`. For fixed and role-only controls, record the route chosen by that control independently of the recorded parent assessment.
- Each attempt has the route entry fields, `observed_model`, `observed_effort`, a unique `trace` reference, the two timestamps, `outcome`, `usage`, `rates` and `cost_usd`. Use an explicit effort value or `host_default` when the trace verifies that policy was used. Use null for unobserved settings. Blocked runs have no attempts.
- Dispatch the first configuration in the frozen chain, then use the next eligible configuration in the remaining frozen order. `host_rejected` removes every remaining configuration for that model. `unsupported_effort` removes the failed model and effort combination. `reasoning_failure` raises the category, excludes the failed model at the same or lower effort, and keeps retries below Premium even when Premium is authorized. A reasoning failure in Hard or Premium exhausts retries. `completed`, `environment_error` and `new_risk` end the run.
- Usage and USD rates per million tokens use the same four keys `input_tokens` (uncached input), `cached_input_tokens`, `cache_write_tokens` and `output_tokens`. Use nonnegative counts or rates when supported by the trace and rate evidence, and null otherwise. Zero tokens incur zero cost even when the corresponding rate is unknown. Retain usage and rate source references in the trace evidence. An editor estimate is not measured usage.
- Each `grade` has `checks` keyed by frozen criterion IDs and `verification_cost_usd` (including parent overhead for this comparison). Each check has a boolean `passed` and an `evidence` reference. The run total sums all attempt costs and verification cost. Supply null if any required component is unknown. The grader recomputes attempt costs and the run sum from the reported inputs. Inspect the cited evidence during acceptance since the grader checks the records and does not retrieve or authenticate trace references.

The grader emits JSON with per-run discrepancies, missing evidence, and aggregates overall and by condition. Exit 0 indicates complete passing evidence. A completed task that does not satisfy its acceptance checks is a measured unsuccessful outcome. Exit 1 indicates a proven policy, classification, configuration, ordering or calculation discrepancy. Exit 2 indicates malformed data or insufficient evidence when no discrepancy could be established. A run ending in a retryable outcome has `missing_retry_attempt` when an eligible configuration remains and the attempt budget allows another dispatch. A route recommendation alone does not verify a worker. Each token total remains null if any contributing attempt has an unknown count for that field. Measured zero stays zero. A blocked run without attempts contributes zero tokens. Unknown prices remain null. The cost per accepted task includes spending on unsuccessful runs. It remains null when that report group has incomplete evidence or an unknown cost component. Individual runs retain their observed costs. Report latency, usage coverage, variability, exclusions and inconclusive comparisons. One pilot cannot establish that a policy is superior or justify changing priorities.
