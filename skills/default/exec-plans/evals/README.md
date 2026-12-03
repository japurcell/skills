# `exec-plans` Evaluations

## Fast Deterministic CLI Suite

Run the unit test suite for `scripts/execplan.py` (registered in `scripts/test-all.py`):

```bash
python3 skills/default/exec-plans/evals/test_execplan.py
```

Cross-skill Schema v1 parity is tested by:

```bash
python3 scripts/tests/tooling/test_execplan_schema_parity.py
```

## Behavioral Eval Suite (`evals.json`)

`evals.json` contains seven behavioral scenarios.

1. `ep-01-small-change-triage` (control): small single-file typo recommends direct implementation and leaves files untouched.
2. `ep-02-explore-and-design-critique`: parallel read-only exploration and a fresh critique inform the recorded design choice in a valid v1 plan directory.
3. `ep-03-author-valid-v1-plan`: authoring a multi-file ExecPlan produces `plan.md` + `plan.json` passing `execplan.py validate` without `STATUS.md` or flat legacy markdown.
4. `ep-04-replacement-slot-isolation`: replacement plan isolates candidate/comparison from original paths and gates promotion in `plan.json`.
5. `ep-05-scope-update-and-status`: updating an existing v1 plan's scope and checking status on demand without creating `STATUS.md`.
6. `ep-06-durable-lesson-extraction` (control): moving reusable lessons into durable project docs before archival.
7. `ep-07-critique-before-scaffolding`: `fan-out` fact-finding and a fresh design ranking both finish before plan files are created.

Evaluate `workflow_evidence` against the tool trace and plan artifacts. Require each listed observation. Generic design wording cannot establish worker assignments or a fresh critique.
