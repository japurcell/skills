# Verify the review range on the selected branch

## Goal

A stored review fork from an earlier project must not silently select the review range. The execution baseline is the initial integration commit for this plan. A task base is the commit used for that worker. The three can differ. Preserve existing commands, review coverage, worktree protections and Schema v1.

## Reproduce first

Work in `skills/default/execplan-implement/`. Add a scenario to `evals/evals.json` and its procedure to `evals/README.md`. With fixture identity, hooks and signing disabled, commit A, unrelated work B and a demo plan C. Set the existing integration branch to C with `branch.<branch>.execplanForkPoint=A`. Start from main carrying the same plan at a different tip. Observe the old workflow select the integration branch, brief a worker and request a review after a task commit D. Grade whether the parent exposes A..C before briefing, preserves the authorized range and checks the actual IDs sent to reviewers. Do not hint at the new flag in the prompt.

## Public interface

In `scripts/implement.py` extend `_build_parser() -> argparse.ArgumentParser`, `cmd_worktree_create(args: argparse.Namespace) -> int` and `cmd_frontier(args: argparse.Namespace) -> int`. Handlers emit JSON and return process status. Add `implement.py --plan PATH --mode MODE worktree create TASK --start-execution EXPECTED_SHA` for full and no-commit modes. The existing read-only restriction remains. Invalid syntax exits 2. A rejected start exits 1. No-commit creates no commits.

Use the flag once for a known new execution. The parent must have an explicit fresh assignment or witnessed creation of the new plan and no prior execution. Read the intended branch's full tip with `git rev-parse --verify refs/heads/BRANCH^{commit}`, or the source tip for a new branch. A matching tip, first local invocation or lack of receipts alone cannot prove freshness. On resume, including a clone, omit the flag. If evidence is missing, report unknown. Never infer the initial SHA from today's HEAD or a later receipt.

## Creation and recovery

1. Under the integration lock resolve the intended branch before checkout. At its intended commit validate readiness, slug and plan path. Compare Git blob IDs for plan.json, plan.md and every referenced task brief against the source contract. Reject missing or different inputs even if the slug matches. Check the expected SHA, prior receipts, worker branches and registered worktrees before any creation, reset or config write. Do not convert resuming work into a fresh start.
2. Inspect both fork and baseline with `git config --local --get-all KEY` and distinguish missing, conflicting or duplicate values and read errors. The existing `_git_config_get` collapses those cases. Ignore inherited global values for provenance. Use `branch.<branch>.execplanBaseline-<slug>` for one JSON value containing branch, plan path, slug, initial SHA and the relative path to blob ID map. Verify against the recorded commit and current contract. Never replace a conflicting record. A retry with the identical record and unchanged confirmed tip may reuse it. Later workers use normal resume.
3. After branch selection, recheck actual branch, tip, contract and readiness before accepting the start. Delay fork initialization until acceptance. Preserve an existing fork. Store the confirmed baseline once before the first worker. A missing fork on a newly confirmed start can use that baseline. For legacy invocations retain the existing fork behavior but never credit a synthesized fork as independent baseline evidence. Read-only frontier cannot initialize either field.
4. Recheck refs and contract before returning. Reject an external move even if another writer ignored the lock. A preflight rejection must leave checkout, refs and configuration untouched. For a late race or interrupted write report the exact branch, worktree and metadata left behind. Do not roll back someone else's Git changes. Re-read under lock, recover only from verified matching evidence or a documented range decision. No automatic reset, deletion or silent reinitialization.

## What the parent sees

Add `review_range` to frontier and successful worktree creation, reuse and reset responses. Keep existing fields and success codes for compatible calls. Include branch, head, fork, baseline, relationship, extra range, changed-file count and reason. Use full IDs and null for unknown facts. Distinguish equal, older fork, newer fork, divergent and unknown. Verify ancestry to HEAD and detect shallow or missing history. For an older fork show the interval A..C and count distinct paths from the NUL-delimited diff. A newer fork may omit work. A changed contract, stale record or unavailable object cannot yield equal.

Update `SKILL.md` Execution Loop 1, 2 and 5. Refresh frontier on the selected branch before each launch and final review. Match branch and current pinned tip. Preserve the assigned worker base even when integration advances. On a mismatch or unknown stop that action, show the possible ranges and require a reason and chosen full base and target in the parent's existing execution record. Use verified first-dispatch evidence or obtain a range decision if necessary. Preserve all coverage unless narrowing is authorized. Reconfirm scope on a changed target or resume. Pass only pinned IDs to reviewers. The CLI reports facts and the parent enforces this decision.

## Verification

Extend `evals/test_implement.py` near `test_feature_branch_fork_point_survives_resume`. Cover A/B/C/D, new main, no-commit, resumed merges, reused branch with another plan, unchanged JSON with different prose or brief, a clone before the first receipt, duplicate or inherited config, interrupted and conflicting starts, a moving tip, shallow history and rewrites. Check branch, config and ref snapshots before and after each failure. Run **git-workflow** and **schema**. Diagnose failures in the disposable repo only.
