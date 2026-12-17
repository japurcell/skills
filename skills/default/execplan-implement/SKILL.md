---
name: execplan-implement
description: ExecPlan implementation workflow. Use when implementing ExecPlans and you are the parent agent. Do not use if you are a subagent being delegated to.
compatibility: Requires background subagent dispatch with follow-up messaging and Git worktrees.
disable-model-invocation: true
---

Use this workflow when you are the parent implementing an ExecPlan supplied by the user, created during this session, or resumed from earlier work. The plan should define implementation tasks and milestones.

The goal is the entire plan implemented on a single **integration branch**, with every task and milestone resolved.

An implementation request authorizes the named plan through branch and worktree creation, scoped commits, integration, review and cleanup. Honor explicit limits and owner gates. Respect read-only and no-commit limits throughout. Continue independent work when a task stops.

## Establish the starting point

Activate the `exec-plans` skill. Read the entry, active milestone, next authorized action and linked dependencies. Use the task graph to identify the frontier of ready assignments. Read detailed instructions only for selected tasks and prerequisites. For read-only requests, report readiness and blockers and stop here.

Check the handoff, history, worktrees and shared execution records before treating a run as new. Missing local records alone cannot prove a fresh start.

- **New run.** Verify the named branch tip equals the expected starting commit. Verify the committed entry and links at the plan commit. If the commits differ, compare the entry and all linked assignments, milestones and prerequisite files at both revisions. Stop on missing or changed content until reconciled and revalidated. Use the verified starting commit as the review base unless the authorized range starts earlier. Create a separate integration branch from that tip when starting on a primary branch. Keep the primary branch unchanged.
- **Resume.** Recover the original review base, starting commit and integration branch from the checkpoint or original records. Verify ancestry, intervening commits and authorized plan revisions. Never infer a lost baseline from today's tip. Resolve gaps before relying on that range.

Record the branch, original review base and starting commit in the execution checkpoint before dispatch and preserve them across merges. Keep records outside the checkout when edits there are restricted.

## Prepare each batch before routing

1. Default to one active milestone. Prioritize tasks that unblock others. Parallelize only independent tasks with disjoint write scopes. Check for existing owners. Before any edit or dispatch, even a baseline trial, verify the saved decisions, owner, prerequisite proof, inputs, outcome, check and stop. Brief only ready tasks. Before parallel work on a shared milestone page, split assignments into separate linked task files. Verify all workers start from a base containing the files.
2. Prepare a separate branch and worktree per task outside the main checkout. Follow host placement rules or use `../<project name>.worktrees`. Verify each new base against integration. On resume inspect the recorded path, branch, HEAD, original base, staged, unstaged and untracked changes. Preserve the original path and base. Confirm ownership and stopped writers before reusing unfinished work in place. Never reset it. Hold ambiguous tasks and continue independent work.
3. After preparation refresh readiness and the integration tip. Verify the original base, authorized range and intervening changes. Investigate unexpected commits. Count changed files with `git diff --name-only <BASE>...<TARGET>` using the verified IDs. Post a visible update with branch, full starting commit, review base, target, range rationale and file count.
4. Only after posting may you open worker skills or the router, run routing commands, brief or launch workers. Do not wait for approval. Repeat preparation and reporting before routing another batch.

## Route and supervise assignments

Activate the `subagent-model-router` skill and read `route.py --help` once per session before routing. Assess each child's judgment, reasoning, uncertainty and consequences independently. An exact-path lookup can be Simple within a Hard migration.

- Run `route.py` once for each assignment, including assignments given to a reused worker. Before launch, write the router invocation, unchanged JSON and intended arguments to the assignment record. Register the deadline below before launch. Dispatch the required worker with the exact eligible model, even if absent from an advisory list. Try eligible fallbacks in returned order. Pass the chosen entry’s exact effort for explicit routes and omit `reasoning_effort` for `host_default`. Reuse only an idle worker matching the model, profile and explicit effort or original omission. Append actual arguments and the returned worker ID or blocker. Keep routing metadata out of worker briefs. Continue independent assignments as slots open.

[Enforce limits](#runtime-enforcement) for exploration, implementation, review, and fixes. An agent is idle only with no outstanding assignment; dependency waits remain active.

A nonterminal progress message leaves the assignment active. Check the assignment record and continue waiting under its deadline until verified completion or expiry.

## Runtime enforcement

Use the host's result channel. In Copilot, keep a cursor per worker starting at 0. Pass it as `since_turn` on every `read_agent`, including blocking waits, follow-ups and deadline checks. After verifying and recording complete turns, advance to the last consumed index plus one. An empty timeout leaves the cursor unchanged. In Codex, consume delivered messages after a bounded `wait_agent` or yield. In Claude Code, consume the background completion notification. In Gemini CLI, consume the named subagent tool's returned result. If the host offers only synchronous calls, report the missing background/deadline control before assigning background work.

1. **Register a live deadline before launch.** For each background assignment, including reuse, estimate duration from task complexity, read live host time, and register one absolute deadline before launch. If its budget starts at actual launch, re-anchor the deadline once to the host-reported start time when the worker ID returns. Record the routed model and explicit effort or host-default omission; track task and agent IDs, start time, extension count (initially zero), and enforcement handle as available.
2. **Wait for completion or the nearest deadline.** Keep every active timer in the parent-owned assignment registry, including reservations whose worker handle has not yet returned. For each assignment, select its phase expiry if already due, even if a reminder is overdue; otherwise select the earlier timer, preferring expiry on a tie. Across assignments select the earliest due time, then expiry before reminder, then assignment ID. Arm one wake for that timer. For example, a reservation due at 10 remains the next wake while its launch is delayed, even if an attached worker is due at 20. Calculate `remaining` from live host time; handle a due deadline immediately, otherwise wait for any eligible completion capped at `remaining`, such as Codex `wait_agent`, or arm one one-shot timer and yield for independent notifications. If Copilot `read_agent(agent_id=worker, since_turn=cursor, wait=true, timeout=remaining)` only waits on one worker and independent notifications are unavailable, use the selected worker when its handle exists; another completion may be consumed only when that wait returns, up to the remaining timeout plus host scheduling overhead. If the selected reservation has no handle, retain its timer and use a bounded host wait on an attached worker if available, or a timer until launch returns. No native latency bound has been verified here. A foreground timer-only helper wait cannot receive native completion. Give each blocking operation its own timeout so it cannot delay deadline enforcement. Drain delivered completions before expiring assignments: consume and verify each result and close its assignment. Refresh after completion, a registry mutation, a deadline or an interruption: recalculate and re-arm the single wake. Registry changes do not independently wake a native wait; its owner must re-arm. During quiet time, make no status lookup or new dispatch, and do not poll other workers when one completion arrives. Before dispatch, check the task registry for an active assignment; resume or resolve it instead of launching duplicate work.
3. **Enforce real expiry.** When the deadline wins, consume any delivered result and check only the due assignment for completed work before requesting status, completed evidence, blockers, and updated ETA with a bounded checkpoint deadline. Keep overdue work under a deadline. On timely status, confirm completion or stop the worker, or grant its only extension if the worker supplied an ETA later than both the current deadline and now. An unknown ETA cannot justify an extension. Record an extension's new deadline and increment its count before re-arming. Preserve the count across follow-ups. Stop the worker on missed checkpoint or expired extension. Use the host's current time for live enforcement, not frozen test timestamps.
4. **Preserve continuity.** Keep owner, pinned revision, completed evidence, blocker, deadline, and next action in the assignment record. For a same-worker follow-up, request a relevant fact from its earlier setup and verify the returned value. If transport is unavailable or a replacement is needed, provide the environment, pinned revision, and prior evidence.
5. **Report compactly and transfer safely.** Each status report carries all six assignment fields. Later reports preserve stable evidence references, update changed fields, and add completed evidence without replaying setup or history. Before transferring ownership, confirm the worker and its write-producing operations have stopped, then route and dispatch a fresh replacement. If shutdown is unconfirmed, report the blocker and continue independent work. Cancel enforcement on verified completion.

Native observations are not latency guarantees: in one Codex standalone inverse trial, a status request followed the deadline by about 12 seconds. In one Copilot standalone inverse candidate, the parent consumed QUICK about 46 seconds after its native completion event; in a baseline trial a single-worker wait delayed reading QUICK by at least 80 seconds. In a Copilot delegate trial, a stop message did not stop the worker's launcher, which wrote after the request. Keep ownership until the worker and its writes are independently confirmed stopped; report any missing control or observation.

## Dispatch in order

- Delegate integration to one persistent **integration coordinator** subagent in background mode. Before relying on it, obtain its agent ID, send a bounded follow-up readiness request, and observe its acknowledgment. Record the verified follow-up handle. A launch response alone does not prove follow-up delivery. Instruct the coordinator to activate the `exec-plans` skill.

- Reuse the **integration coordinator** across merge waves, progress updates, and final checks. Give it bounded assignments; leave it idle between waves instead of assigning an indefinite wait. It should handle deterministic commits and status checks directly when safe.

- Optionally use an **exploration subagent** to conduct any exploration required by the tasks - relevant codebase files or external documentation. Brief it with the needed context, acceptance criteria, and known negative cases, using context pointers where those facts are already available. Ensure the exploration subagent can save files - it should save its markdown notes in a directory next to the plan, accessible by all future subagents. Keep the notes within authorized scope.

- **Implementer subagents** should run in the background when their tasks can progress independently.
- After the coordinator acknowledges readiness, start one implementer. Assign one task per implementer. For each ready task in the active milestone, reuse an eligible idle implementer or start another when capacity allows.
- Brief each implementer with its task, base revision, write scope, assigned acceptance checks, and constraints that could invalidate its work. Give it the entry path, a direct link to its assignment, and the specific prerequisite decisions, results or research notes it needs. Send interface changes to affected owners as soon as they are known. Name the repository skills the worker must activate. Include the verified worktree path and require the scoped commit procedure below. Have the worker confirm its base before editing.

## Commit and hand back work

Bring the integration tip into the worker branch before final verification when commits are authorized. Implementers own acceptance evidence for assigned criteria. Choose evidence that demonstrates each criterion. For checks required by the user, repository, or plan, reuse retained evidence when revision, command, environment, and outcome match; run checks with missing or mismatched evidence, plus any fresh/local run explicitly required by the plan, repository, or user. Only the assigned implementer edits its task page. Record results there.

If commits are forbidden, report the worktree, edits and evidence and stop before commit or merge.

Before every commit, activate the `commit` skill and retain its safety, message, attribution and validation checks. For known task scope this procedure overrides broad staging and confirmation about unrelated staged files. Before staging, inspect staged and unstaged changes in every assigned file. Preserve mixed edits and pause the affected commit if ownership is ambiguous or any assigned file contains unrelated changes. Stage exact paths with `git add -- <paths>`. Recheck both the staged diff and working files immediately before committing. Stop if either changed unexpectedly. Preserve known unrelated staging with `git commit --only -F <message-file> -- <paths>` without asking again.

Require a clean worker checkout before handoff. Preserve unexpected changes and continue independent work. Report base and tested revisions, commands, environments, outcomes, evidence links, interface changes, and blockers to the coordinator, then stop.

## Integrate and verify milestones

Have the coordinator confirm the tested tip, scope and passing task evidence before merging each branch into integration. Resolve conflicts in the worker checkout and repeat verification before retrying. After each merge recompute readiness and repeat batch preparation for new assignments. Slow dispatch when integration or CI falls behind. Continue authorized work without routine approval pauses.

The coordinator owns integration checks. At each checkpoint reconcile milestone Status and Acceptance, Progress, Concrete Steps and Outcomes together. Keep verified tasks done when combined checks remain open. For a single file, the coordinator records the integration revision, verification results, and unresolved dependencies. For split plans, report evidence to the parent, who reconciles the milestone and shared entry together at the checkpoint. A replacement coordinator resumes from the checkpoint and assignment links. Check plan size and reconcile evidence and blockers before advancing milestones.

For each required check, match evidence to its intended revision, command, environment, and outcome. If a required check lacks matching evidence, attempt the specified check on its intended revision before classifying it as blocked. Report the observed outcome; if the attempt fails or a concrete prerequisite is missing, leave acceptance open and report that evidence or prerequisite. Preserve baseline failures. Run any fresh/local check explicitly required by the plan, repository, or user on the intended revision. Use the final integrated revision for integration acceptance. Record the integration branch and exact revision, required build/test commands, outcomes, and evidence. Report local and CI separately. A local handoff may report CI pending or unavailable; leave any milestone requiring CI open until it passes on the matching revision.

## Correct merged defects

For integration, CI or review failures, inspect the full log. Assign an in-scope correction from the current integration tip in a separate worktree. Verify its scope, committed result and affected checks. Immediately before merging recheck both tips, the selected branch, clean state and affected paths including ignored files and symlinks. Use `git merge --ff-only --no-overwrite-ignore <verified-target>`. Preserve collisions. If either tip moves or the merge fails, stop, reassess and reverify from the new base. Confirm the resulting tree matches the tested target, rerun affected milestone checks on integration and renew revision-specific CI and approvals.

## Code review fix cycle

1. Begin only when all tasks and required milestone checks have passed. Before each round refresh the verified integration tip as target and keep the original authorized review base. Narrow only with approval.
2. Activate the `code-review-biaxis` skill. Give both independent reviewers the plan, assignments, full base and target IDs, diff and commit list. Require each to run `git diff <BASE>...<TARGET>` and `git log <BASE>..<TARGET> --oneline`. Await both results. Repeat mismatched reviews. If the tip changes, reverify acceptance and repeat both reviews on the new target.
3. Track in-scope findings as tasks. Assign one implementer to repair them using the correction procedure above. Prefer the original implementer for narrow fixes. After verification repeat both reviews on the corrected target, preferably with the original reviewers. Substitute when unavailable and use fresh reviewers for independent rediscovery. Limit review and repair to three rounds. Report unresolved findings or unreviewed changes and leave completion open.

## Close out

Confirm all tasks, acceptance evidence and both reviews cover the final integrated work. Record review fixes and verification results in the plan's Outcomes & Retrospective. Remove only owned worker worktrees with stopped writers, no outstanding changes (including untracked and ignored files), and tips merged into integration. Delete merged worker branches without force. Preserve integration and unrelated work.
