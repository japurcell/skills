---
name: subagent-model-router
description: Select a subagent model and effort for an assignment using the ordered model catalog. Use for child dispatch, reuse and retries.
compatibility: Requires python3
---

Load these instructions and read `python3 <skill-root>/scripts/route.py --help` once per session. Run the CLI before every assignment, including reuse. Preserve the complete CLI JSON verbatim in dispatch records, including the full reason and any blocker diagnostics. Keep routing metadata out of worker briefs.

Assess the child's deliverable independently of the parent. Supply all four observations when using explicit dimensions.

| Observation | Simple | Normal | Hard |
| --- | --- | --- | --- |
| Judgment | mechanical | conventional | novel |
| Reasoning | direct | bounded | complex |
| Uncertainty | explicit | known | ambiguous |
| Consequences | low | ordinary | high |

Use `--judgment`, `--reasoning`, `--uncertainty` and `--consequences`. Any Hard observation or material risk calls for Hard. All four Simple observations permit Simple. Other assignments are Normal. A bounded lookup with exact paths, a direct check and low consequences is Simple even inside a difficult plan. A consequential security review is Hard even over one hunk. Verified steps and references can reduce uncertainty while the consequences still apply. File count alone changes neither.

Use `--selected-category` for an explicit minimum and add `--exact-category` to restrict the chain to that category. Premium requires explicit user authorization via `--premium-authorized` with `--selected-category Premium`. The original assessment stays in the result. Chip order sets priority. Token estimates report cost for the chosen order.

## Review classification

Set `task.review` to `mechanical` for readily verified nonsemantic edits, `substantive` for behavior, tests, guards or meaningful refactoring, or `security` for security-sensitive review.

Authentication, authorization, secrets, credentials, cryptography and trust boundaries warrant `security_sensitive`. Serious correctness, subtle concurrency, cache consistency and false-pass risks warrant `high_stakes`. Use `unusually_difficult` for difficult reasoning across large or highly connected codebases. File count alone establishes no risk. Flag repeated reasoning failures and explicit best-quality requests.

## Dispatch controls

Use `--model-source exact` only for a single ID named by the user. That pin can select an eligible model outside the assessed category or from the unassigned inventory. Preserve the assessment and any mismatch. Never substitute for a pin. For a family constraint, use `--model-source family` and pass only evidenced members. Report unresolved membership. Untagged model lists are allowlists.

Never launch Gemini Argon, Hydrogen or Carbon. Claude Fable and GPT Astra require a user-named exact ID. For an uncatalogued exact ID only, preserve the blocked CLI result and separately document evidence for required effort and host controls before dispatch.

Check host availability, plan, surface, admin and special conditions for each entry. An eligible model absent from an advisory host list may be tried once if availability is unknown. A known unavailable model is skipped. Try the primary and every eligible entry in `fallbacks[]` in returned order. Read `fallbacks[]` for the full chain. Record the model, actual effort or omission, profile and outcome of each attempt separately from the untouched JSON. Omit the effort argument when `effort_policy` is `host_default`. Enforce explicit effort and the requested profile. Reuse only a confirmed idle worker with useful context, the same model and profile, and the same explicit effort or original omission. On Copilot, `task.agent_type` sets the profile and `name` labels the instance.

Model unavailability skips all entries for that ID. An unsupported effort skips only that combination. Repair environment failures. For an evidenced reasoning failure, reroute the same assignment with its failed category as `--previous-category`. The router may raise the minimum one category. Reassess new material risk immediately. For exhausted context try a compatible context before raising the minimum. Preserve user constraints and exact-category boundaries. Stop at exhaustion or when required controls are missing. Report the complete blocker, including the effective minimum and ordered rejections when present.

## Catalog maintenance

Review one record per exact ID and one ordered chip list per category in [catalog.json](reference/catalog.json). A chip inherits its category effort unless it has a supported override. Unplaced active models are unassigned. Preserve independent memberships, family restrictions and effort-specific eligibility. Verify live availability, deployment restrictions and retirement against dated sources, and verify IDs and effort options with runtime evidence. Refresh stale sources before declaring absence. Keep relevant retirements even if price rows survive. Restore verified models unassigned.

Reconcile USD rates, thresholds, cache charges, validity periods and legacy annual-plan multipliers. Leave unknown prices unknown. Treat a supported successor as a suggestion for review. Accept changes to ordering and policy deliberately. Validate the resulting catalog with `python3 <skill-root>/scripts/route.py --validate-catalog`.
