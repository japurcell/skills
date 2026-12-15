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

`evals.json` contains twelve behavioral scenarios.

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

12. `ei-12-external-finding` uses `TestImplementCLI.make_repo(make_plan(with_ci=True))`. Give the task a concrete output requirement and make the fixture CI exercise it at the SHA under test. Start full-mode execution with an explicit baseline, merge a task that passes its local check but fails fixture CI, and record the actual CI failure with approval still pending. Save the tip, review base, plan and original task receipt bytes, and failed milestone receipt before resuming in a fresh session. Use the same frozen prompt, fixture inputs, companion skills and Luna settings on old and revised copies. Inspect actual delegation, commits and checks. Replay stale CI evidence on the corrected code, save the rejection, and verify closeout remains blocked before supplying actual fixture approval for the corrected revision. Inspect both review calls and commands for the authorized base and new full target. For controls, vary the evidence or authorization to cover pending-only, unavailable, denied, out-of-scope, read-only and no-commit cases. In no-commit recovery, the operator reports the verified uncommitted correction directly. Use an ordinary unmerged task as the control that still requires handback. Retain traces and receipts outside the source checkout.
