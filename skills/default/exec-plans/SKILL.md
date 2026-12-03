---
name: exec-plans
description: Mandatory when creating, updating, or reviewing ExecPlans (`plan.md` + `plan.json` planning directories, `*exec-plan*`, `*ExecPlan*`, or multi-file architecture and refactor plans). Do not use for small single-file or trivial fixes. Load before inspecting or editing ExecPlan files.
---

# ExecPlans

Use this skill to design and maintain self-contained ExecPlan directories (default `brain/plans/<slug>/`) with `plan.md`, `plan.json` (Schema v1), optional `tasks/<task-id>.md`, and per-owner `receipts/`. Never generate or commit `STATUS.md`; derive status on demand with `<skill-dir>/scripts/execplan.py status`.

## References

- Read [schema.md](references/schema.md) when authoring or validating `plan.json` or receipt contracts.
- Read [outline.md](references/outline.md) when drafting `plan.md` or optional `tasks/<task-id>.md` briefs.

## Triage and Exploration

1. **Skip small work.** If the request is a trivial, single-file, or low-risk fix that does not need staged architecture or multi-task coordination, **Recommend direct implementation and stop after the recommendation. Leave files untouched.**
2. **Load design guidance first.** Before drafting any new or revised plan, read the `codebase-design` skill and, if present, `brain/principles.md` along with its linked principle notes in full.
3. **Explore in parallel.** After locating the affected modules in a multi-file codebase plan, activate `fan-out`. Before doing the detailed investigation yourself, launch two separate read-only `research` workers. Give one the affected code paths and the other tests, conventions, or another independent question. Launch both before waiting on either. Collect both results before proposing designs, even when product requirements are settled.

## Design and Authoring

1. **Complete the design review.** Compare 2-3 distinct architectural options against the repository's principles and deep-module boundaries. Send them to a fresh read-only `codebase-design` reviewer. Keep the options in the worker brief and wait for the reviewer's returned ranking. Choose the design with that evidence in hand.
2. **Resolve consequential questions.** Ask the user only for unresolved product, scope, or trade-off decisions that code exploration cannot settle. Batch related questions (at most 4 per turn) and mark your recommendation on each. Do not leave open assumptions in the plan.
3. **Scaffold and author after the review returns.** With the completed ranking and any required user decisions in hand, run `<skill-dir>/scripts/execplan.py init <plan-dir> --title "<title>"` or update the existing plan. In `plan.md`, record the ranking, rationale, and the critique's effect in `## Decision Log` using `DEC-NN` anchors. Keep the rest focused on context, architecture, interfaces, and recovery. Put milestones, tasks, prerequisites, `write_scope`, `outputs`, `required_checks`, `decision_refs`, and `stop_condition` in `plan.json`. Add `tasks/<task-id>.md` only when a task needs deeper context.
4. **Isolate replacements.** For replacement or migration plans, populate the `replacement` object in `plan.json` with four distinct stages: optional `probes`, isolated `candidate` paths, a `comparison` task with at least one `local` check, and a `promotion` task (optionally gated by a milestone `manual` `approval_check_id`). Keep `original` paths (including dispatchers/entry points) out of every pre-promotion task's `write_scope`.

## Validation, Status, and Archival

1. **Validate every edit.** Run `<skill-dir>/scripts/execplan.py validate <plan-dir> --json` (and `--rev HEAD` when checking committed state) and fix every error before finishing.
2. **Check status on demand.** Run `<skill-dir>/scripts/execplan.py status <plan-dir>` whenever progress is requested.
3. **Extract durable lessons before archival.** Before archiving or deleting a completed plan, move reusable engineering lessons out of `plan.md` into durable project documentation or `brain/` guidance, verify the destination exists, and link it in `plan.md`.
