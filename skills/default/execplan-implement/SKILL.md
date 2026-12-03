---
name: execplan-implement
description: ExecPlan implementation workflow. Use when implementing ExecPlans (`plan.md` + `plan.json`) and you are the parent agent. Do not use if you are a subagent being delegated to.
compatibility: Requires background subagent dispatch, Python 3.9+, and Git worktrees.
---

# ExecPlan Implementation

You are the parent orchestrator driving a committed ExecPlan v1 directory (`<plan-dir>/plan.json`) to completion on a single integration branch using `<skill-dir>/scripts/implement.py` (stateless over Git and receipts). Do **not** spawn a persistent integration coordinator or use `delegate-to-subagents`/`scheduler.py`. Activate `exec-plans` **only** if mid-execution scope or architecture changes require revising `plan.md` or `plan.json`.

## Routing and Pre-Plan Exploration

- Activate `subagent-model-router` once per session and inspect its `route.py --help` once before the first routing evaluation.
- Run `route.py` once per assignment, including follow-up reuse of an idle worker after confirming its prior assignment completed. Match the returned model and explicit effort; omit `reasoning_effort` when `effort_policy` is `host_default`. Keep routing metadata out of worker briefs.
- Optional read-only exploration (including pre-plan exploration when no plan edits or implementation are requested) may run without invoking `implement.py` or requiring a Git repository.

## Authorization Modes

Map user constraints directly to `--mode` on every `<skill-dir>/scripts/implement.py --plan <plan-dir> --mode <mode>` call:
- `read-only`: user forbids edits, branches, or commits. Run only `frontier` (or `closeout`), leave the repository untouched, and report blockers or ready work.
- `no-commit`: user forbids Git commits. A no-commit `handback` ends that task with an unstaged receipt and `tested_sha: null`. Report the worktree and receipt, and stop before merge. Stage a merge only for an existing committed passing receipt with a tested SHA, then stop for the user to resolve the staged merge.
- `full` (default): authorized to create the integration branch, worktrees, commits, merges, milestone receipts, and cleanup.

## Live Assignment Tracking

Track every active worker in parent state: task ID, worker handle, pinned base SHA, write scope, and a bounded timeout. Dispatch independent ready tasks in parallel only when their `write_scope` patterns do not overlap; serialize intersecting scopes. If a worker stalls past its timeout, check in once for status and ETA; before takeover, redispatch, or worktree cleanup, confirm the worker and any background writers have stopped.

## Execution Loop

1. **Diagnose frontier.** Run `implement.py --plan <plan-dir> --mode <mode> frontier` to inspect `integration_fork_point`, `active_milestone`, `merge_ready`, `active_worktrees`, `dispatch_ready`, `milestone_ready`, `milestones_pending_external`, and `closeout_ready`.
2. **Prepare worktree & brief worker.** For each ready task in the active milestone, run `implement.py --plan <plan-dir> --mode <mode> worktree create <task-id>`. Brief the routed worker with its task ID, worktree path, pinned base SHA, `write_scope`, `outputs`, relevant `DEC-NN` sections from `plan.md`, optional `brief_file`, and the exact `<skill-dir>/scripts/implement.py` path. Instruct the worker to commit code changes via the `commit` skill in `full` mode (skipping commits in `no-commit` mode) and finish by running `implement.py --plan <plan-dir> --mode <mode> handback <task-id>`, then stop.
3. **Recover and merge.** If `handback` returns `checks_failed`, brief an ephemeral worker to read the off-repo `log_path`, fix the failure within the task's `write_scope`, and run `handback` again in the worker worktree. Wait for that worker's passing receipt. For each `merge_ready` task, run `implement.py --plan <plan-dir> --mode <mode> merge <task-id>`. Clean merges and `write_scope` checks happen directly without a coordinator. On `conflict` or `scope_violation_on_merge`, have an ephemeral worker resolve the issue and hand back before retrying `merge`.
4. **Verify milestones and record promotion approval.** Run `implement.py --plan <plan-dir> --mode <mode> verify-milestone <m-id>` for `milestone_ready` entries. Record real external `ci` or `manual` evidence with `--record-json '{"id":...,"outcome":...,"tested_sha":...,"ref":...,"summary":...}'` on a code-tree-equivalent SHA. When a promotion needs approval from its own milestone, record that approval with `verify-milestone <m-id> --record-json ...` before `milestone_ready`. Expect the milestone to remain `open` while promotion is outstanding. Refresh `frontier` and dispatch promotion when ready.
5. **Code review fix cycle.** After all tasks merge, run `code-review-biaxis` against `integration_fork_point` (max 3 iterations). Give its Spec reviewer `plan.md`, `plan.json`, and the task briefs referenced by `plan.json` as the plan's contract. Wait for both review results before closeout. Reject out-of-scope suggestions, commit in-scope fixes via `commit`, and re-run `verify-milestone` on affected milestones.
6. **Close out.** Run `implement.py --plan <plan-dir> --mode <mode> closeout` to verify every milestone is `met` and code-tree-equivalent where required, and clean up plan worker worktrees and branches while preserving the integration branch.
