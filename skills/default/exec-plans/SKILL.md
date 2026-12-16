---
name: exec-plans
description: Mandatory when creating, updating, or reviewing ExecPlans (`plan.md` + `plan.json` planning directories, `*exec-plan*`, `*ExecPlan*`, or multi-file architecture and refactor plans). Do not use for small single-file or trivial fixes. Load before inspecting or editing ExecPlan files.
---

# ExecPlans

Use this skill to design and maintain self-contained ExecPlan directories (default `brain/plans/<slug>/`) with `plan.md`, `plan.json` (Schema v1), optional `tasks/<task-id>.md`, and per-owner `receipts/`. Never generate or commit `STATUS.md`.

## References

- Read [schema.md](references/schema.md) when authoring or validating `plan.json` or receipt contracts.
- Read [outline.md](references/outline.md) when writing or reviewing `plan.md` or `tasks/<task-id>.md` briefs.

## Writing and Discussion

- Use simple, direct English throughout the plan, including headings, task briefs, review notes, and messages. Replace jargon with everyday words. Keep exact code names and any technical terms the reader needs, and explain unfamiliar terms where they first appear. Describe what the code does, what changes, and what someone will observe. Keep the details that explain how or why it works. Leave out buzzwords, unsupported promotional adjectives, and decorative adverbs.
- Challenge proposed strategies and asserted conclusions before endorsing them. When assessing an idea, lead with the most consequential flaw, missing evidence, or risk, even for a strong option. Explain the reasoning in your own words. Agree only where the available evidence withstands the strongest objection.
- Give specific feedback without flattery. Never call the user's input, correction, or decision "brilliant," "great," "smart," "correct," "perfect," "excellent," or "spot-on." When challenged or corrected, skip polite apologies and explain the revised reasoning or trade-off directly.

## Triage and Exploration

1. **Skip small work.** If the request is a trivial, single-file, or low-risk fix that does not need staged architecture or multi-task coordination, **Recommend direct implementation and stop after the recommendation. Leave files untouched.**
2. **Read design and setup guidance.** Before drafting any new or revised plan, read the `codebase-design` skill and, if present, `brain/principles.md` along with its linked principle notes in full. Read the project's README and any setup instructions it points to. Carry the required tool versions and setup steps into the plan.
3. **Explore in parallel.** After locating the affected modules in a multi-file codebase plan, activate `fan-out`. Before doing the detailed investigation yourself, launch two separate read-only `research` workers. Give one the affected code paths and the other tests, conventions, or another independent question. Launch both before waiting on either. Collect both results before proposing designs, even when product requirements are settled.

## Design and Authoring

1. **Complete the design review.** Compare 2-3 distinct architectural options against the repository's principles and deep-module boundaries. For every strategy proposed, including the user's preference and your own recommendation, identify its weakest assumption, overlooked case, or failure mode. State the strongest argument against it and use code, tests, or explicit assumptions to explain whether that objection holds. Send the options and objections to a fresh read-only `codebase-design` reviewer. Ask the reviewer to test those objections, find any you missed, and rank the options. Wait for the reviewer's ranking before choosing.
2. **Resolve consequential questions.** Ask the user only for unresolved product, scope, or trade-off decisions that code exploration cannot settle. Batch related questions (at most 4 per turn) and mark your recommendation on each. Do not leave open assumptions in the plan.
3. **Scaffold and author after the review returns.** With the completed ranking and any required user decisions in hand, run `<skill-dir>/scripts/execplan.py init <plan-dir> --title "<title>"` or update the existing plan. Write the entire plan for a novice developer opening the codebase for the first time. Use the outline to give them enough information to set up, make every change in order, verify it, and recover from a failed check without prior conversation or repository knowledge. In `plan.md`, record the ranking, rationale, and the critique's effect in `## Decision Log` using `DEC-NN` anchors. Put milestones, tasks, prerequisites, `write_scope`, `outputs`, `required_checks`, `decision_refs`, and `stop_condition` in `plan.json`. Add `tasks/<task-id>.md` only when a task needs deeper context.
4. **Isolate replacements.** For replacement or migration plans, populate the `replacement` object in `plan.json` with four distinct stages: optional `probes`, isolated `candidate` paths, a `comparison` task with at least one `local` check, and a `promotion` task (optionally gated by a milestone `manual` `approval_check_id`). Keep `original` paths (including dispatchers/entry points) out of every pre-promotion task's `write_scope`.

## Validation, Status, and Archival

1. **Validate every edit.** Run `<skill-dir>/scripts/execplan.py validate <plan-dir> --json` (add `--rev HEAD` for the plan checkout’s committed state). Then read back the saved plan and linked task briefs. Walk through the tasks in order as if you had just opened the repository. Compare the setup in the plan against the project instructions, including required tool versions. Check the exact edit locations, expected check results, and actions to take if a check fails. Find the signature of every new or changed entry point in the saved text. If the text says to add a function or method, it must give its name, inputs, and result. Replace jargon with a description of what the code does, or explain a necessary technical term the first time it appears. Fix each issue you find before finishing.
   - Trace external scan coverage before scaffolding. The scanned commit must already include every tracked deliverable the scan must cover. If requirements conflict, ask the owner which can change and wait before scaffolding or offering runnable steps. At execution, record the actual scanned commit ID, scan result, and durable evidence reference in the milestone receipt. Code-tree equivalence can preserve evidence through bookkeeping. Describe only the revision actually scanned as scanned. Reserve the accomplishment report for closeout and use the schema's existing equivalence exclusions.
2. **Check status on demand.** Run `<skill-dir>/scripts/execplan.py status <plan-dir>` when asked for progress. Add `--rev HEAD` for progress recorded in the plan checkout’s committed state.
3. **Extract durable lessons before archival.** Before archiving or deleting a completed plan, move reusable engineering lessons out of `plan.md` into durable project documentation or `brain/` guidance, verify the destination exists, and link it in `plan.md`.
