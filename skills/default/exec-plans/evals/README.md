# ExecPlan skill evaluation maintenance

For definition or grader changes, use [authoring scenarios and public CLI checks](authoring-scenarios.md). Keep deterministic cases, qualitative document review, and sampled performance evidence separate. These are maintainer instructions, not plan-execution steps.

Manifest cases 3-6 and 8-18 are qualitative scenarios. Case 7 requires native dispatch. `grade_benchmark.py` supports only artifact cases 0-2. Run qualitative scenarios with the recorded skill snapshot and model, then assess each manifest assertion from the answer and tool trace. Keep prompts, answers, traces, and manual assertion notes under a separate `qualitative/<skill-sha>/<case>/<model>/` directory, outside deterministic iteration trees. Do not create a deterministic `grading.json` for these cases.

For cases 12-17, supply the exact `SKILL.md` and outline snapshots and have the model judge the draft against their explicit obligations. Use the same prompts for baseline and revised runs. Review the model's decisions about the entry, feasibility, current authority, retention, and drafting instead of scoring isolated keywords.

Case 7 exercises native dispatch. In a disposable checkout, supply a retry type and one test, plus a vendor bulletin outside the checkout stating whether callbacks can repeat. Give the agent both paths, the exact planning snapshot, its outline, and the required delegation, research, and design skills. Enable native subagents and retain the parent trace and worker reports. Grade the dispatch order, roles, evidence, and decision against the manifest assertions. A written description of a dispatch does not establish that it occurred.

Use [planning boundaries](planning-boundaries.md) to exercise triage, discovery and owner decisions, plan destinations, unavailable proof, and preservation of reusable lessons before archival.

Use the [size checkpoint fixtures](size-checkpoints.md) to test the byte boundary, resumed conversion, large task indexes, repeat checkpoints and completion-only exception against files on disk.

Record the tested `SKILL.md` SHA-256 with each reported score. When wording changes after a selection, retain the old selection and identify the working snapshot separately. Keep original grades alongside any regrade or manual assessment of the same artifacts.

Run the [Markdown checkpoint walkthrough](markdown-checkpoint.md) against both snapshots before changing the plan format.

Use the [sequence walkthrough](planning-order.md) with the exact local skill snapshots and planning outline. Compare the steps and omissions against the rubric in a fresh read-only session for each revision.

Run the [autonomous handoff](autonomous-handoff.md) exercise and the isolated small-model reader check on each revision.

Run manifest cases 19-21 as qualitative scenarios with the same inline snapshots. Then run [live task recovery](task-recovery.md) before and after minimization. A description of recovery cannot substitute for execution.
