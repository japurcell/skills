---
name: execplan-implement
description: ExecPlan implementation workflow. Use when implementing ExecPlans (`plan.md` + `plan.json`) and you are the parent agent. Do not use if you are a subagent being delegated to.
compatibility: Requires background subagent dispatch, Python 3.9+, and Git worktrees.
---

# ExecPlan implementation

Implement committed v1 `<plan-dir>/plan.json` on one integration branch using background workers for implementation, recovery and review. Activate the `exec-plans` skill only when scope or architecture changes require plan revision.

Exploration alone needs no Git or CLI.

## Before opening any worker skills

For writable task dispatch, finish this checklist in order. Until the range report is visible, do not open the assignment procedure, router or other worker skills, or run routing commands (including help). This includes exploratory and batched calls.

1. Run the first `frontier` for inspection only. Establish execution and identify assignments. Match a failed handback’s `task_id` to `active_worktrees`. Exclude tasks with current merged receipts.
2. Prepare each assignment before refreshing the frontier.
   - Require successful `--branch <branch> worktree create <task-id>` for each remaining `dispatch_ready` task (including prepared workers on resume) and registered clean, aligned recovery workers with zero ahead commits, even if `checks_failed` and absent from `dispatch_ready`.
   - For owned dirty or ahead recovery, including failed handback or merge conflict, inspect the registered checkout with `git -C <path> status --short --branch`. Verify its task path, branch and HEAD. Compare HEAD with the failed `tested_sha` when present. Verify the original base and inspect the scoped diff and any staged, unstaged or untracked changes. Confirm ownership and stopped writers, then reuse in place without reset. Preserve ambiguous work and continue independent assignments.
   - Retain the worker `path` and original `base_sha` despite integration advances.
3. Immediately after preparing the batch, run one shared `--branch <branch> frontier` refresh, even if nothing changed. Verify the refreshed range, then count its files with `git diff --name-only <REVIEW_BASE>...<TARGET>` using those pins.
4. Post the user-visible range report, then follow Dispatch step 5 before briefing or spawning.

## Permissions

Prefix implementation commands (including handbacks) with `<skill-dir>/scripts/implement.py --plan <plan-dir> --mode <mode>`. Use full SHAs throughout.

- `read-only` if edits or branch creation are forbidden. Run only `frontier` or `closeout`, report blockers or ready work and stop without changes.
- `no-commit` if commits are forbidden but edits and branches allowed. After `handback` on unmerged work, report worktree and unstaged receipt (`tested_sha: null`) and stop. Only existing committed passing receipts with tested SHAs permit staging merges for user resolution.
- Otherwise an implementation request authorizes `full` execution of the named plan through branch and worktree creation, commits, merges, milestone receipts, review and cleanup. Honor explicit restrictions and owner gates.

On the first `worktree create`, use `--desktop-worktrees` on Codex Desktop or `--worktree-root <canonical-absolute-path>` when another host requires a custom location. Reuse the recorded location. Creation probes Git metadata and destination before recording execution. Report host grants separately and attach Desktop checkouts as required.

## Establish the range

Inspect `frontier` for `review_range`, `integration_fork_point`, `active_milestone`, `active_worktrees`, and readiness, failure and pending fields below. Continue only in writable modes.

- **Locate execution.** Pin the validated plan commit, branch and starting revision from handoff, explicit first-run assignment, witnessed creation or initial plan introduction at the intended tip. Check history, available original or shared records, frontier, refs, receipts and worktrees. Resume verified runs with the original fork and baseline. Missing clone-local records cannot establish freshness. Recover missing history from original records before asking for unresolved facts.
- **Fresh start.** With no prior run evidence, resolve the existing integration tip with `git rev-parse --verify refs/heads/<integration-branch>^{commit}`, or use the checked-out source tip for a new integration branch. Require that tip to match the verified starting revision. If the validated plan commit differs, compare the `plan.md`, `plan.json` and referenced brief blobs at both commits. Matching blobs permit starting at the verified revision. Investigate mismatches before creating a worktree. A primary branch named in the handoff (e.g. `main`) is the source only. Name a distinct non-primary integration branch and leave the primary branch unchanged unless separately authorized. Run `--branch <integration-branch> worktree create <task-id> --start-execution <expected-sha>` once without separate confirmation. Let the CLI select or create the branch after preflight. Never reconstruct a lost baseline from today's tip or use the flag on resume.
- **Rebind.** On clean integration, take `head_sha` and `review_range` fields `fork` (original), `contract_sha256` (fingerprint), `evidence_sha256` (baseline and proofs) from one `frontier`. Repeated target pins check an authorized rebind. Use `--branch <branch> rebind --target-sha <HEAD> --confirm-target-sha <HEAD> --expect-head-sha <HEAD> --expect-fork-sha <fork> --expect-contract-sha <fingerprint> --expect-evidence-sha <evidence>`.
  - **Stop if checkpoints cover only some proofs** (e.g. one of three). For existing proofs with zero checkpoints require `review_range.legacy_preview`. Show full range, baseline, ordered proofs and evidence hash. Require explicit operator acceptance of those records and unsigned history’s tampering and truncation risks before appending `--accept-unsigned-history` (checkpoints only). Coordinated rewrites can defeat checkpoints.
  - For separately authorized committed revisions, omit that flag. Every prior proof must have its own checkpoint. Preserve baseline, fork, range, receipts and worktrees.
  - After `checkpointed`, `already_checkpointed`, `rebound` or `already_rebound`, refresh `frontier` and record the full authorized range before dispatch. On failure or stale pins, stop and inspect `frontier`. Never restart or rewrite evidence.

## Dispatch

1. **Active tasks keep their IDs**, including changed stop conditions. Shared `plan.md` changes invalidate all tasks. Prerequisite changes can invalidate dependents. For `stale_task_receipts`, preserve Git history and refresh ready workers with `worktree create`. Resolve dirty or divergent work with its owner before reuse.
   - **Only on explicit retirement**, commit the old task ID and receipt blob in `plan.md`. Replace the task in `plan.json` with a fresh ID and redirect dependencies and milestone gates. Verify unchanged bytes via `frontier.historical_task_receipts`. Never reuse retired IDs or count history as current proof.
   - Both refreshed and replacement tasks require fresh passing handback and merge before milestone verification.
2. Prepare the task checkouts as required by the opening checklist before routing.
3. Apply the opening checklist’s refreshed range checks. Match pinned branch and head. Verify ancestry, fork, baseline, contract and intervening or extra commits. Advance only through verified in-scope merges, corrections and bookkeeping, keeping the review base. Investigate unexpected commits and pause only affected work while range or scope is unresolved.
4. **Send the user-visible range update now.** If progress is visible only between calls, finish the frontier call first. Include branch, head, fork, baseline, full authorized range, range reason, review base, target and authorization rationale. Include the full-range file count. Report `frontier.review_range.changed_file_count` separately as the extra fork-to-baseline count. Do not wait for a reply.
5. Only after the range report is visible, read and follow the [assignment procedure](references/assignment.md).
6. Parallelize independent ready tasks with disjoint `write_scope`. Brief task ID, path, pinned base, scope, `outputs`, relevant `plan.md` DEC-NN sections, optional `brief_file` and exact `<skill-dir>/scripts/implement.py` path. In full mode, activate the `commit` skill and keep its safety, message, attribution and validation rules. For known scope, this procedure supersedes its broad staging and confirmation. Stage exact task paths with `git add -- <paths>` and recheck. Preserve known unrelated staging using `git commit --only -F <message-file> -- <paths>` without asking. Pause for ambiguous ownership. Have workers follow this in full mode, skip commits in `no-commit`, and run prefixed `handback <task-id>` before stopping. Outside receipt-only recovery, remaining dirt blocks full-mode handback. Preserve it and continue independent ready work. Resolve worker questions from the plan, repository and prior authorization. A worker stop leaves independent ready work available.
7. Track ID, handle, base, scope and bounded timeout. After an empty wait, recheck `frontier` and receipts for progress, then keep waiting for active workers. On actual timeout request status and ETA once. Confirm worker and writers stopped before takeover, redispatch or cleanup.

## Merge and verify

- For `checks_failed`, require the ephemeral recovery worker to read the actual off-repo `log_path` even when given a log tail, fix within scope in the task worktree and produce a passing `handback`.
- Run `merge <task-id>` directly for each `merge_ready` task (CLI checks scope). Delegate `conflict` or `scope_violation_on_merge` to an ephemeral worker for resolution and handback before retry.
- Run `verify-milestone <m-id>` for each `milestone_ready` entry. For real `ci` or `manual` evidence on a code-tree-equivalent SHA append `--record-json '{"id":"<check-id>","outcome":"<pass-or-fail>","tested_sha":...,"ref":...,"summary":...}'` with declared ID and literal `pass` or `fail`.
- Inspect `milestones_failed` and `milestones_pending_external`. Perform available manual inspections and retrieve CI evidence. Honor denials, obtain real signoff for explicit gates and get authorization for new scope. Continue independent ready work when a gate remains pending.
- For promotion gated by its own milestone, record real approval with `verify-milestone <m-id> --record-json ...` **before** `milestone_ready`. Refresh `frontier`, dispatch on `dispatch_ready` and keep the milestone open until promotion completes.

### Merged defects

Preserve plan, receipt and authorized review base. Reserve `handback` for unmerged or stale tasks.

1. From pinned integration tip create a dedicated checkout with `git worktree add -b <correction-branch> <path> <base>` at a distinct non-worker path under the selected branch's `frontier.worktree_root`. Delegate within original scope and mode. Require exact checkout root and, in full mode, committed target. Confirm writers stopped and retain checkout until acceptance. After acceptance, verify the owned checkout is clean including untracked and ignored files, the correction branch still pins the accepted tip and integration contains it. Remove that worktree and delete the merged branch without force. Preserve dirty, changed or unrelated artifacts.
2. On clean integration run `--branch <branch> verify-correction <task-id> --base <full-sha> --worktree <path>`. In `no-commit`, omit `--target`, report verified uncommitted checkout and checks, then stop. In `full`, add `--target <full-sha>` for clean committed correction. Fix or report failed gates before integrating.
3. Recheck both tips, integration branch and cleanliness immediately before `git merge --ff-only --no-overwrite-ignore <target>`. On movement or divergence stop, reassess scope and reverify from new base. Confirm tree and original receipt bytes. Rerun affected milestone checks. Keep open until verified with fresh CI and revision-bound approvals. Review original authorized range through new target.

## Review and closeout

Once tasks and required milestones verify, refresh selected-branch `frontier`. Apply dispatch range checks and give both reviewers the new pinned target. For unresolved ranges, record reason, base and target and pause review. Narrow only with approval.

Activate the `code-review-biaxis` skill and spawn both independent reviewers. Parent review cannot substitute. Supply the skill and each reviewer the verified full base and target IDs, `plan.md`, `plan.json` and referenced briefs. Include captured diff, commit list and both commands with full SHAs in each brief. Require both reviewers to run both.

- `git diff <BASE_SHA>...<TARGET_SHA>`
- `git log <BASE_SHA>..<TARGET_SHA> --oneline`

Await both results on the pinned IDs. Repeat mismatched reviews before acceptance. Reject scope creep. For in-scope fixes, activate the `commit` skill and use the scoped commit procedure. Rerun affected `verify-milestone` checks and require both reviews on the corrected target. Prefer original reviewers, substituting when needed. Limit review and fixes to three iterations.

In `full`, continue through both reviews, the report and cleanup before ending unless blocked. Document review fixes and verification results in `<plan-dir>/accomplishment-report.md` and commit it. Check `closeout_ready`. Run `closeout` to confirm all milestones `met` and code-tree equivalence where required. Full cleanup removes worker worktrees and branches, preserving integration.
