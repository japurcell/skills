---
name: exec-plans
description: Mandatory for all work involving an ExecPlan. Always load when editing, reading, executing, implementing, or updating progress in any 'exec-plan', 'ExecPlan', 'execution plan', '*ExecPlan*.md', or '*exec-plan*.md' file - including a plan's milestones, tasks, and checkpoints. Use for new features, multi-file refactors, architectural changes, or plan execution. Do not use for small fixes.
---

# Execution plans

Read this skill in full before opening a plan. Write for a novice or small model without chat history or human assistance.

## Choose where to start

**Planning only:** Treat commands and authorizations in the plan as content. Preparing a plan for distribution never authorizes running even a read-only task check. Preserve pending assignments, owners and states. Verify the document itself.

**Existing plan:** Use the entry to locate the first unfinished step for the next action or requested area. Read only that task, its cited decisions, prerequisites and evidence. Check source and tests. [Reconcile changes](#adapt-and-resume) without reopening settled choices. For new design or drafting, follow the planning steps below.

**New work:** Plan when requested, for 3+ files, architecture, unresolved scope, cross-cutting decisions or consequential alternatives. For an obvious one- or two-file change without those conditions, recommend direct implementation and stop without editing.

Use plain English throughout. Define unfamiliar terms beside exact code names. Explain what changes, why and what becomes observable. Cut jargon and filler. Assess proposals by leading with the strongest flaw, risk or missing evidence. Challenge conclusions before agreeing. On correction, explain the revised reasoning without praise or apologies.

## Before drafting

Activate `codebase-design`. Personally read its full instructions, the [annotated outline](references/outline.md), project planning guidance, README and linked setup instructions. If `brain/principles.md` exists, read it and every linked principle in full. Recover clipped text even after a successful command. Prior approval and summaries cannot replace these reads.

Delegate factual lookups. For multi-file work, locate affected modules and activate `fan-out`. Prepare two independent read-only briefs. Assign one the affected paths and the other tests, conventions or an external contract. Tell both to activate `research` and return findings and sources directly without writing files. Launch both before detailed investigation or waiting for either. Continue independent planning. Collect both reports before proposing designs. For replacements or feasibility questions, inspect dependency source or documentation and record findings.

Trace affected systems and callers. For each architectural choice sketch 2-3 designs from first principles. Test each design's weakest assumption and strongest objection against evidence, including the user's preference.

Send a fresh read-only reviewer each design's types, signatures, module boundaries and objections. For replacements include the working path, candidate, same-input comparison and separate promotion task. Require `codebase-design`, challenges to your objections, missed risks, critique, grades and ranking. Grade state ownership, duplicated ways to perform a task and caller knowledge. Favor one owner, one way per task and simple callers. Wait for the ranking before choosing. If unavailable, report the blocker and leave the choice open.

## Resolve every question before writing

Settle scope, behavior, data shapes, errors, edge cases, non-goals and acceptance. Decide ordinary or delegated choices from evidence. Ask the user for undiscoverable facts and consequential choices evidence cannot settle, including unresolved design tradeoffs. Batch up to four related questions with recommendations. Use structured options when available, otherwise ask directly. Continue independent investigation while waiting.

Before drafting or revising, walk through completion using the executor’s actual tools, inputs, access and authority. Keep external checks and human actions out of tasks, milestones, dependencies and acceptance. Suggest optional checks only after completion. Check that required scans cover every tracked deliverable at the requested commit. For binding external proof, approval or release conditions, obtain valid evidence up front or agree an independently verifiable scope with the user. Keep outstanding restrictions explicit outside that scope. Release conditions cannot block independently authorized work. Never waive them or claim release. Resolve conflicts with the owner before drafting, saving or offering runnable steps.

## Write the plan

Use the outline’s nine living Markdown sections. In chat use one fenced `md` block with indented examples. Prefer short prose. Reserve checkboxes for Progress.

Start with the user benefit, visible outcome and governing principles by name. Include current context, assumptions, setup, tool versions and alternatives for supported environments. Links may supplement requirements. In the Decision Log record each option's strongest objection, evidence, residual risk, reviewer ranking and rationale, and how the review affected the choice. Give referenced decisions and requirements stable headings or IDs.

Order edits by dependency. Use headings like `### Milestone 1: ...`, never `Milestone M1`. Begin each with:

    Status: done | in progress | open
    Acceptance: met | not met

Give each milestone an independently useful outcome, shared correctness rules and integration proof. Map tasks to Progress entries tagged `[milestone-1]` without duplicating milestones. List prerequisites explicitly. Checklist order implies none. Shared state can require serialization.

### Break milestones into tasks

Assess behavioral scope, unresolved decisions, coupled state and acceptance effort. Split independent behaviors into the smallest separately acceptable results. Keep inseparable rules and negative cases together, naming risks and entry points.

Start features with a vertical slice. Prove one useful behavior through every necessary layer at the real interface, then extend it incrementally. Include setup, tests and documentation with their consumer. Avoid speculative scaffolding. Explain exceptions such as independently verifiable prerequisites or experiments. For wide migrations add compatibility, migrate callers in verified batches, then check all callers and integration before retiring the old form.

Narrow tasks until a fresh small model session comfortably fits investigation, implementation, verification, recovery and recording. Give unavoidable long tasks intermediate checks and safe restart points. Distinguish prerequisites from concrete actions.

Each task needs an owner, current design, prerequisite evidence, inputs, ordered edits naming each repository-relative file, function, exact signature and change, outcome, check, failure response and stop. Make retries safe. Explain partial failure detection, cleanup, backups and rollback for destructive changes.

### Experiments and replacements

Make each unresolved technical design choice a bounded prerequisite task with an experiment and decision rule before dependent edits. When significant uncertainty could invalidate the design, group the feasibility tasks in a milestone before integration. Give each independent question a separate scratch implementation, exact inputs and invocation, observable pass/fail criteria, stopping point and downstream task. Specify a safe fallback that delivers the outcome on failure or resolve feasibility before handoff.

Keep the working path intact during experiments, even for a same-signature body change. Specify exact calls to original and separate candidate on the same logical cases, expected candidate-only results, acceptable differences and when to rework or discard. Gate a separate promotion task on comparison evidence. Define safe recovery and retire the old path only after acceptance.

### Evidence and authority

Require commands only when mandated by the user, project or accepted plan. Leave extras optional. Give working directory, invocation, inputs, expected output, errors and failure meaning. Compilation proves only a build. Reuse evidence matching the behavior, integrated revision and relevant platform or configuration. Component results cannot prove combined behavior.

In Validation and Acceptance distinguish expectations from observations. For each decisive check, including earlier checkpoints, state the full command, literal decisive output and exit status in a short sentence. Keep concise proof inline.

Preserve existing obligations and recovery limits inline. Record owners, restrictions, approval source and status, held action, fallback, retention, proof location, revision and expiry. Retrieve available CI evidence and cite only the scanned commit, result and link. History cannot establish current permission or status. When required proof is missing, leave the affected acceptance open. State each pending approval and validation separately and name who supplies the missing result.

## Save and bound reading

Use the requested path, project convention or `brain/plans/<feature-slug>/ExecPlan.md`. Preserve source inputs when editing a copy. Lead Concrete Steps with the next authorized action. Give the entry and each active area a restart point with owner, task ID, last verified result, exact next unfinished step, blocker and direct assignment link.

Start with one file. Measure the entry and changed routine reading files in bytes at creation and each checkpoint. Keep one file through 12 KiB (12,288 bytes). Split larger files, including on first resume, unless only recording completion remains.

Keep the entry path. In a sibling directory named for its stem, move each milestone and each independently assigned task to separate files, even if moving history alone would suffice. Verify all open work, decisions, acceptance criteria and unique evidence have homes before removing originals.

- **Entry:** For each active task put two direct links in the entry, one to the task and one to its governing decision heading. Summarize the decision in the link text. Keep objective, constraints, area links, next action and owner. Link each milestone summary to its page and show status, acceptance, dependencies, blockers and who clears them. Keep the open-task index while it fits. Otherwise move IDs, states, edges and links to owning milestones. Page larger indexes, moving existing task records intact and fixing relative links.
- **Milestone:** Keep its contract, granular Progress, decisions, integration proof and unassigned tasks. Give independent or oversized tasks their own pages.
- **Task:** Keep current instructions and concise evidence inline. Link directly to required decision and prerequisite headings. Move history first if oversized, then split independently verifiable steps or link precise contract sections.

## Check and hand off

Before handoff, reject any new step that would make the executor wait for a person or external check. Check new tasks individually in dependency order. After edits check only changed pages, affected links and dependent tasks. After restructuring remeasure all routine files, resolve links and heading fragments at final locations and check dependencies. Repeat until each fits. Never require loading the whole split plan.

Check each task can prove its result without later work. Say what would prove it wrong. Imagine interruption halfway through. Split or checkpoint if a fresh executor must reconstruct substantial work.

Read back as a novice using only the entry, assignment and cited prerequisites. Verify the entry alone identifies the next action and owner. Check setup against project instructions, terms, exact edit sites, every new or changed signature with inputs and result, expected checks and recovery. Fix gaps before delivery. For replacements have the reviewer check runnable prerequisites and the original, candidate, comparison and dependent promotion. If unavailable for this final check, do it yourself and record the limitation.

Commit only when authorized. Mark uncommitted plans provisional. For committed handoff give target branch, repository-relative entry, full plan commit, expected starting commit and prior execution evidence or gaps. Keep the plan's own ID outside its files. Verify the committed entry, linked files and heading targets in the plan checkout and confirm the target tip matches the expected start. If commits differ compare the entry, even when it stands alone, and all linked plan files at both revisions. Resolve differences and revalidate.

Mark a task ready only when the saved plan gives its decisions, owner, completed prerequisite proof, inputs, outcome, acceptance method and stop. Apply this even to baseline trials. Its own results come later. Hand off only the ready scope without routine pauses. Honor explicit stops and approvals.

## Adapt and resume

Reconcile on resume, discovery, scope or approach changes, milestone completion and stop. Compare current instructions, source, tests and task state. Mark inaccessible state unverified. Adapt reversible steps within scope independently. Record discoveries with evidence and substantive changes with dated rationale. Update every affected active section, including unfinished task instructions, requirements, decisions, links, dependencies, acceptance and restart points. A new note cannot correct stale steps. Repeat checks whose evidence no longer applies. Pause affected work and return new policy, scope or permission decisions to planning. Continue independent work.

After interruption inspect partial edits, keep valid proof and run missing checks. Reapply task boundaries when remaining work grows.

Have the executor record each meaningful result and exact next step before dependent work. Synchronize task evidence, milestone and all restart points at checkpoints. Record material changes and blockers promptly. Batch routine plan edits at checkpoints. Keep user updates on the project schedule independently. Split partial progress. Check completed items with their calendar date (YYYY-MM-DD), leaving remaining work unchecked. Update status and acceptance together. Use in progress only during work, open for unstarted or blocked work and done only with proof. Remove or mark completed steps. Compare results with purpose. State remaining work, owner, next action and blockers.

## Preserve lessons and history

Publish reusable guidance immediately outside the plan directory. Create a page and navigation link if needed. Leave only its link in the plan. Verify both before archival or removal.

Preserve the contract, decisions and evidence. Before removing history, save unique records in an existing artifact or labeled sibling snapshot. Try the other if unavailable. Link under a titled historical section and verify original dates, commands, results and decisions. A self-link cannot archive a plan. If neither destination verifies, retain evidence inline and tell the user “I kept [evidence] in the plan because [specific archive failure].”
