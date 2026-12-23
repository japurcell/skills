# Add row limiting to the report command

Active: CLI developer, [add JSON output](#task-add-json-output).

## Contract

The command will accept a maximum row count while preserving its JSON and default text output.

## Observations

- Observation: An older run reported two passing CLI tests.
  Evidence: The dated record below includes the passing JSON output and exact command.

## Decision Log

- Decision: The limit should be optional.
  Rationale: Users who omit it must keep the existing output.

## Setup

`src/report_cli.py` is the command entry point. `tests/test_cli.py` exercises the public command. Run tests from this directory with `python3 -m unittest discover -s tests`.

## Milestones

### Milestone 1: Add JSON output

Status: in progress
Acceptance: not met

#### Task Add JSON output

Progress
- [ ] [milestone-1] Add JSON output.

The CLI currently prints only text. Add a JSON option that returns the same count and total.

#### Milestone integration check

Only the original text command currently works. JSON acceptance is unmet.

### Milestone 2: Add a row limit

Status: open
Acceptance: not met

#### Task Add a row limit

Progress
- [ ] [milestone-2] Add a row limit.

Add `--limit N`. Omission shows all rows; negative values must be rejected.

#### Milestone integration check

The row-limit command has not been tested.

### Milestone 3: Document examples

Status: open
Acceptance: not met

#### Task Document examples

Progress
- [ ] [milestone-3] Document examples.

Document verified examples in the README.

#### Milestone integration check

Compare each documented example against the integrated CLI.

## Idempotence and Recovery

Preserve the current text output. If a change fails, restore `src/report_cli.py` and rerun the suite.

## Interfaces and Dependencies

The CLI currently has no third-party dependencies. Add options using Python's standard library.

## Earlier Run History

2026-09-30: `python3 -m unittest discover -s tests` passed two tests. The run printed text by default and `--json` printed `{"count": 3, "total": 31}`. This is retained evidence only; current source and tests decide the next action.

Earlier planning note: JSON support was unstarted and acceptance was unmet. That note describes the earlier checkpoint.
