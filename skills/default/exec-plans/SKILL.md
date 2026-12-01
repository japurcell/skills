---
name: exec-plans
description: Mandatory when creating or modifying any 'exec-plan', 'ExecPlan', 'execution plan', '*ExecPlan*.md', or '*exec-plan*.md' file. Use for new features, multi-file refactors, or architectural changes - not small fixes. Load before inspecting or editing ExecPlan files.
---

# Execution Plans (ExecPlans)

An ExecPlan is a working contract for a feature or other multi-step change. Give a novice the purpose, actions, observable acceptance, evidence, and current state needed at each checkpoint.

## Triage Complexity

Read this skill in full before inspecting or editing an ExecPlan. Before planning, decide whether a plan is useful.

**Trivially small (1-2 files, obvious approach):** Tell the user to implement directly without a plan, then stop.

**Plan needed:** The change spans 3+ files, introduces architecture, has unresolved scope or cross-cutting decisions, presents consequential alternatives that need a user choice, or the user requests a plan. Continue to [Read before drafting](#read-before-drafting).

## Read before drafting

Before choosing a design or drafting a plan, activate `codebase-design`. For each plan, personally read its skill, this skill, its [annotated outline](references/outline.md), applicable project planning instructions, `brain/principles.md`, and every principle linked from its index in full. Prior approval does not replace these reads. If output is clipped or summarized, retrieve the missing text. A reviewer's summary leaves the read incomplete.

Adapt the outline to the project. Cite the governing principles by name in the plan overview. Resolve ordinary choices from available evidence and record the choice and rationale. Close gaps in behavior, scope, edge cases, data shapes, errors, non-goals, and acceptance. Ask the user only about consequential unresolved decisions. Batch up to four related questions, use structured choices when available, and recommend an option. Stop for the answer unless the user delegates the decision.

## Before implementation

Save the plan at the requested path, the project convention, or `brain/plans/<feature-slug>/ExecPlan.md`. During planning, delegate factual lookups and obtain a fresh design critique for every architectural choice. The saved-plan gate below applies only before implementation edits or implementation-task dispatch, including a baseline trial. Confirm the saved plan records each architectural choice's alternatives, fresh reviewer ranking and rationale, remaining decisions, and each ready task's prerequisites and their evidence, owner, inputs, outcome, how acceptance will be shown, and stopping point. Brief workers only on ready assignments; withhold blocked later work until ready.

Then proceed through authorized work without routine approval pauses. Resolve ordinary implementation choices within scope; honor explicit stops, owner actions, and approvals. Record blockers and continue independent work. Follow the project commit process.

## Gather Context with Subagents

During planning, activate `delegate-to-subagents` and dispatch every factual lookup, including background context. Send explorers to map affected code, architecture, conventions, dependencies, types, tests, and infrastructure. In each external researcher’s brief, require activation of `research`. Dispatch independent inquiries in parallel. Continue decisions and work that do not depend on their answers. Ask the user only for facts agents cannot discover.

## Size and reading scope

Start with one Markdown file. At creation and each implementation checkpoint, measure the entry and changed files on routine reading paths in bytes. Keep one file at or below 12 KiB (12,288 bytes); do not create a sibling directory just for being at the limit. Split files over the limit, including an oversized existing plan at its first resumed checkpoint. Skip conversion when only recording completion remains.

For a split plan, keep the entry path and create a sibling directory named for the file stem. Put the following in the entry itself:

- Objective, governing constraints, next authorized action, owner, and direct assignment links.
- Decisions governing that action, each linked to its supporting detail.
- For every milestone, status, acceptance (met or not met), dependencies, and any blocker with the person who can clear it.

Keep the full open-task index in the entry while it fits. When it grows too large, move task IDs, states, prerequisite edges, and links to their owning milestones. Group larger indexes behind bounded linked pages.

Each milestone page holds that milestone's contract, tasks, granular Progress, decisions, and integration proof. Before dispatch, give each independently assigned task its own linked task page; other tasks may stay under milestone headings while they fit. Each task page holds its active assignment, prerequisites and evidence, inputs, current design context, outcome, acceptance evidence, and stopping boundary. Link the assignment directly to the decision and prerequisite heading anchors it needs. Moving history alone does not split an active assignment. Workers read the entry, their assignment, and its explicit prerequisites, and update only their assigned plan file. The parent updates shared status, dependencies, and next action at checkpoints.

Extract tasks from an oversized milestone. Move accumulated evidence or history out of an oversized task while retaining its current assignment, instructions, acceptance criteria, and concise proof. If active instructions still exceed the limit, split independently verifiable steps or link the specific contract sections they require. Before removing original detail, verify that each open task, decision, acceptance criterion, and unique piece of evidence has a retained home. Keep active instructions and current evidence inline.

After restructuring, measure the resulting entry and every routine-read file. Resolve links and heading fragments against their final locations and check prerequisite consistency. Verify that the entry alone gives the next action and owner and each worker can execute and validate using only the entry, assignment, and cited prerequisites. Repeat until all routine-read files fit.

## Write a self-contained plan

Start with the user benefit and observable outcome. Give a novice current project context, assumptions, terms, relevant files and interfaces, environment details, safe recovery, and required commands with expected results. External links may supplement, not replace, current requirements.

Use headings such as `### Milestone 1: ...`, not `Milestone M1`. Each starts with:

    Status: done | in progress | open
    Acceptance: met | not met

Use `open` for work awaiting owner approval or external results. Use `in progress` only while work is underway. A milestone describes the work, an independently useful outcome, and acceptance evidence. It can contain several tasks. Tasks are independently assignable, with prerequisites, design context, inputs, outcome, acceptance evidence, and a stop. Before dispatch, assess behavioral scope, unresolved decisions, coupled state, and acceptance effort. Split independent behaviors and keep coupled correctness rules together. Resolve design uncertainties in bounded decision or feasibility tasks before dependent implementation. Name repository-relative files, functions and signatures, and new files. Explain affected components. State environment assumptions and give reasonable alternatives when steps or results vary across supported environments.

Make steps repeatable. Explain how to detect and recover from partial failures, including safe retries and backups or fallbacks for destructive work. Keep established behavior available until its replacement meets acceptance. For difficult inseparable work, state the risks and affected entry points; keep coupled correctness rules and necessary negative cases together.

### Collaborate on the architecture

For each architectural decision, trace every affected system and sketch 2-3 designs with types, signatures, and module boundaries. Before choosing, dispatch a fresh read-only reviewer during planning, even if another coordinator owns implementation. Have them activate `codebase-design` and critique, grade, and rank each design. For replacements, include the working implementation, candidate, comparison, and promotion task in the brief.

Have the reviewer grade state ownership, duplicated ways to perform a task, and required caller knowledge. Favor one owner, one way per task, and simple callers. Ask the user to choose if the best design remains unclear. Record alternatives, ranking, and its influence in the Decision Log. If review is unavailable, record the blocker.

### Redesign check

For changes to existing code, ask: “If building from scratch for this requirement, what would we build?” Redesign coherently rather than bolting on changes.

## Validation and observable acceptance

Define each milestone's observable outcome, acceptance evidence, and any correctness invariants shared across tasks. Keep decisive outputs and current observed results in this section, including earlier checkpoints; do not only refer to another section. Reuse results that cover the accepted behavior on the matching integrated revision and relevant platform or configuration. Component results prove only component behavior; require integrated evidence when acceptance depends on combined behavior.

A command is mandatory only when the user, repository instructions, or accepted plan makes it part of acceptance. Otherwise, leave extra checks to the implementer. For required commands, record invocation, working directory, expected result, and failure meaning. Give inputs, outputs, and error cases as needed; compilation proves only that code builds. Separate expectations from observed evidence. If required proof is unavailable, name the owner action or result still pending and state when no external result is available. Leave acceptance open and continue independent work. Keep evidence concise and link full logs only when useful.

## Required living sections

Every plan has `Purpose / Big Picture`, `Progress`, `Surprises & Discoveries`, `Decision Log`, `Outcomes & Retrospective`, `Context and Orientation`, `Plan of Work`, `Concrete Steps`, and `Validation and Acceptance`, plus task-specific recovery, interfaces, or evidence sections. In split plans, the entry owns shared status and next actions; milestone and task files own local detail.

`Progress` uses tags exactly like `[milestone-1]`, matching each numbered milestone heading. Completed work has a checked item with its actual date; open work stays unchecked. Update milestone status, acceptance, and affected progress entries together. Mark a milestone done only when its acceptance has evidence. Keep discoveries and decisions concise with evidence and rationale. At major checkpoints, compare outcomes with the purpose and say what remains.

On discovering a reusable rule or lesson, move its text to durable project guidance immediately, leaving only its link in the plan. If needed, create a page outside the plan directory and add it to project documentation navigation.

Batch routine progress updates at checkpoints. Record material changes and blockers promptly, and keep required user-facing updates independent of plan bookkeeping. Tasks and prerequisites form an explicit graph; do not infer dependencies from checklist order or duplicate a whole milestone as component tasks. A task may span progress entries. Shared state may require serialization even without a task dependency.

## Prototypes and migration paths

For feasibility or replacement work, read relevant dependency source or documentation and record the findings. When significant uncertainty could invalidate the design, group the feasibility tasks in a milestone before integration. Give each independent question a bounded task with a separate scratch implementation, exact inputs, how to run it, observable success/failure criteria, a stopping point, and a later dependent task.

When changing a working implementation, including a function body behind an unchanged interface, keep the original intact throughout the experiment and build a separate candidate. Specify the exact invocation and inputs for each path on the same logical cases, plus expected results for candidate-only inputs where relevant. Make promotion a separate task gated by the comparison, and state when to discard or rework a candidate.

Before handoff, have the reviewer check the task graph for the unchanged path, candidate, comparison, dependent promotion, and runnable prerequisites. If unavailable, perform this check yourself and record the limit. Correct missing prerequisites, unsupported calls, or premature edits before delivery. For migrations, compare paths on shared inputs, define acceptable differences and the evidence needed to switch defaults, and explain safe retirement and recovery. Retire the old path only after acceptance.

## Reconcile the plan as work changes

Reconcile on resume, scope or approach changes, milestone completion, and stop. Edit the requested destination; when working from a copy, preserve source inputs. Compare the plan with current source, tests, task state, and user instructions. Update every affected active section, including purpose, scope, acceptance, decisions, dependencies, milestones, progress, and next action; a new note cannot fix stale instructions elsewhere.

Lead `Concrete Steps` with the next authorized action. Remove completed instructions or mark them complete; retain actual results as evidence. At a stop, state what is verified, what remains, the next owner/action, and any blocker. If current state cannot be inspected, mark it unverified.

## Keep the current contract separate from history

The active plan is the source for current requirements, decisions, status, security and authorization boundaries, recovery, owner actions, and next steps. Keep safety limits, pending recovery steps, approval requirements, external validation, and retention conditions inline. Record who must act, what has happened, what remains pending, and the conditions for recovery. Establish permission and status from current evidence. Treat transcripts and archived records as historical context.

Use stable headings or IDs for requirements and decisions referenced by tasks, and update affected references when these change. For substantive scope or approach changes, update affected sections and record dated rationale. Routine edits need no revision footer.

Before archiving or removing the plan, save any reusable guidance still stored only there. Verify all saved guidance pages and their documentation navigation links before archival or removal. Preserve the task's contract, decisions, and evidence.

Keep current acceptance evidence inline. Before removing historical material, save its useful decisions and unique evidence in an existing artifact or a labeled sibling snapshot. If the preferred archive is unavailable, use the other location. Link the artifact from a titled historical section and verify it retains the original dates, commands, results, or decisions. A self-link cannot archive the plan. If neither archive can be created or verified, keep the evidence inline. Tell the user “I kept [evidence] in the plan because [specific archive failure].”

## Formatting and evidence

Write plans as plain Markdown. In chat, use one fenced `md` block and indent nested examples. Use headings and readable prose; reserve checkboxes for Progress and prefer prose over tables or long lists in narrative sections. Keep examples and evidence excerpts short.
