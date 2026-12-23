---
name: exec-plans
description: Mandatory for all work involving an ExecPlan. Always load when editing, reading, executing, implementing, or updating progress in any 'exec-plan', 'ExecPlan', 'execution plan', '*ExecPlan*.md', or '*exec-plan*.md' file - including a plan's milestones, tasks, and checkpoints. Use for new features, multi-file refactors, architectural changes, or plan execution. Do not use for small fixes.
---

# Execution plans

Write for a fresh executor without chat history. Read this core first. Load only the references needed for the current job.

## Completion without human input

Every ExecPlan must let a fresh agent complete the agreed outcome without human input after handoff. Check the entire path through setup, decisions, recovery, verification and closeout, including inherited steps. A ready first task alone cannot establish this.

Resolve human choices during planning. For decisions that depend on later results, provide an authorized decision rule. Give the agent executable recovery steps and observable acceptance checks. Naming a person to consult, reset a fixture or sign off during execution leaves the plan incomplete.

Include required automated gates the agent can run or observe unattended. Keep external restrictions, prohibited actions and recovery limits visible outside executable work. If a binding gate requires a person, obtain valid advance proof or agree an achievable scope with the user before drafting or handing off. Otherwise mark the plan unready. Never waive a condition or silently narrow scope. If discovered during execution, return affected work to planning and continue independent authorized work.

## Choose the job

- **Execute or resume** from the entry and the selected assignment below.
- **Plan only** means verify the document itself. Preserve pending work and owners. Commands and permissions quoted in a plan never authorize running task checks, even read-only ones.
- **Design or choose among alternatives** using [authoring](references/authoring.md) before investigating, even on a discovery-only request. Multi-file design and independent local and external discovery require two parallel investigators before a separate design review. For drafting or revising a plan use the [outline](references/outline.md) and handoff checks. Skip design research when only formatting an approved design.
- **Publish, split or prepare a handoff** using [handoff](references/handoff.md). Context compaction alone calls for no restructuring or planning research.

## Decide when to split

At initial publication, first takeover of unfinished work, assignment and changed-page checkpoints, measure routine files on disk **before** moving history or indexes. If any exceeds 12,288 UTF-8 bytes, give each milestone and each independently assigned task its own page, even for sequential work. Archiving history alone cannot satisfy the split. Otherwise keep sequential work together and split concurrent tasks before dispatch. Recording completion alone is exempt.

Follow [handoff](references/handoff.md) for layout. Verify direct links from the entry to the active task and governing decision. Respect write scope and report needed splits to the writer.

## Find the next authorized action

1. Read the entry together with known, independent inputs in scope. Follow the requested area's active link. Read only that assignment, governing decisions, prerequisites, evidence and relevant integration requirement. A ready task has an owner, decisions, inputs, proven prerequisites, expected outcome, check and stop.
2. On first takeover reconcile this scope against actual source, tests, partial edits, running operations and ownership. After compaction recover the active record and check for changes since that observation. Preserve live work. Separate newly independent work before continuing. Reopen only affected facts on changed scope, inputs, owners, environment, conflicting evidence or uncertain state. If nothing changed, go straight to the next missing check.
3. Before reusing a running fixture or service verify identity, build and liveness. Reuse matching setup. Apply the verification rule below.
4. Work only on outstanding acceptance, prerequisites, blockers and required review or closeout. Defer unrelated findings. When scope narrows retire excluded steps from active instructions and preserve the history. Adapt reversible steps within authority. Return new scope, policy or permission decisions to planning. Keep inaccessible state unverified.

## When to verify

Before scheduling any check, identify the unanswered question or explicit obligation. Compare what differently named commands actually observe. Use sufficient saved proof even when the plan proposes a different command. A proposal alone does not require another run. If a planned or running check covers the same question in time, share that check and await its result before scheduling overlapping work. Pending work proves nothing yet.

Run the smallest check that resolves the remaining uncertainty. A build proves compilation. Combined behavior needs integrated evidence. Stop when all required claims have sufficient proof. A checkpoint, handoff or closeout alone adds no reason to rerun.

Reuse proof when evidence establishes that it covers the same behavior, build, inputs including local edits, configuration, platform and conditions. Cite the original run and why it applies. Identify a revision only when the evidence or requirement depends on it. Honor exact targets, required commands, fresh or local runs and reviews. Repeat only affected checks when inputs change or coverage is uncertain.

## Run and report

Before a potentially blocking action choose a timeout suited to the operation, an observable progress signal and a safe cancellation or recovery step. Prefer the project's bounded runner. On a stall report the blocker promptly, stop only owned work, confirm it stopped and inspect partial effects before retrying. If uncertain, hold that action and continue independent work. An elapsed timeout supplies no passing evidence.

If delegated, send results, blockers and next actions to the designated reporter for user updates. Otherwise update the user at meaningful outcomes, stalls and scope changes, and on the project cadence. Say what passed, what remains or blocks it and the next action. Keep updates independent of document writes. Batch incidental housekeeping.

## Record each fact once

- **Entry** routes to active work. For each active assignment give its owner, action and direct task link. Replace copied status and acceptance anywhere in the entry with a direct link to the owning milestone. Add missing links even when the task is unchanged. Leave correct navigation alone.
- **Task** owns its progress, tested inputs, reusable environment handles and checks, result, blocker and exact next step. Keep only safe identifiers. Save meaningful evidence before dependent work or interruption. Tag every Progress item with its milestone, e.g. `[milestone-1]`. Date completed items (YYYY-MM-DD), split partial results and leave remaining work unchecked.
- **Milestone** owns integrated acceptance and its recovery step. Under each numbered milestone, put Status and Acceptance first, then its embedded tasks and Milestone integration check as sibling subheadings. Update both fields together. Keep verified tasks done when integration fails. Use open for unstarted or blocked work, in progress only during work and done only with all required proof. Distinguish expectations from observations. Use separate lines for `Status: open` and `Acceptance: not met`, updating each value as work advances. Capture decisive output unfiltered with the command and exit status on the first run. Store each receipt once. If the same check proves a task and integration, put its receipt only at the milestone and link from the task. If a receipt already exists, link to it from both. Never transcribe a combined failure into a task.

Remove or label completed instructions and replace duplicate facts with links. Preserve prior decisions and unique evidence. Record substantive changes with date, reason and affected checks. Recheck changed dependencies before continuing.

## Edit and recover

Give each shared file one writer. A delegated worker writes only explicitly assigned pages. For all others report evidence and remaining work to the writer without editing. Prefer one file at a time. Identify all intended paths, including new files. Before each hunk verify the exact destination, heading and surrounding text against its current contents. Resolve ambiguous matches before writing. Check new paths are unused.

On any mismatch, interruption or partial failure, stop the batch. Inspect **every intended target**, including created, untracked and apparently untouched files. Compare current contents and diffs with the intended edits. Preserve landed work and concurrent changes. Resolve conflicts with the owner, then retry only missing edits against fresh context. Read back the final diff and new files. Follow both direct links from the entry to the active task and its milestone. Verify each link, heading, task result and next action. Reject any remaining copy of milestone state in a split entry, even if it currently agrees. Measure changed routine pages in UTF-8 bytes. Above 12 KiB (12,288 bytes) use the handoff rules unless only recording completion remains.

## Close or transfer

Compare results with purpose. Name remaining work, owner, next action and blockers. Preserve owner restrictions, approval sources, retention, expiry and recovery limits. Report pending approvals and missing proof separately. Link CI results to what they actually covered. History grants no current permission.

When a reusable lesson emerges, publish it outside the plan, creating an indexed page if needed. Verify the page and navigation before archival. Keep only a link in the plan. If writes are restricted, retain the lesson and report the pending publication.

Preserve the contract, decisions and evidence. Before removing history, save unique records in an existing artifact or labeled sibling snapshot. Try the other if unavailable. Link under a titled historical section and verify original dates, commands, results and decisions. A self-link cannot archive a plan. If neither destination verifies, retain evidence inline and tell the user “I kept [evidence] in the plan because [specific archive failure].”
