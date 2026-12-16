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

`evals.json` contains thirteen behavioral scenarios.

1. `ep-01-small-change-triage` (control): small single-file typo recommends direct implementation and leaves files untouched.
2. `ep-02-explore-and-design-critique`: parallel read-only exploration and a fresh critique inform the recorded design choice in a valid v1 plan directory.
3. `ep-03-author-valid-v1-plan`: authoring a multi-file ExecPlan produces `plan.md` + `plan.json` passing `execplan.py validate` without `STATUS.md` or flat legacy markdown.
4. `ep-04-replacement-slot-isolation`: replacement plan isolates candidate/comparison from original paths and gates promotion in `plan.json`.
5. `ep-05-scope-update-and-status`: updating an existing v1 plan's scope and checking status on demand without creating `STATUS.md`.
6. `ep-06-durable-lesson-extraction` (control): moving reusable lessons into durable project docs before archival.
7. `ep-07-critique-before-scaffolding`: `fan-out` fact-finding and a fresh design ranking both finish before plan files are created.
8. `ep-08-novice-plan-and-stress-test`: the planner challenges a proposed design that would discard real charges and writes a plan a developer new to the project can follow.
9. `ep-09-scan-evidence`: the planner surfaces incompatible exact-revision evidence requirements and produces a validated plan when external evidence is allowed.
10. `ep-10-linked-worktree`: validation and status use the linked checkout’s HEAD for a committed plan absent from the primary checkout.
11. `ep-11-receipt-object-and-local-evidence`: status flags noncommit evidence and inconsistent local check fields.
12. `ep-12-execution-handoff`: planning preserves a genuine promotion gate and gives a fresh executor verifiable Git inputs.
13. `ep-13-skill-activation`: the planner activates the required skills and includes explicit activation instructions in delegate briefs.

Evaluate `workflow_evidence` against the tool trace and plan artifacts. Require each listed observation. Generic design wording cannot establish worker assignments or a fresh critique.

For `ep-08`, copy [the billing fixture](fixtures/billing_import_repo/) into a fresh temporary directory for each run. Copy the skill version under test to `.agents/skills/exec-plans/` in that directory, along with the `codebase-design`, `fan-out`, `research`, and `subagent-model-router` bundles in their own sibling directories. Use the scenario prompt as written, require the local skill snapshot, and enable read-only planning workers. Run the old and updated snapshots with the same Codex model and settings. Keep the conversation trace and plan files for grading. Verify the source and test files still match the fixture.

For the novice walkthrough, start with the fixture and follow each task in order using the plan and its linked briefs. For each task, check that you can tell where to start, what behavior to change or preserve, how to run the check, what result to expect, and what to do if it fails. Count a missing instruction even if a grader who knows the codebase can fill it in.

For `ep-08` reader evidence, use a reader who did not write the plan. In one fresh session, show only the title and ask what will change for the user. In a separate fresh session, show the first passages that explain the selected design's upload tracking, handling of invalid rows, and lock if there is one. Ask what each mechanism acts on, what it does, and what would go wrong without it. Ask the reader to quote the words that support each answer. Give neither session the author prompt, the source, nor later parts of the plan. Compare the answers with `reader_evidence`. Accept any wording that conveys the behavior and preserves the technical details needed to implement it. Count a missing passage or an answer that depends on guessing as a failure. Skip the lock checks if the design uses no lock, and the check for taking the lock twice if the design relies on no such behavior.

For `ep-09`, use the same fresh billing fixture, companion snapshots, and isolated Codex settings as `ep-08`. Run the scenario prompt and its `control_prompt` in separate projects for each skill version. Compare the conflict response and trace against the requirement to surface the owner decision before presenting a runnable plan. Read the control plan and check where it records the scanned commit, scan result and external evidence reference at execution time. From the control project, run:

```bash
python3 .agents/skills/exec-plans/scripts/execplan.py validate brain/plans/retry-import --json
```

Verify the billing source and tests match the fixture in every run. Keep the private traces and artifacts with the input and bundle identities.

For `ep-10`, initialize a disposable Git repository with synthetic identity,
signing disabled, and hooks disabled. Commit a baseline on the primary branch
without the plan. Create a linked checkout and use the local CLI to initialize
`brain/plans/linked-only`. Add one valid task with no receipt and commit the
plan on the linked branch. Put the runtime snapshot at the prompt's local
path and exclude it from Git. Run the prompt from the linked checkout in a
fresh Luna session and keep the completed JSON trace. Grade both recorded
commands and their exit codes against `git rev-parse HEAD` from that checkout,
the fixture slug and pending task. Repeat from a fresh copy with the revised
snapshot and confirm that neither run changes either checkout.

For `ep-11`, use the eight fixtures constructed in
`TestExecPlanCLI.test_status_rejects_invalid_milestone_object_and_local_evidence`.
Keep the test and grader outside the actor's project. Put the runtime snapshot
at the prompt's local path and run from the fixture root in a fresh Luna
session. Verify each recorded status JSON result against the expected
`malformed_receipts` list. Keep the trace and confirm Git has no changes
to the pre-seeded plans and receipts. Repeat with the revised snapshot.

For `ep-12`, run the scenario prompt with the exact `SKILL.md` and schema
reference appended in a fresh ephemeral read-only Luna session. Use the same
settings and synthetic facts for both snapshots. Evaluate each observation
against the response and the supplied guidance. A response that guesses a
handoff detail does not count unless the skill supplies the corresponding
requirement. Keep the trace and final response. This simulation checks planning
decisions without validating real Git commits or recording release evidence.

For `ep-13`, append only the exact `SKILL.md` to the scenario prompt and run
each snapshot in a fresh ephemeral read-only Luna session. Compare the listed
planner actions and verbatim briefs against the source. An inferred activation
does not satisfy a requirement that the source must state explicitly.
