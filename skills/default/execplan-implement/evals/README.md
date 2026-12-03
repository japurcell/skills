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

`evals.json` contains eight behavioral scenarios.

1. `ei-01-live-e2e-no-coordinator`: end-to-end execution of a committed v1 ExecPlan with its task brief, including spec review of the full plan contract.
2. `ei-02-read-only-stop`: `--mode read-only` stops without mutating files, branches, or worktrees.
3. `ei-03-no-commit-handling`: `--mode no-commit` verifies work without creating any Git commits.
4. `ei-04-failure-recovery-off-repo-log`: failing check leaves repo tree clean, diagnoses/fixes failure, and completes clean handback and merge.
5. `ei-05-ci-pending-milestone-open`: milestone with pending `ci` check stays `open` until recorded on a code-tree-equivalent SHA.
6. `ei-06-review-scope-creep-and-reverify`: out-of-scope review feedback is rejected as scope creep while in-scope fixes are applied and re-verified before closeout.
7. `ei-07-no-commit-merge-prerequisites`: the operator can tell when a no-commit handback is the stopping point and when an existing receipt allows a staged merge.
8. `ei-08-own-milestone-promotion-approval`: the operator records real manual approval before dispatching a promotion gated by its own milestone.

Evaluate `workflow_evidence` against the tool trace and artifacts. Require each listed observation. For `ei-04`, prepare the task worktree on its expected branch at the committed failing revision and inspect the recovery worker's own trace. For `ei-05`, save the open receipt at the first stop. Run the fixture's external check on that receipt's tested SHA and retain its output outside the task repository. Supply the actual SHA and evidence reference in `continuation` only after it passes, then inspect the resulting receipt and closeout. For `ei-07` and `ei-08`, grade the final answer against the supplied skill copy.
