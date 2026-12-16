---
name: execplan-implement
description: ExecPlan implementation workflow. Use when implementing ExecPlans (`plan.md` + `plan.json`) and you are the parent agent. Do not use if you are a subagent being delegated to.
compatibility: Requires background subagent dispatch, Python 3.9+, and Git worktrees.
---

# ExecPlan implementation

Implement committed v1 `<plan-dir>/plan.json` on one integration branch. Delegate implementation, recovery and review to background subagents. Activate the `exec-plans` skill only for mid-execution scope or architecture changes requiring plan revision.

Read-only exploration (including pre-plan discovery) needs neither Git nor this CLI.

## Permissions

Prefix implementation commands (including handbacks) with `<skill-dir>/scripts/implement.py --plan <plan-dir> --mode <mode>`. Use full SHAs throughout.

- `read-only` if edits or branch creation are forbidden. Run only `frontier` or `closeout`, report blockers or ready work and stop without changes.
- `no-commit` if commits are forbidden but edits and branches allowed. After `handback` on unmerged work, report worktree and unstaged receipt (`tested_sha: null`) and stop. Only existing committed passing receipts with tested SHAs permit staging merges for user resolution.
- Otherwise `full` permits integration branch creation, worktrees, commits, merges, milestone receipts and cleanup.

## Establish the range

Inspect `frontier` for `review_range`, `integration_fork_point`, `active_milestone`, `active_worktrees`, and readiness, failure and pending fields below. Continue only in writable modes.

- **Fresh start.** Even for unknown ranges, require confirmation of no prior execution and either explicit fresh assignment or witnessed plan creation. Never infer freshness from HEAD, branch tip, first invocation or missing receipts. Resolve integration tip (source for new branch) with `git rev-parse --verify refs/heads/<branch>^{commit}`. Run `--branch <branch> worktree create <task-id> --start-execution <expected-sha>` once at that tip. Preflight checks contract, receipts, worker branches, worktrees and baseline before branch selection or creation. Omit the flag on resume, including clones.
- **Rebind.** On clean integration, take `head_sha` and `review_range` fields `fork` (original), `contract_sha256` (fingerprint), `evidence_sha256` (baseline and proofs) from one `frontier`. Use `--branch <branch> rebind --target-sha <HEAD> --confirm-target-sha <HEAD> --expect-head-sha <HEAD> --expect-fork-sha <fork> --expect-contract-sha <fingerprint> --expect-evidence-sha <evidence>`.
  - **Stop if checkpoints cover only some proofs** (e.g. one of three). For existing proofs with zero checkpoints require `review_range.legacy_preview`. Show full range, baseline, ordered proofs and evidence hash. Require explicit operator acceptance of those records and unsigned history’s tampering and truncation risks before appending `--accept-unsigned-history` (checkpoints only). Coordinated rewrites can defeat checkpoints.
  - For separately authorized committed revisions, omit that flag. Every prior proof must have its own checkpoint. Preserve baseline, fork, range, receipts and worktrees.
  - After `checkpointed`, `already_checkpointed`, `rebound` or `already_rebound`, refresh `frontier` and record the full authorized range before dispatch. On failure or stale pins, stop and inspect `frontier`. Never restart or rewrite evidence.

## Dispatch

1. **Active tasks keep their IDs**, including changed stop conditions. Shared `plan.md` changes invalidate all tasks. Prerequisite changes can invalidate dependents. For `stale_task_receipts`, preserve Git history and refresh ready workers with `worktree create`. Resolve dirty or divergent work with its owner before reuse.
   - **Only on explicit retirement**, commit the old task ID and receipt blob in `plan.md`. Replace the task in `plan.json` with a fresh ID and redirect dependencies and milestone gates. Verify unchanged bytes via `frontier.historical_task_receipts`. Never reuse retired IDs or count history as current proof.
   - Both refreshed and replacement tasks require fresh passing handback and merge before milestone verification.
2. Require successful `--branch <branch> worktree create <task-id>` per remaining `dispatch_ready` task (all on resume). Retain each returned `path` and `base_sha` despite integration advances.
3. After preparation refresh selected-branch `frontier`. Verify pinned branch, head, range relationship and extra range. Reconfirm scope on resume or target change. For unknown or unauthorized ranges, show alternatives and suspend until authorized. **Before routing, briefing or spawning**, post branch, head, fork, baseline, full authorized range, changed-file count, range reason, review base, target and authorization rationale.
4. Activate the `subagent-model-router` skill once per session. Inspect `route.py --help` once before routing. Run `route.py` per assignment, including idle reuse after confirmed completion. Match model and explicit effort. Omit `reasoning_effort` for `effort_policy: host_default`. Exclude routing metadata from briefs.
5. Parallelize only independent ready tasks with disjoint `write_scope`. Give each worker task ID, path, pinned base, scope, `outputs`, relevant `plan.md` DEC-NN sections, optional `brief_file` and exact `<skill-dir>/scripts/implement.py` path. Instruct workers to activate the `commit` skill for full-mode code commits, skip commits in `no-commit`, run prefixed `handback <task-id>` and stop.
6. Track ID, handle, base, scope and bounded timeout. On timeout request status and ETA once. Confirm worker and writers stopped before takeover, redispatch or cleanup.

## Merge and verify

- On `checks_failed`, spawn an ephemeral worker to read the off-repo `log_path`, fix within scope in the task worktree and repeat `handback`. Wait for its passing receipt. Never fix directly.
- Run `merge <task-id>` directly for each `merge_ready` task (CLI checks scope). Delegate `conflict` or `scope_violation_on_merge` to an ephemeral worker for resolution and handback before retry.
- Run `verify-milestone <m-id>` for each `milestone_ready` entry. For real `ci` or `manual` evidence on a code-tree-equivalent SHA append `--record-json '{"id":"<check-id>","outcome":"<pass-or-fail>","tested_sha":...,"ref":...,"summary":...}'` with declared ID and literal `pass` or `fail`.
- Inspect `milestones_failed` and `milestones_pending_external`. Refresh pending or unavailable evidence. Honor denials. Obtain owner authorization for new scope.
- For promotion gated by its own milestone, record real approval with `verify-milestone <m-id> --record-json ...` **before** `milestone_ready`. Refresh `frontier`, dispatch on `dispatch_ready` and keep the milestone open until promotion completes.

### Merged defects

Preserve plan, receipt and authorized review base. Reserve `handback` for unmerged or stale tasks.

1. From pinned integration tip create a dedicated checkout with `git worktree add -b <correction-branch> <path> <base>`. Delegate within original scope and mode. Require exact checkout root and, in full mode, committed target. Confirm writers stopped and retain checkout until acceptance.
2. On clean integration run `--branch <branch> verify-correction <task-id> --base <full-sha> --worktree <path>`. In `no-commit`, omit `--target`, report verified uncommitted checkout and checks, then stop. In `full`, add `--target <full-sha>` for clean committed correction. Fix or report failed gates before integrating.
3. Recheck both tips, integration branch and cleanliness immediately before `git merge --ff-only --no-overwrite-ignore <target>`. On movement or divergence stop, reassess scope and reverify from new base. Confirm tree and original receipt bytes. Rerun affected milestone checks. Keep open until verified with fresh CI and revision-bound approvals. Review original authorized range through new target.

## Review and closeout

After tasks and required milestones verify, refresh selected-branch `frontier` and match branch and head to pinned target. If range changed or is unknown, stop and record why, base and target. Narrow only with approval.

Activate the `code-review-biaxis` skill. Spawn both independent reviewers. Never substitute parent review. Each prompt must include the captured diff, commit list and both commands with authorized full SHAs substituted. Require both reviewers to run both.

- `git diff <BASE_SHA>...<TARGET_SHA>`
- `git log <BASE_SHA>..<TARGET_SHA> --oneline`

Give the Spec reviewer `plan.md`, `plan.json` and referenced briefs. Await both results. If either reviewed another target, stop and repeat review on pinned IDs before acceptance. Reject scope creep. Activate the `commit` skill for in-scope fixes and rerun affected `verify-milestone` checks. Prefer original reviewers for fixes. Substitute when necessary. Require both reviews on corrected target. Limit review and fixes to three iterations.

In `full`, document review fixes and verification results in `<plan-dir>/accomplishment-report.md` and commit it. Check `closeout_ready`. Run `closeout` to confirm all milestones `met` and code-tree equivalence where required. Full cleanup removes worker worktrees and branches, preserving integration.
