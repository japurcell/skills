# Annotated ExecPlan outline

## Contents

- [Purpose, progress, and decisions](#purpose-progress-and-decisions)
- [Milestones, tasks, and integration](#milestones-tasks-and-integration)
- [Verification, recovery, and interfaces](#verification-recovery-and-interfaces)

Adapt this outline to the work. The note-lookup task commands are specific to its hypothetical acceptance; other plans should use evidence matching their own requirements.

## Purpose, progress, and decisions

    # <Action-oriented title>

    This ExecPlan is a living document. Keep Progress, Surprises & Discoveries,
    Decision Log, and Outcomes & Retrospective current. Name this plan's
    repository-relative path and the applicable planning guidance.

    ## Purpose / Big Picture

    State the user benefit, observable outcome, scope, and constraints.

    ## Progress

    Use `[milestone-1]` tags matching headings such as `Milestone 1`; never use `M1` as the tag or heading ID. Date completed work, keep pending work unchecked, and name the task when an entry tracks task progress. Split
    partly complete work into done and remaining entries.

    - [ ] [milestone-1] T1: Build a candidate title index beside the existing lookup.
    - [ ] [milestone-1] T1: Compare both lookups on the same notes and record the results.
    - [ ] [milestone-1] T2: Connect the verified index to the notes command.
    - [ ] [milestone-1] Verify the integrated command on unique, missing, and duplicate titles.

    ## Surprises & Discoveries

    Record relevant surprises or tradeoffs with concise evidence.

    - Observation: <finding>
      Evidence: <actual command, output, or source location>

    ## Decision Log

    Record decisions and rationale, including architecture alternatives,
    fresh reviewer ranking, and substantive scope or approach changes.

    - Decision: <choice>
      Rationale: <why it meets the requirements or resolves an ambiguity>
      Date/Author: <actual date and contributor>

    ## Outcomes & Retrospective

    Compare results with the purpose. State remaining work and evidence,
    distinguish completed implementation from pending acceptance or owner
    actions, and state whether release or rollout acceptance remains pending.
    Link to reusable lessons saved in durable project guidance.

    ## Context and Orientation

    Explain the relevant current state to a reader unfamiliar with the
    project. Name key files and modules by full repository-relative path,
    explain how they connect, and define non-obvious terms and assumptions.
    Include needed context from earlier work directly here.

## Milestones, tasks, and integration

    ## Plan of Work

    Order edits as they should be made. For each step, name the affected file
    and function, what to add or change, and its prerequisites and evidence.
    Describe new files and distinct milestones. For difficult inseparable work,
    state risks and entry points, and keep necessary negative cases in its
    shared acceptance contract.

    ### Milestone 1: Use an index to find a note by title
    Status: open
    Acceptance: not met

    The notes command currently searches a list. Replace that search with
    a title index while preserving its behavior. A unique title prints the
    note's path and exits 0. A missing or duplicate title prints its existing
    diagnostic to stderr, leaves stdout empty, and exits 1.

    #### Task T1: Compare a candidate index with the working lookup

    Prerequisites: the project contains the current lookup and its passing
    contract tests. The index developer adds build_index and find_indexed
    in a separate src/title_index.py. Keep src/notes.py:find_title and the
    command that calls it unchanged throughout this task.

    In tests/test_title_index.py, add one comparison test each for a unique,
    missing, and duplicate title. Call find_indexed and find_title on the
    same collection in each test. From the project root, run
    `python3 -m unittest discover -v -s tests -p test_title_index.py`.
    Confirm that all three named comparisons ran and passed with identical
    results or errors. Record the comparison and stop with both functions
    available. If a case disagrees, rework the candidate and repeat T1.

    #### Task T2: Use the verified index in the command

    Prerequisites: T1's passing comparison and tested index. The CLI
    developer updates src/notes_cli.py to build the index and call
    find_indexed. Preserve the existing output and exit behavior.

    Add subprocess coverage for all three title cases in tests/test_notes_cli.py.
    From the project root, run
    `python3 -m unittest discover -v -s tests -p test_notes_cli.py`.
    Confirm that each case ran and passed. Record the result and stop after integration;
    the coordinator owns milestone acceptance. If behavior changes, restore
    the call to find_title and rerun the command tests.

    #### Milestone integration check

    After T2, the coordinator runs `python3 -m unittest discover -s tests`
    from the project root. The CLI tests exercise the actual command and
    check stdout, stderr, and exit status for all three title cases. Record
    the integrated result before checking the final Progress entry and
    setting Status: done and Acceptance: met.

    For other milestones, adapt the tasks and combined proof to their
    actual outcomes. A task may map to one or several Progress entries;
    update those entries as its work advances without changing its scope.
    Dispatch only ready task assignments. For each independent feasibility
    question, name its candidate, inputs, comparison, stopping point, and later
    task that can use the result. Read relevant dependency source or
    documentation and record useful findings. For replacements, specify the
    exact invocation and inputs for each path on shared logical cases, plus
    expected results for candidate-only inputs where relevant. Explain the
    gate for switching or retiring a path.

## Verification, recovery, and interfaces

    ## Concrete Steps

    Lead with the next unfinished, authorized action and its owner.
    State exact commands and working directories, followed by short expected
    output where useful. Mark observed results as evidence. Remove completed
    implementation instructions or label them completed as work proceeds.

    ## Validation and Acceptance

    State observable outcomes, decisive outputs, current evidence, and pending owner actions here; do not only refer to another section. Reuse results that match accepted behavior on the integrated revision and relevant platform or configuration. Component evidence does not prove
    combined behavior when acceptance depends on integration.

    Include exact commands and expected results only for checks required by
    the user, project instructions, or accepted plan; other checks are up to
    the implementer. Name pending owner actions and unavailable external results; leave acceptance
    open until required evidence exists. Distinguish expectations from observations.

    ## Idempotence and Recovery

    Give safe retry, cleanup, backup, or rollback steps, with triggers,
    owners, approvals, and retention conditions.

    ## Interfaces and Dependencies

    Name required dependencies and why they fit. Specify stable interfaces,
    types, paths, and failure behavior; include exact signatures when useful:

    In src/title_index.py, define:

        def find_indexed(index: dict[str, list[str]], title: str) -> str:
            ...

    Explain the inputs, outputs, and failure behavior required by callers.

    ## Artifacts and Notes

    Include concise acceptance evidence and explain linked artifacts. Extract
    unique historical evidence before archival or removal; never link the
    active plan to itself as an archive. Verify retained records before
    removing their source. If an archive cannot be created or verified, keep
    the evidence inline and explain the specific failure to the user. Keep current requirements
    and acceptance inline.

Add `Artifacts and Notes` only when evidence materially helps the next contributor.
