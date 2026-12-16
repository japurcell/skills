---
name: execplan-implement
description: ExecPlan implementation workflow. Use when implementing ExecPlans (`plan.md` + `plan.json`) and you are the parent agent. Do not use if you are a subagent being delegated to.
compatibility: Requires background subagent dispatch, Python 3.9+, and Git worktrees.
---

# ExecPlan implementation

As parent, complete the committed v1 plan (`<plan-dir>/plan.json`) on one integration branch. **Delegate implementation, recovery and review to background subagents.** Never spawn a persistent integration coordinator or use `delegate-to-subagents` or `scheduler.py`. Activate the `exec-plans` skill only when mid-execution scope or architecture changes require revising `plan.md` or `plan.json`.

Optional read-only exploration, including pre-plan discovery without requested edits or implementation, requires neither a Git repository nor `implement.py`.

## Worker assignments

- Activate the `subagent-model-router` skill once per session. Inspect `route.py --help` once before the first routing decision. Run `route.py` once per assignment, including idle reuse after confirming prior completion. Match model and explicit effort. Omit `reasoning_effort` for `effort_policy: host_default`. Exclude routing metadata from briefs.
- Track each active task ID, worker handle, pinned base SHA, write scope and bounded timeout. Parallelize independent ready tasks only for disjoint `write_scope` patterns. Serialize overlaps.
- On timeout, check once for status and ETA. Confirm worker and background writers stopped before takeover, redispatch or worktree cleanup.

## Authorization

Prefix every implementation subcommand, including worker handbacks, with `<skill-dir>/scripts/implement.py --plan <plan-dir> --mode <mode>`. Choose by user permission.

- `no-commit` when edits and branches are allowed but commits are forbidden. For an unmerged task, report the worktree and unstaged receipt (`tested_sha: null`) after `handback` and stop before merge. Only an existing committed passing receipt with a tested SHA permits staging a merge. Leave it staged for the user to resolve.
- `read-only` when the user forbids edits or branch creation. Run only `frontier` or `closeout`, change nothing and report blockers or ready work.
- `full` otherwise. Integration branch creation, worktrees, commits, merges, milestone receipts and cleanup are authorized.

## Execution loop

1. Run `frontier` to inspect `review_range`, `integration_fork_point`, `active_milestone`, `merge_ready`, `active_worktrees`, `dispatch_ready`, `milestone_ready`, `milestones_failed`, `milestones_pending_external`, and `closeout_ready`. Never infer freshness from `HEAD`, branch tip, first invocation or absent receipts. For an unknown initial range, check fresh-start eligibility before deciding whether to stop.

2. **Prepare and dispatch.**

   - **Fresh start only** (`full` or `no-commit`). Require explicit fresh assignment or witnessed plan creation, plus confirmation of no prior execution. Resolve the integration tip with `git rev-parse --verify refs/heads/<branch>^{commit}` (source tip for a new branch). Even if the initial range is unknown, run `--branch <branch> worktree create <task-id> --start-execution <expected-sha>` once with that full SHA to establish the baseline. The CLI checks plan contract, receipts, worker branches, worktrees and baseline before branch selection or creation. Omit the flag on resume, including clones.
   - **Resume after a committed contract revision only** (`full` or `no-commit`). If `frontier` says the current contract differs from the original baseline or latest verified rebind, confirm the revision is authorized. Copy the full `head_sha`, original `fork`, and `review_range.contract_sha256` from the same `frontier` result. Run `<skill-dir>/scripts/implement.py --plan <plan-dir> --mode <mode> --branch <branch> rebind --target-sha <HEAD> --confirm-target-sha <HEAD> --expect-head-sha <HEAD> --expect-fork-sha <fork> --expect-contract-sha <fingerprint>`. Require `status: rebound` or `already_rebound`, then refresh `frontier`. Rebind requires a clean integration checkout and appends local, hash-linked branch-config evidence; it never replaces the original baseline/fork, edits receipts or worktrees, narrows `fork..head`, or establishes a fresh execution. The evidence is not a signed attestation. Treat any rejection or interrupted append as a stop condition and inspect `frontier` before proceeding. Read-only mode cannot rebind.
   - Prepare each remaining ready task (all on resume) with `--branch <branch> worktree create <task-id>`. Require each creation or reuse to succeed.
   - **Before routing or briefing**, refresh `frontier` after preparation on the selected branch. Match branch and full head to the current pinned tip. Check `review_range` fork, baseline, relationship, extra range, changed-file count and reason. If still unknown or different from the authorized range, show possible ranges and suspend dispatch. Record why and the chosen full base and target before restarting. Reconfirm scope on resume or target change.
   - Before the first worker spawn, post a concise progress update recording the selected branch and head, full fork and baseline, authorized range and changed-file count, range reason, and chosen full review base and current target with why that range is authorized. Do not route or brief a worker until this record exists. Use **unabbreviated SHAs** throughout this update.
   - Spawn each routed worker with its task ID, returned worktree path and pinned base SHA (preserve despite integration advances), `write_scope`, `outputs`, relevant `plan.md` `DEC-NN` sections, optional `brief_file` and exact `<skill-dir>/scripts/implement.py` path. Instruct it to activate the `commit` skill for code commits in `full`, skip commits in `no-commit`, then run the prefixed `handback <task-id>` and stop.

3. **Recover and merge.** If `handback` returns `checks_failed`, the parent must not fix it directly. Spawn an ephemeral worker to read the off-repo `log_path`, fix the failure within the task's `write_scope`, and run `handback` again in the worker worktree. Wait for that worker's passing receipt.

   Run `merge <task-id>` directly (CLI checks `write_scope`) for each `merge_ready` task. On `conflict` or `scope_violation_on_merge`, have an ephemeral worker resolve and hand back before retrying merge.

4. **Verify milestones.** Run `verify-milestone <m-id>` for each `milestone_ready` entry. For real external `ci` or `manual` evidence on a code-tree-equivalent SHA, append `--record-json '{"id":"<check-id>","outcome":"<pass-or-fail>","tested_sha":...,"ref":...,"summary":...}'`. Use the declared check ID and literal `pass` or `fail`.

   Use `milestones_failed` and `milestones_pending_external` together. Pending or unavailable evidence calls for fresh external evidence. Honor denials and get owner authorization for any new scope.

   For a defect within a merged task's authorized scope, delegate from the pinned integration tip. Create a separate registered checkout on a dedicated branch with `git worktree add -b <correction-branch> <path> <base>`. Give the worker the original task scope and authorization mode, and ask for the exact checkout root and, in full mode, its full committed target. Keep the checkout until acceptance and confirm all writers stopped. Preserve the plan, original task receipt and authorized review base. Reserve `handback` for unmerged tasks.

   On the clean integration branch, run `--branch <branch> verify-correction <task-id> --base <full-sha> --worktree <path>`. In `no-commit`, omit `--target`, then report the verified uncommitted checkout and checks and stop. In `full`, add `--target <full-sha>` for the clean committed correction. Fix or report failed gates before integration. Recheck both tips, the integration branch and cleanliness immediately before running `git merge --ff-only --no-overwrite-ignore <target>`. If either tip moved or the merge would diverge, stop, reassess scope and verify again from the new base. Confirm the resulting tree and original receipt bytes. Rerun affected milestone checks, obtain fresh CI and revision-bound approvals, and keep the milestone open until verified. Review the original authorized range through the new target.

   **Promotion gated by its own milestone.** Record real approval with `verify-milestone <m-id> --record-json ...` **before** `milestone_ready`. Approval leaves the milestone `open` until promotion completes. Refresh `frontier`. Dispatch promotion on `dispatch_ready` without waiting for `milestone_ready`.

5. **Review and fix** (maximum three iterations). Once all tasks and required milestones verify, refresh `frontier` on the selected branch. Match branch and full head to the pinned review target. For unknown or changed ranges, stop and record why and the chosen full base and target before review. Narrow only with approval.

   Activate the `code-review-biaxis` skill and spawn both reviewers. Never substitute parent review. Give each reviewer the captured diff and commit list. Include both literal commands in each prompt with authorized full SHAs substituted (never moving refs or abbreviations). Require each reviewer to run both.

   - `git diff <BASE_SHA>...<TARGET_SHA>`
   - `git log <BASE_SHA>..<TARGET_SHA> --oneline`

   Give the Spec reviewer the contract (`plan.md`, `plan.json` and its referenced task briefs). Wait for both results before closeout. If evidence shows another target, stop and repeat review on pinned IDs before acceptance. Reject out-of-scope suggestions. Activate the `commit` skill for in-scope fixes and rerun `verify-milestone` for affected milestones. Prefer the original reviewer to verify each fix, substituting when necessary. Require both independent reviews on the corrected target.

6. **Close out.** In `full`, document any review fixes and verification results in `<plan-dir>/accomplishment-report.md` and commit it. Run `closeout` to verify every milestone is `met` and code-tree-equivalent where required, and clean up plan worker worktrees and branches while preserving the integration branch.
