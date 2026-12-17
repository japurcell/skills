---
name: subagent-model-router
description: Select a subagent model and effort for an assignment using the ordered model catalog. Use for child dispatch, reuse and retries.
compatibility: Requires python3
---

Read these instructions and run `python3 <skill-root>/scripts/route.py --help` once per session. Route every assignment before dispatch, including reuse. Record complete CLI JSON verbatim with reasons and blocker diagnostics. Keep routing metadata out of worker briefs.

Assess the child's deliverable independently of its parent. Supply all four observations together when evidenced. For sparse requests use CLI work defaults. Low risk alone cannot override planning’s complex reasoning default.

| Observation | Simple | Normal | Hard |
| --- | --- | --- | --- |
| `--judgment` | mechanical | conventional | novel |
| `--reasoning` | direct | bounded | complex |
| `--uncertainty` | explicit | known | ambiguous |
| `--consequences` | low | ordinary | high |

Any Hard observation or material risk requires Hard. All four Simple permit Simple. Otherwise use Normal. Rate dimensions independently. Verified steps can reduce uncertainty without reducing consequences. File count alone establishes neither.

- A low-risk exact-path lookup or literal log quote is direct and Simple even within a difficult plan. Tracing documented transformations, including multistep formatting, event-to-request mapping or reconciling logs by known offsets, requires bounded reasoning and normally merits Normal.
- Ask what could go wrong if someone relies on the answer. Reconstructing overlapping writes and preventing lost updates warrants Hard even with known ordering. A consequential one-hunk security review also warrants Hard.
- Conflicting documentation and observed behavior make operational guarantees ambiguous. Advice risking data loss or restored revoked access has high consequences. Either warrants Hard even for one familiar runbook step.

`--selected-category` sets a minimum. Add `--exact-category` to restrict the chain. Premium requires explicit user authorization, `--premium-authorized` and `--selected-category Premium`. Preserve the original assessment. Chip order determines priority. Token estimates price that order.

## Review classification

Set `task.review` to `mechanical` for easily verified nonsemantic edits, `substantive` for behavior, tests, guards or meaningful refactoring, or `security` for security-sensitive review.

Flag authentication, authorization, secrets, credentials, cryptography and trust boundaries as `security_sensitive`. Flag serious correctness, subtle concurrency, cache consistency and false-pass risks as `high_stakes`. Use `unusually_difficult` for difficult reasoning across large or highly connected codebases. Flag repeated reasoning failures and explicit best-quality requests.

## Dispatch controls

Reserve `--model-source exact` for one ID explicitly requested by the user. A scheduler restriction is an allowlist. Eligible pins may be outside the assessed category or unassigned. Record mismatches. Never substitute. Family requests use `--model-source family` even with one evidenced member. Pass only evidenced IDs and report unresolved membership. Untagged lists are allowlists.

Never launch Gemini Argon, Hydrogen or Carbon. Claude Fable and GPT Astra require user-named exact IDs. Only for an uncatalogued exact ID, preserve the blocked result and separately document required effort and host control evidence before dispatch.

Try the primary then all eligible `fallbacks[]` in returned order. Check availability, plan, surface, admin and special conditions per entry. Try unknown availability despite advisory omission once. Skip known unavailable models.

Before launch extract model and effort together from the chosen entry. IDs can repeat at different efforts. For the primary use `python3 -c 'import json; d=json.load(open("decision.json")); print(d["model"], d["reasoning_effort"], d["effort_policy"])'` on the saved result. Match `agent_type` to the requested profile and `reasoning_effort` to that entry. For `effort_policy` of `host_default`, omit effort. On Copilot, `task.agent_type` sets profile and `name` labels the instance. Record each actual model, effort or omission, profile and outcome separately from raw JSON. Wait past progress messages for final completion. Reuse only confirmed idle workers with useful context, identical model, profile and explicit effort or original omission.

- Unavailable model excludes that ID. Unsupported effort excludes only that combination. Repair environment failures.
- After evidenced reasoning failure reroute the same assignment with its failed category as `--previous-category`. The minimum may rise one category. Reassess new material risk immediately. For context exhaustion try compatible context before escalation.
- Preserve user constraints and exact-category boundaries. Stop on exhaustion or missing required controls. Report the complete blocker including effective minimum and ordered rejections when present.

## Catalog maintenance

Review [catalog.json](reference/catalog.json) for one record per exact ID and one ordered chip list per category. Chips inherit category effort unless a supported override applies. Preserve independent memberships, family restrictions and effort-specific eligibility. Unplaced active models are unassigned.

Verify availability, deployment restrictions and retirement against dated sources, IDs and efforts against runtime evidence. Refresh stale sources before declaring absence. Retain retirements despite surviving price rows. Restore verified models unassigned.

Reconcile USD rates, thresholds, cache charges, validity periods and legacy annual-plan multipliers. Keep unknown prices unknown. Review suggested successors. Decide ordering and policy changes explicitly. Run `python3 <skill-root>/scripts/route.py --validate-catalog`.
