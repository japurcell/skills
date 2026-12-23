---
name: execplan-implement
description: ExecPlan implementation workflow. Use when implementing ExecPlans and you are the parent agent. Do not use if you are a subagent being delegated to.
compatibility: Requires background subagent dispatch with follow-up messaging and isolated workspaces for concurrent writers.
disable-model-invocation: true
---

Use this workflow when you are the parent implementing an ExecPlan supplied by the user, created during this session, or resumed from earlier work. The plan should define implementation tasks and milestones.

Deliver the agreed plan on one integration target. An implementation request authorizes scoped local changes, needed branches, worktrees, commits, integration, review and cleanup. Honor narrower limits and owner gates. Continue independent authorized work when one task stops.

## Establish the starting point

Activate `exec-plans` for readiness, resume, verification, reporting and edits. Identify the frontier from the entry and task graph. For read-only requests report readiness and blockers and stop.

Preserve the authorized destination and original review base, including earlier authorized work. Recover both on resume from the handoff, history or execution records. Investigate missing records or unexpected drift. Today's tip cannot establish a lost baseline.

**Verify supplied pins before relying on them.** When the assignment was verified elsewhere or drift is suspected, check affected content and links at the verified start, even for a standalone plan. Hold affected work until material differences or missing prerequisites are resolved.

Protect primary and unrelated work. Reuse an authorized isolated branch or create an integration branch from the verified start.

On takeover or compaction recover active owners, their workspaces, evidence and timers. Inspect unfinished changes, including staged and untracked files. Preserve the original work and confirm writers have stopped before transferring ownership.

## Prepare assignments

**Before routing**, including baseline trials, verify ownership and access to the current assignment, its decisions and proven prerequisites. A readable shared plan or authorized copy suffices.

Reuse an exclusive checkout for sequential work. For independent concurrent writers require disjoint scopes and isolated workspaces based on integration. Prefer existing host isolation or use Git worktrees. Verify each worker can reach its own instructions and inputs where it works.

Route ready assignments directly, prioritizing work that unblocks the active milestone. Reassess affected readiness after integration or a change of ownership, inputs or scope.

## Route and supervise assignments

Activate the `subagent-model-router` skill and read `route.py --help` once per session before routing. Assess each child's judgment, reasoning, uncertainty and consequences independently. An exact-path lookup can be Simple within a Hard migration.

Run `route.py` once per assignment, including reuse. Read the full JSON directly from that invocation. Before launch, record the invocation, unchanged result and intended arguments, then register the deadline.

Dispatch the required worker with the exact eligible model, even if absent from an advisory list. Try eligible fallbacks in returned order. Pass the chosen entry’s exact effort for explicit routes and omit `reasoning_effort` for `host_default`. Reuse only an idle worker matching the model, profile and explicit effort or original omission. Append actual arguments and the returned worker ID or blocker. Keep routing metadata out of worker briefs. Continue independent assignments as slots open.

[Enforce limits](#runtime-enforcement) for exploration, implementation, review, and fixes. For long operations, brief workers to stay responsive to checkpoints and control their child processes. For interruptible POSIX foreground writers, pass the registration’s `foreground_writer_prefix` to the worker before launch. It enforces the recorded extension independently while the worker answers checkpoints. Other writers need their own stop control. Idle means no outstanding assignment. Dependency waits remain active.

An empty wait, a progress message or an observed check leaves the assignment active with its deadline unchanged. Give due updates without ending the turn. Keep supervising until verified completion or expiry.

## Runtime enforcement

Use the host's result channel. In Copilot, keep a cursor per worker starting at 0. Pass it as `since_turn` on every `read_agent`, including blocking waits, follow-ups and deadline checks. After verifying and recording complete turns, advance to the last consumed index plus one. An empty timeout leaves the cursor unchanged. In Codex, consume delivered messages after a bounded `wait_agent` or yield. In Claude Code, consume the background completion notification. In Gemini CLI, consume the named subagent tool's returned result. If the host offers only synchronous calls, report the missing background/deadline control before assigning background work.

Use one parent-owned clock and registry. Run `python3 ../delegate-to-subagents/scripts/scheduler.py --state <session-file> <command>` relative to this skill, or use equivalent host scheduling if unavailable. The scheduler selects timers. The host must deliver results, dispatch requests and enforce stops.

1. **Reserve before launch.** Give every assignment its own ID, even on worker reuse. Estimate duration from complexity and `register ID pending TASK --duration SECONDS --grace REPLY_SECONDS` or use an absolute Unix `--deadline`. Include the pending reservation when arming the earliest wake, even if another deadline still wins. Track start, worker handle when returned, routed model, explicit effort or host default, and extension count (initially zero). For launch-relative limits anchor once to the actual host start.
2. **Bound each blocking operation.** Give launches, Git commands, checkpoint calls and waits their own timeouts. Immediately before blocking, use `budget --minimum-ms HOST_MIN --timeout-ms LIMIT --reserve-ms DISPATCH` across all reservations. Allow for host dispatch latency in DISPATCH. Use the returned `wait_ms` ceiling, never the raw remaining time. Never round up or use a budget across intervening operations. If already due, act now. If no blocking wait fits, arm an interruptible one-shot wake at the absolute due time and yield for independent notifications. If neither fits, report the control gap. Never sleep through a deadline.
3. **Wait once for any completion or the earliest timer.** With single-worker Copilot waits and no independent notifications, use the selected worker (an attached worker if launch is pending). Other completions may wait until return plus host overhead. A foreground timer alone cannot receive results. During quiet time neither poll nor dispatch. Recompute and re-arm after each event, interruption or registry change. Registry changes alone do not wake native waits.
4. **Completion wins at every expiry.** Record delay, drain delivered results and check for missed completion without blocking (Copilot `read_agent` with `wait=false` and cursor). On verified completion cancel enforcement with `complete ID` and re-arm without requesting status or stopping. Only for a still-active initial expiry, immediately request status, completed evidence, blockers and a completion ETA including remaining checks and handoff. Record `sent ID --at ACTUAL_DISPATCH` immediately. If the host omits the timestamp, report it as unknown and run `sent ID --after-send` immediately after success. The scheduler samples its own clock for the upper bound. Never estimate dispatch. Allow the full reply window from the observed time or upper bound, capped by any absolute `--cutoff`.
5. **Resolve once.** On timely status, confirm completion, stop, or record `checkpoint ID --eta ETA` and `extend ID --eta ETA` for the worker’s own ETA later than both now and the current deadline. The scheduler rejects an extension unless its ETA matches this checkpoint reply. Persist that sole extension across follow-ups. On missed reply or expired extension, stop immediately after the completion check. Keep unconfirmed shutdown out of the wait queue (`cancel ID`) while retaining ownership until verified.
6. **Preserve continuity.** Keep owner, pinned revision, completed evidence, blocker, deadline, and next action in the assignment record. If a follow-up depends on an earlier observation, ask the worker for it and verify the reply against saved evidence. Judge independent work on its own acceptance criteria. If transport is unavailable or a replacement is needed, provide the environment, pinned revision, and prior evidence.
7. **Report compactly and transfer safely.** Each status report carries all six assignment fields. Later reports preserve stable evidence references, update changed fields, and add completed evidence without replaying setup or history. Before transferring ownership, confirm the worker and its write-producing operations have stopped, then route and dispatch a fresh replacement. If shutdown is unconfirmed, report the blocker and continue independent work.

A stop request or terminal worker message alone cannot prove descendant processes stopped. Report missing shutdown controls or evidence.

## Assign verification once

Before dispatch, on resume and at handoff, apply the planning verification rule to receipts and pending checks. Give implementers applicable evidence, pending checks with deadlines and remaining questions. Assign one owner per uncovered check.

For a required command without matching proof, attempt it on the intended revision before declaring it blocked. Report failure or a concrete missing prerequisite and keep acceptance open. Preserve baseline failures.

## Dispatch and handoff

**Sequential work.** The implementer reuses the exclusive checkout. The parent inspects the delivered diff against the worker receipt, records matching proof once and passes it to both reviewers. Treat covered checks as complete. Assign only uncovered checks or mandatory fresh runs.

**Independent branches.** Launch the integration coordinator first, before any branch implementer. Give it the destination, base and task links. Ask it to acknowledge readiness and end its turn. Confirm the bounded reply and terminal result before dispatching branch workers. Keep the idle handle for integration.

Route one bounded implementer per product task, even a small one. Launch independent workers concurrently as capacity allows. Give concurrent workers separate linked task pages for their evidence, even within one milestone.

**Implementer brief.** Require `exec-plans` and applicable repository skills. Supply workspace, starting point, entry and task links, decisions, write boundary, checks and plan writer. Include the applicable reporting line and common duties.

> **Sequential work:** Report directly to the parent.
>
> **Independent branch:** Report directly to the integration coordinator.
>
> **Both:** Communicate interface changes promptly. Run assigned outstanding checks. Hand back the base and tested revision, changes, interface effects, environment, commands, results, evidence links and blockers. State which tested inputs still match delivery and what changed after verification. Stop after reporting.

For optional exploration, give the question, inputs, negative cases and evidence destination. Keep shared notes within authorized scope.

Require recoverable results before releasing a workspace. Direct each author to use `commit` for authorized commits of assigned changes only, including plan files that must ship. Under a no-commit limit preserve local work, report its location and evidence, and stop before commit or merge.

### Integrate and verify milestones

The integration coordinator runs the combined suite for independent branches. Otherwise the parent runs it.

Reactivate the same coordinator with the branch receipts and this assignment for each integration or repair:

> **Keep integration at its starting revision until the combined candidate passes.** Use `exec-plans`. As sole merger, combine the assigned branches in isolation. Check scope and receipts. Run the combined suite in isolation on that candidate, covering only gaps, changed inputs and mandatory fresh checks.
>
> Promote only that tested revision. Serialize promotions. Immediately before each, verify the destination still matches the base and protect the checkout against untracked, ignored and symlink collisions. Use a guarded fast-forward (`git merge --ff-only --no-overwrite-ignore <verified-target>`) or equivalent. On drift, collision or conflict preserve work and reassess.
>
> On failure report the blocker to the parent without promoting. Send the parent the integration branch, tested revision, commands, results, evidence, dependencies and next action. Edit no split plan files. End your turn after reporting.

**Milestone transition.** Before opening the next milestone, the parent records the integrated revision, verification evidence, blockers and acceptance on the shared milestone. Keep acceptance open on failure. Slow dispatch if integration or CI falls behind. On acceptance open the next authorized milestone without asking again.

### Checkpoint ownership

**Exact-target exception overrides the plan writes below.** If recording final results would change a required exact target, finish tracked edits before final checks, including a stable milestone link when required. The designated milestone writer records final Status, Acceptance, findings and receipts only in the durable external record for that target. Keep the target and its link unchanged. When renewing acceptance, preserve each target’s separately retrievable decision and receipts.

- **One-file plan:** Sequential workers report only. The parent or designated coordinator alone writes task results, integrated proof, Status, Acceptance and the next step in the plan.
- **Split plan, workers:** Each worker writes only its assigned task page. For a sequential embedded task, report directly to the parent without editing shared pages.
- **Split plan, parent:** You alone write shared pages and embedded task results, including retries after partial writes. Reconcile the entry once under the core rules. Verify direct links to the active task and owning milestone in place of stale state. Later integration evidence alone changes only the milestone.
- Require the designated writer to apply the planning skill’s edit and recovery procedure to the entire intended write set, including on takeover. A replacement coordinator resumes from assignment links and saved evidence.

Report the integration branch and tested revision, completed tasks and milestones, commands, local results and CI separately. Local handoff may precede CI. Keep dependent acceptance open until matching proof arrives.

## Review and correct

1. Begin after implementation and required integration checks pass, except gates explicitly dependent on review. Activate `code-review-biaxis` with the original authorized base, intended target, plan and assignments. Brief Standards and Spec separately on the full change. Give each the applicable receipts, pending checks with deadlines and remaining questions. Ask for independent judgment from this evidence and additional checks only for specific uncertainties or mandatory fresh proof. Await both results. Repeat mismatched reviews. Narrow scope only with approval.
2. Record findings and dispositions with the evidence. Report out-of-scope findings separately. For integration, CI or review failures inspect the full log. Reopen affected work with one task per in-scope finding. Assign the round's repairs to one implementer, preferably the original for narrow fixes. Start from current integration and use the same verification and integration rules.
3. Any target change invalidates every gate pinned to it. When both reviews and CI require the final commit, renew all three even for a documentation-only commit. Otherwise repeat both reviews when the reviewed scope changes. Prefer the original reviewers for corrections. Substitute if unavailable or independent rediscovery is needed. Limit review and repair to three rounds. Report unresolved findings or unreviewed work and leave acceptance open.

## Close out

Confirm existing task receipts, milestone evidence and both reviews cover the delivered work. Closeout alone requires no rerun. Preserve integration and unrelated work. Remove only owned disposable workspaces with stopped writers, fully integrated results and no outstanding changes or unique files, including ignored and untracked files. Never force-delete a branch.
