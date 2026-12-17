# Annotated ExecPlan outline

Keep the nine sections from Purpose through Validation. Add recovery,
interface and artifact sections as needed. Replace the note-lookup example
and its checks with the project's actual contract. Never infer assignment
details from examples when a task ID is all you have.

Name the visible result in the title. For example, "Retry a contact import
without creating duplicate contacts" tells the reader what happens on retry.
When introducing a design choice, name the data it acts on, describe what it
does, and explain what would go wrong without it. Give necessary code names
alongside that explanation where they first appear. For example, "With the
`threading.Lock` held, one worker checks whether a report exists, builds it if
needed, and saves it before another worker can check."
If the design relies on a special property, such as one call taking the same
lock twice, explain where that happens and why.

## Purpose, progress, and decisions

    # <Action-oriented title>

    This ExecPlan is a living document. Keep Progress, Surprises & Discoveries,
    Decision Log, and Outcomes & Retrospective current. Name this plan's
    repository-relative path and the applicable planning guidance.

    ## Purpose / Big Picture

    State the user benefit, observable outcome, scope and constraints.
    Cite the governing principles by name in this overview.
    State what the executor can finish and prove independently. Keep
    separate release restrictions visible outside the executable work.

    ## Progress

    Use `[milestone-1]` tags matching headings such as `Milestone 1`; never use `M1` as the tag or heading ID. Date completed work, keep pending work unchecked, and name the task when an entry tracks task progress. Split
    partly complete work into done and remaining entries.
    Link each active area to its task, last verified result, owner,
    blocker if any and exact next unfinished step.

    - [ ] [milestone-1] CompareLookup: Build a candidate title index beside the existing lookup.
    - [ ] [milestone-1] CompareLookup: Compare both lookups on the same notes and record the results.
    - [ ] [milestone-1] ConnectLookup: Connect the verified index to the notes command.
    - [ ] [milestone-1] Verify the integrated command on unique, missing, and duplicate titles.

    ## Surprises & Discoveries

    Record discoveries, evidence, affected steps and checks to repeat.

    - Observation: <finding>
      Evidence: <actual command, output, or source location>

    ## Decision Log

    For each alternative, record the strongest objection, evidence for or
    against it and remaining risks. Give the independent reviewer's ranking
    and rationale, how it influenced the choice and any substantive changes
    to scope or approach.

    - Decision: <choice>
      Rationale: <why it meets the requirements or resolves an ambiguity>
      Date/Author: <actual date and contributor>

    ## Outcomes & Retrospective

    Compare results with the purpose. State remaining work and evidence,
    distinguish completed implementation from pending acceptance or owner
    actions, and state whether release or rollout acceptance remains pending.
    Link to reusable lessons saved in durable project guidance.

    ## Context and Orientation

    List setup commands, working directories and required tool versions.
    Trace one input through the current code to the result.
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

    #### Task CompareLookup: Compare a candidate index with the working lookup

    Prerequisites: the project contains the current lookup and its passing
    contract tests. The index developer adds build_index and find_indexed
    in a separate src/title_index.py. Keep src/notes.py:find_title and the
    command that calls it unchanged throughout this task.

    In tests/test_title_index.py, add one comparison test each for a unique,
    missing, and duplicate title. Use the same list of (title, path) pairs
    and title in both calls. Compare find_indexed(build_index(notes), title)
    with find_title(notes, title). From the project root, run
    `python3 -m unittest discover -v -s tests -p test_title_index.py`.
    Confirm that all three named comparisons ran and passed with identical
    results or errors. Record the comparison and stop with both functions
    available. If a case disagrees, rework the candidate and repeat CompareLookup.

    #### Task ConnectLookup: Use the verified index in the command

    Prerequisites: CompareLookup's passing comparison and tested index. The CLI
    developer updates src/notes_cli.py to build the index and call
    find_indexed. Preserve the existing output and exit behavior.

    Add subprocess coverage for all three title cases in tests/test_notes_cli.py.
    From the project root, run
    `python3 -m unittest discover -v -s tests -p test_notes_cli.py`.
    Confirm that each case ran and passed. Record the result and stop. Milestone acceptance requires the combined check below. If behavior changes, restore
    the call to find_title and rerun the command tests.

    #### Milestone integration check

    After ConnectLookup, run `python3 -m unittest discover -s tests`
    from the project root. The CLI tests exercise the actual command and
    check stdout, stderr, and exit status for all three title cases. Record
    the integrated result before checking the final Progress entry and
    setting Status: done and Acceptance: met.

## Verification, recovery, and interfaces

    ## Concrete Steps

    Lead with the next unfinished, authorized action and its owner.
    State exact commands and working directories, followed by short expected
    output where useful. Mark observed results as evidence. Remove completed
    implementation instructions or label them completed as work proceeds.

    ## Validation and Acceptance

    State each observable outcome and decisive evidence here. Separate
    expected from actual results. Keep existing unmet obligations visible.
    Require integrated proof for combined behavior.

    ## Idempotence and Recovery

    Give safe retry, cleanup, backup, or rollback steps, with triggers,
    owners, approvals, and retention conditions.

    ## Interfaces and Dependencies

    Name required dependencies and why they fit. Specify stable interfaces,
    types, paths, and failure behavior; give exact signatures for new or changed entry points:

    In src/title_index.py, define:

        def build_index(notes: list[tuple[str, str]]) -> dict[str, list[str]]:
            ...

        def find_indexed(index: dict[str, list[str]], title: str) -> str:
            ...

    Group paths by title without losing duplicates. Match the existing
    src/notes.py lookup, find_title(notes: list[tuple[str, str]], title: str)
    -> str. Return the unique path and preserve the existing errors for
    missing or ambiguous titles.

    ## Artifacts and Notes

    Explain linked artifacts and preserve unique evidence before archival.
