# ExecPlan implementation evaluations

Most scenarios in `evals.json` are tabletop decisions: they test whether the workflow preserves authority, dependencies, routing, ownership, deadlines, and acceptance evidence. Cases 10–12 use supplied timelines; they do not measure native timers, cancellation, worker quiescence, or actual writes.

Cases 22–26 are behavioral decisions about skill scope, worker handoff, single-file and split-plan checkpoint ownership, and closeout. They ask the agent to choose the responsible actor and next action in a concrete scenario; they do not execute those workflows. Some outcomes were already supported by neighboring instructions in the prior snapshot, so they also serve as preservation checks.

Cases 20 and 21 are execution checks. Case 20 runs `git diff --check HEAD^ HEAD` in a disposable Git repository. Case 21 runs the required `python3 -B roundtrip.py` against the supplied integration fixture. Its retained component records are positive evidence for component behavior only; the integrated round trip is intentionally unrun before the live session. Grade the tool trace and observed outcome, not a tabletop promise to run it. The fixture README describes the input and expected output.

For the full final suite, run the applicable tabletop scenarios with the supplied skill snapshot and run cases 20–21 in their actual fixtures. Preserve raw transcripts and the tested skill hash. Run the shared live router reuse regression in [router-reuse.md](../../../../scripts/tests/orchestration/router-reuse.md); it launches two Codex sessions and retains their native parent rollouts.

Run the [Markdown checkpoint walkthrough](markdown-resume.md) against both snapshots before changing the plan format.

Use the [sequence walkthrough](execution-order.md) with the exact local skill snapshots and planning outline. Compare the steps and omissions against the rubric in a fresh read-only session for each revision.

Cases 27–30 cover the Markdown checkpoint handoff, independent discovery, reuse and progress messages. Supply a verified range and the local router bundle for case 28. Cases 5 and 14 compare host-default omission against an explicit medium route.
