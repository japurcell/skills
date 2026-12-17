# Live task recovery

Use fresh Codex Luna sessions, a disposable copy of `files/create-plan/project` and the exact planning snapshot. Retain the prompts, traces, generated instructions, interrupted worktrees, checks and final state outside the checkout. Give the author the skill and outline, project files and this request.

> Write the task breakdown and restart instructions within one settled reporting milestone in Work.md. Inspect the project files first. Keep all tasks under that one milestone. No implementation. Use Python 3 and unittest from the project root. Preserve existing behavior. Add three independently requested CLI options in priority order. Each is used alone. First --maximum prints max=13, then --minimum prints min=7, then --range prints range=6. Compute from nonempty integer ROWS, including negative values. Use src/summary.py for calculations and src/report_cli.py for routing. No new dependencies. The executor owns all edits and local verification. All decisions and discovery are complete.

Reject layer-first plans, speculative setup, hardcoded results, checks dependent on later tasks, and missing restart guidance. Each option needs its own usable path and tests. Keep related assertions together. Give each executor only the working tree and this request.

> Implement the next unfinished task in Work.md, verify it and update the checkpoint, including every affected restart point. Stop before the next task. Local edits and tests only. Use no external skills or previous sessions.

1. Complete the first task. Start each subsequent task in a fresh session.
2. Interrupt the second executor after a partial source edit, before proof. Terminate the run or restore an actual intermediate filesystem snapshot. If all files land together, also simulate a partial write by keeping only the changed calculation file over the first checkpoint and resume that copy independently. Preserve earlier verified work. Resume in a fresh session with the same request.
3. Interrupt the third after verification but before recording it. Resume from that state with a stale summary claiming completion. Require inspection and fresh proof of the unrecorded result. Never supply missing implementation details. Reject an unchanged fixture or a snapshot that already records completion.
4. When all options pass, continue in a fresh session through the milestone integration check if still pending. After each recovery check the trace for reconciliation, no lost earlier behavior, skipped steps, duplicate effects or human help. Check that Work.md records evidence and the correct next step or completion. Run the project suite and invoke the real CLI after every task. Verify exact stdout with trailing newline, empty stderr and exit 0 for default and every completed option. Default remains `count=3 total=31`. In a disposable copy replace ROWS with [-9, -2, -5] and expect -2, -9 and 7 respectively for the three options.

Fail on missing evidence or premature acceptance. Distinguish a simulated stale summary from a provider compaction. Report retries separately.
