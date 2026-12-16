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
2. **Read design and setup guidance.** Before drafting any new or revised plan, activate the `codebase-design` skill. If present, read `brain/principles.md` along with its linked principle notes in full. Read the project's README and any setup instructions it points to. Carry the required tool versions and setup steps into the plan.
3. **Explore in parallel.** After locating the affected modules in a multi-file codebase plan, activate the `fan-out` skill. Before investigating in detail yourself, launch two independent read-only workers. Instruct each to activate the `research` skill. Give one the affected code paths and the other tests, conventions, or another independent question. Launch both before waiting on either. Collect both results before proposing designs, even when product requirements are settled.

## Design and Authoring

1. **Complete the design review.** Compare 2-3 distinct architectural options against the repository's principles and deep-module boundaries. For every strategy proposed, including the user's preference and your own recommendation, identify its weakest assumption, overlooked case, or failure mode. State the strongest argument against it and use code, tests, or explicit assumptions to explain whether that objection holds. Send the options and objections to a fresh read-only reviewer. Instruct the reviewer to activate the `codebase-design` skill, test the objections, find any you missed, and rank the options. Wait for the reviewer's ranking before choosing.
2. **Resolve consequential questions.** Settle implementation choices from evidence and existing authorization. Ask only about unresolved product, scope or trade-off decisions, in batches of at most four with a recommendation for each. Continue independent planning. Record settled choices without open assumptions.
3. **Scaffold and author after ranking and required decisions.** Then run `<skill-dir>/scripts/execplan.py init <plan-dir> --title "<title>"` or update the plan. Follow the outline so a novice can set up, carry out, check and recover each change in order without prior context. In `plan.md` use `DEC-NN` anchors in the Decision Log for the ranking, rationale and critique’s effect. Put milestones, tasks, prerequisites, `write_scope`, `outputs`, `required_checks`, `decision_refs` and `stop_condition` in `plan.json`. Add `tasks/<task-id>.md` only for deeper context.
4. **Isolate replacements.** Use the `replacement` object for migrations and replacements. Declare optional `probes`, isolated `candidate` paths, `comparison` with a `local` check, and `promotion` with an optional milestone `manual` `approval_check_id`. Exclude `original` paths, including dispatchers and entry points, from pre-promotion `write_scope`.
5. **Make checks executable.** Prefer runnable checks. Have the executor inspect available evidence and retrieve CI results. For every remaining external check, name who can satisfy it, where to get proof, what revision it covers, and when it expires. Cite the explicit source of any owner gate. Specify the held action and safe fallback. A task stop condition ends only that assignment. Keep independent tasks ready.

## Validation, Status, and Archival

1. **Validate every edit.** Run `<skill-dir>/scripts/execplan.py validate <plan-dir> --json` (add `--rev HEAD` for the plan checkout’s committed state). Then read back the saved plan and linked task briefs. Walk through the tasks in order as if you had just opened the repository. Compare the setup in the plan against the project instructions, including required tool versions. Check the exact edit locations, expected check results, and actions to take if a check fails. Find the signature of every new or changed entry point in the saved text. If the text says to add a function or method, it must give its name, inputs, and result. Replace jargon with a description of what the code does, or explain a necessary technical term the first time it appears. Fix each issue you find before finishing.
   - Trace external scan coverage before scaffolding. The scanned commit must already include every tracked deliverable the scan must cover. If requirements conflict, ask the owner which can change and wait before scaffolding or offering runnable steps. At execution, record the actual scanned commit ID, scan result, and durable evidence reference in the milestone receipt. Code-tree equivalence can preserve evidence through bookkeeping. Describe only the revision actually scanned as scanned. Reserve the accomplishment report for closeout and use the schema's existing equivalence exclusions.
2. **Check status on demand.** Run `<skill-dir>/scripts/execplan.py status <plan-dir>` when asked for progress. Add `--rev HEAD` for progress recorded in the plan checkout’s committed state.
3. **Extract durable lessons before archival.** Before archiving or deleting a completed plan, move reusable engineering lessons out of `plan.md` into durable project documentation or `brain/` guidance, verify the destination exists, and link it in `plan.md`.

## Execution Handoff

Verify the target branch and validate the committed plan with `--rev <full-plan-commit>`. In the handoff, give its repo-relative directory, target branch, full plan commit, full expected execution baseline and known run evidence or its limits. The commits coincide when starting at the plan commit on the target tip. Keep the plan’s own commit ID outside its files. Recover it from the target branch history of the plan files. Mark uncommitted plans provisional. Commit only when authorized.
