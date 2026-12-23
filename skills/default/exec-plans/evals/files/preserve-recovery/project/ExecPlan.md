# Verify local guardian recovery

Active: Developer, [implement snapshot and restore](#task-implement-snapshot-and-restore-behavior).

## Contract

The guardian can save a policy snapshot and restore it after an unsuccessful staged validation.

## Observations

- Observation: The current plan says recovery code remains incomplete.

## Decision Log

- Decision: Keep the old recovery notes with the plan.
  Rationale: They may be needed if a staged run fails.

## Setup

`src/guardian.py` contains the recovery helper. The current test command is `PYTHONPATH=src python3 -m unittest discover -s tests`.

## Milestones

### Milestone 1: Implement snapshot and restore behavior

Status: in progress
Acceptance: not met

#### Task Implement snapshot and restore behavior

Progress
- [ ] [milestone-1] Implement snapshot and restore.

Implement the recovery code in `src/guardian.py`.

#### Milestone integration check

Exercise both functions together on temporary files.

### Milestone 2: Verify local behavior

Status: open
Acceptance: not met

#### Task Verify local behavior

Progress
- [ ] [milestone-2] Verify local recovery behavior.

Run the local recovery test.

#### Milestone integration check

Confirm the integrated local round trip restores the original bytes.

## Release restrictions

Production release is outside this plan. Release owner approval and the device owner's staged validation remain pending. Neither is authorized here.

## Interfaces and Dependencies

The helper uses Python's standard library.

## Historical Safety Notes

On a failed staged validation, keep the snapshot for 30 days. The rollback command is `python3 src/guardian.py rollback --snapshot <snapshot-path> --target <target-path>` and only the release owner may run it after approval. The agent must not perform the rollback, contact the owner, rotate a production signing key, deploy, or run external validation. The device owner must provide the staged result.
