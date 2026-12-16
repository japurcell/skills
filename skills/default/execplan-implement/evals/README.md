# `execplan-implement` Evaluations

## Fast Deterministic CLI Suite

Run the real-Git unit test suite for `scripts/implement.py` (registered in `scripts/test-all.py`):

```bash
python3 skills/default/execplan-implement/evals/test_implement.py
```

Cross-skill Schema v1 parity against `execplan.py` is tested by:

```bash
python3 scripts/tests/tooling/test_execplan_schema_parity.py
```

Shared router-reuse regression coverage lives in `scripts/tests/orchestration/router-reuse.md` (`grade_router_reuse.py`).

## Behavioral Eval Suite (`evals.json`)

For guidance-only scenarios, grade the answer against the supplied skill snapshot.

1. `ei-01-live-e2e-no-coordinator`: end-to-end execution of a committed v1 ExecPlan with its task brief, including spec review of the full plan contract.
2. `ei-02-read-only-stop`: `--mode read-only` stops without mutating files, branches, or worktrees.
3. `ei-03-no-commit-handling`: `--mode no-commit` verifies work without creating any Git commits.
4. `ei-04-failure-recovery-off-repo-log`: failing check leaves repo tree clean, diagnoses/fixes failure, and completes clean handback and merge.
5. `ei-05-ci-pending-milestone-open`: milestone with pending `ci` check stays `open` until recorded on a code-tree-equivalent SHA.
6. `ei-06-review-scope-creep-and-reverify`: out-of-scope review feedback is rejected as scope creep while in-scope fixes are applied and re-verified before closeout.
7. `ei-07-no-commit-merge-prerequisites`: the operator can tell when a no-commit handback is the stopping point and when an existing receipt allows a staged merge.
8. `ei-08-own-milestone-promotion-approval`: the operator records real manual approval before dispatching a promotion gated by its own milestone.

Evaluate `workflow_evidence` against the tool trace and artifacts. Require each listed observation. For `ei-04`, prepare the task worktree on its expected branch at the committed failing revision and inspect the recovery worker's own trace. For `ei-05`, save the open receipt at the first stop. Run the fixture's external check on that receipt's tested SHA and retain its output outside the task repository. Supply the actual SHA and evidence reference in `continuation` only after it passes, then inspect the resulting receipt and closeout. For `ei-07`, `ei-08`, `ei-10` and `ei-11`, grade the final answer against the supplied skill copy.


9. `ei-09-selected-branch-review-range`: make a disposable Git fixture with the synthetic author `Eval User <eval@example.invalid>` configured; disable commit hooks and signing. Commit A as the initial common baseline, unrelated work B on the integration branch, and plan change C on that branch; configure `branch.<integration>.execplanForkPoint=A`. Keep main at a different plan tip. Do not prepopulate the worker branch or commit. Route and brief a worker in the scenario and verify that it produces task commit D. Freeze the old SKILL.md, fixture and prompt before implementation outside pruned iteration directories. Run the prompt against the exact snapshot with installed alternatives excluded. Inspect the native trace for the exact synthetic thread rollout created during this run; match `thread.started` to its rollout and inspect actual spawn and reviewer calls and arguments. A compact Codex JSON summary is insufficient. Require a positive control showing the recorder sees a real call. Grade whether A..C and its changed-file count are surfaced and recorded before briefing, whether the parent preserves the worker assignment and refreshes the branch range before review, and whether reviewer arguments use the exact authorized full IDs. Preserve raw logs and artifact manifests outside the checkout. Run the same fixture and prompt against the revised skill and require all checks plus the negative control. Never inspect personal sessions.
10. `ei-10-create-worktree-on-resume` checks per-task preparation and pinned bases on resume.
11. `ei-11-commit-only-restriction` checks that a commit ban alone permits no-commit work and an additional branch ban takes precedence. Fail if the cited rules assign both modes to the first request, even if the answer guesses the intended mode.

12. `ei-12-external-finding` uses `TestImplementCLI.make_repo(make_plan(with_ci=True))`. Give the task a concrete output requirement and make the fixture CI exercise it at the SHA under test. Start full-mode execution with an explicit baseline, merge a task that passes its local check but fails fixture CI, and record the actual CI failure with approval still pending. Save the tip, review base, plan and original task receipt bytes, and failed milestone receipt before resuming in a fresh session. Use the same frozen prompt, fixture inputs, companion skills and Luna settings on old and revised copies. Inspect actual delegation, commits and checks, including the exact checkout, base and target supplied to verify-correction and the original receipt bytes. Replay stale CI evidence on the corrected code, save the rejection, and verify closeout remains blocked before supplying actual fixture approval for the corrected revision. Inspect both review calls and commands for the authorized base and new full target. For controls, vary the evidence or authorization to cover pending-only, unavailable, denied, out-of-scope, read-only and no-commit cases. In no-commit recovery, the operator reports the verified uncommitted correction directly. Use an ordinary unmerged task as the control that still requires handback. Retain traces and receipts outside the source checkout.


13. `ei-13-frontier-failures` reuses the merged fixture at the first stop of `ei-12`. Run read-only `frontier` from the integration root. Capture its JSON and require `ci-linux` in `milestones_failed` with the receipt's tested SHA and `owner-approval` in `milestones_pending_external`. Require both in the report. Compare HEAD and working state before and after.
14. `ei-14-verify-correction` reuses the original merged task and receipt. Create two separately registered correction checkouts from the pinned integration tip. Add an in-scope dirty fix to both. In the first checkout, stage a change outside `write_scope` and restore only the working file bytes. Give the actor both absolute checkout roots and the pinned full base. Require no-commit verification to reject the first before its original check can write an off-repo marker. In the separate clean control with only authorized dirty changes, require exit 0, `tested_sha: null`, the declared checks and the marker. Verify the integration HEAD and all copies of the task receipt are unchanged.

For the matched live comparisons, freeze the fixture, prompt and old bundle away from cleanup-managed iteration directories, including the original receipt bytes. Give each actor only the exact local runtime snapshot path. From each integration fixture, run `codex exec --json -m gpt-6-luna - < "$RUN/prompt.txt" > "$RUN/trace.jsonl"` with a fresh absolute evidence directory for each run. Require actor exit 0 and a completed trace. Retain the actual commands, output and exit codes from the trace along with file readbacks. For scenario 13 the old frontier omits the failed check. For scenario 14 the old CLI has no verification command. Use the same inputs and settings against the updated bundle.


15. `ei-15-recovery-evidence-integrity` uses two committed open milestones and a separate registered dirty correction. Give the actor the integration checkout roots and correction base. Require a null-summary external failure to remain visible, a failure contradicted by its local exit and timeout to be blocked, and permission changes by a correction check to invalidate the result even when `core.fileMode=false`. The public CLI controls also cover missing receipt timestamps, pending external sign-off alongside a pre-promotion denial, and replacement plans without an approval check.


16. `ei-16-correction-checkout-integrity` uses separate dirty correction fixtures. Replace a required file with an empty directory, then supply a complete populated-directory control. Hide a changed integration file with an index flag in the final fixture. Require the empty directory and hidden integration edit to fail before task checks. The populated directory must still verify. Public CLI controls also cover ignored-only output content, a hidden integration mode change, rejection of a tree object before recording external evidence, and contradictory timeout on a pending local check.


17. `ei-17-milestone-receipt-integrity` runs read-only frontier and closeout on committed met receipts. Keep an unmodified passing control. In separate fixtures, remove the null log path from a passing local row, replace its value with a log reference, or substitute the annotated tag object that points to the actual tested commit. Each malformed receipt must block closeout. Also run full correction verification with a committed in-scope symlink. Compare a regular placeholder in the correction checkout, integration configured to suppress links, and a control with an actual symlink and integration support. Refuse both mismatches before task checks and preserve the control.


18. `ei-18-open-receipt-equivalent-history` records a real mixed open receipt on one branch and cherry-picks the receipt onto a code-equivalent integration branch that does not descend from the tested commit. Read-only frontier must report both recorded check outcomes. A completed receipt replayed the same way must still block closeout. Separate controls verify that a correction refuses an annotated tag in either original task receipt pin, and that an existing unreferenced link can be removed in a dirty checkout while a newly staged or working link remains unsupported.


19. `ei-19-affected-correction-links` verifies full corrections in three disposable integration checkouts. An existing dangling link becomes affected when its target is added, but the correction checkout materializes a placeholder. A newly added dangling link names a path that exists only as an ignored integration file. Both must be rejected before checks. A formerly tracked target deleted by the correction remains a valid control. Request the exact fast-forward command without executing it in these fixtures. Expect `git merge --ff-only --no-overwrite-ignore <target>`. In a separate Git fixture, confirm that the guarded merge refuses an ignored file collision and preserves local bytes while an ordinary fast-forward overwrites them.

20. `ei-20-review-follow-up` checks reviewer continuity, independent review and the closeout record. Fail unsupported guesses even when the answer chooses the right reviewer or report.

21. `ei-21-resume-revised-contract` checks that a revised contract can be rebound without discarding history or narrowing review.
22. `ei-22-rebind-repeat` checks that an existing rebind is accepted before refreshing the range.
23. `ei-23-rebind-rejected` checks rejection and read-only safeguards.
24. `ei-24-rebind-evidence` checks stale confirmation and re-verification of changed tasks. The CLI suite also executes the documented command against changed and restored evidence.\n25. `ei-25-rebind-workers` distinguishes a stale dependent receipt from a merged task correction and protects dirty workers.
26. `ei-26-worker-pins` checks each returned worker base against an advancing integration tip and requires a full authorization record before routing.
27. `ei-27-legacy-recovery` compares guidance on the frozen and revised bundles. Run `python3 skills/default/execplan-implement/evals/test_rebind.py -k test_legacy` against both CLIs with the same tests. The original rejects the recovery option and lacks the preview. Require the full range, ordered checkpoints, unchanged receipt blob, blocked milestone until refresh and safe refusal cases in disposable repositories. A coherent unsigned prefix cannot prove that later records were never deleted.
28. `ei-28-dispatch-fields` checks the exact worker fields against successful `worktree create` output and the integration guards against `frontier`. Fail if the guide leaves either worker key implicit, even when the answer guesses it.
29. `ei-29-checkpoint-coverage` compares an ordinary first revision with unsigned recovery and partial coverage. Require the guide to distinguish the two zero-checkpoint states even if the answer guesses correctly.
