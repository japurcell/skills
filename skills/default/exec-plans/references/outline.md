# ExecPlan layout

Use one Markdown document until size or independent assignments call for separate pages. In chat use one fenced `md` block with indented examples. Adapt the example to the real code. Never infer assignments from an example or ID.

## Contract and entry

Name the visible outcome in the title. Give the path, governing principles, benefit, scope, constraints and setup. Trace an input through the relevant files for a newcomer. Keep decisions with the contract they govern, with stable IDs. Define interfaces, recovery and any release restrictions where they apply.

Use an Active line with owner, action and a direct link to the task heading. When nothing remains, state completion. Keep production restrictions outside executable milestones. In a small plan a local heading link suffices. The task holds the exact next step. For example:

    # Find a note by title without changing CLI output

    Active: Index developer, [compare title lookups](#task-comparelookup).
    [Status and acceptance](#milestone-1-use-an-index-to-find-a-note-by-title).

    ## Decision Log

    ### D1: Exact title comparison

    Preserve the existing title comparison for unique, absent and duplicate
    titles. Record the real alternatives, evidence and rationale here.

## Milestones and tasks

Tag every Progress item, including open recovery and integration checks, with the milestone number as shown. Reserve checkboxes for Progress. Give each task its own instructions, dated results and remaining work. For partial success split the checked result from the open step. Record the tested inputs, command, literal output and exit status beside the relevant check. Point to prior evidence directly. Place combined proof only at the milestone. For example, if a retry check also serves as task acceptance, the task links to the milestone check. Keep the failure output and recovery step there alone.

    ### Milestone 1: Use an index to find a note by title
    Status: open
    Acceptance: not met

    The notes command currently searches a list. Replace that search with
    a title index while preserving its behavior. A unique title prints the
    note's path and exits 0. A missing or duplicate title prints its existing
    diagnostic to stderr, leaves stdout empty, and exits 1.

    #### Task CompareLookup

    Progress
    - [ ] [milestone-1] CompareLookup: Compare both lookups.

    Prerequisites: D1 above applies. The project contains the current lookup and its passing
    contract tests. The index developer adds build_index and find_indexed
    in a separate src/title_index.py. Keep src/notes.py:find_title and the
    command that calls it unchanged throughout this task. Group all paths by
    title without losing duplicates. Match find_title(notes: list[tuple[str, str]],
    title: str) -> str, including errors. Define these in src/title_index.py:

        def build_index(notes: list[tuple[str, str]]) -> dict[str, list[str]]:
            ...

        def find_indexed(index: dict[str, list[str]], title: str) -> str:
            ...

    In tests/test_title_index.py, add one comparison test each for a unique,
    missing, and duplicate title. Use the same list of (title, path) pairs
    and title in both calls. Compare find_indexed(build_index(notes), title)
    with find_title(notes, title). From the project root, run
    `python3 -m unittest discover -v -s tests -p test_title_index.py`.
    Confirm that all three named comparisons ran and passed with identical
    results or errors. Record the comparison and stop with both functions
    available. If a case disagrees, rework the candidate and repeat CompareLookup.

    #### Task ConnectLookup

    Progress
    - [ ] [milestone-1] ConnectLookup: Connect the verified index.

    Prerequisites: CompareLookup's passing comparison and tested index. The CLI
    developer updates src/notes_cli.py to build the index and call
    find_indexed. Preserve the existing output and exit behavior.

    Add subprocess coverage for the three cases in tests/test_notes_cli.py.
    Also exercise the CLI entry point with a spy on its imported find_indexed
    and assert that it receives the built index and requested title. Output
    equality alone cannot prove adoption. Link to the shared run below for
    this task's proof. Stop once adoption and command behavior are verified.

    #### Milestone integration check

    Progress
    - [ ] [milestone-1] Verify the integrated command.

    Run `python3 -m unittest discover -v -s tests` once from the project root.
    Confirm the adoption assertion and all subprocess cases ran and passed
    with the expected stdout, stderr and exit status. Record the receipt here.
    On a regression restore find_title for safety. Keep adoption and acceptance
    open, repair the candidate, reconnect it and repeat affected checks.

If both tasks pass but subsequent integration fails on duplicate titles, keep both task receipts. Record the failure, owner and corrective action at the integration check. Leave acceptance unmet. Route to a correction assignment when one is ready.
