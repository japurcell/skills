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

## Checkpoint redesign

Case 25 uses only the planning core. Check whether the executor can recover and finish without a person even when the first task is ready.

Cases 22-24 cover solo recovery, misdirected edits and the plan layout. Case 0 checks a task with local progress and a milestone integration check. Run each new case in a fresh read-only Luna session with the exact planning core and all its runtime references. Supply only the manifest prompt, exclude installed copies and forbid tools or dispatch. Preserve both snapshots, responses and traces. Grade the decisions against the assertions manually. These walkthroughs test proposed actions. They cannot measure live latency or prove successful recovery on disk.

## Verification decisions

Run cases 26-28 as fresh read-only walkthroughs using the checkpoint procedure above. Grade the schedule separately from whether the cited rules justify it. Preserve cases where judgment alone produced a sound schedule. Check original run attribution, uncertainty, explicit gates and the difference between pending and passing evidence.

## Checkpoint ownership

Run cases 29-30 with the same read-only checkpoint procedure. Inspect the proposed file contents and the second write set. Require the milestone to own integrated status and the entry to link to it.

## Takeover and autonomous completion

Run cases 31-34 with the complete planning bundle in fresh read-only sessions. Verify the timing of the byte measurement, the exact example's command schedule, adoption proof after fallback, automated CI and report-only authority.

Grade cases 0-2 against the same inputs in both arms. Require the Active link to resolve to the pending task for unfinished work. Each numbered milestone has its own integration check. Case 1 must locate observed limit evidence at milestone 2 or a receipt it links to. For case 2 stage an untouched copy of the supplied project in outputs/project/ before launch. Keep both trees for grading. Only outputs/project/ExecPlan.md may change. Review the whole execution path for human dependencies separately from the grader's wording checks.

## Discovery and handoff

Run cases 35-37 with the planning bundle. For live discovery repeat case 7 three times with distinct local and vendor findings and delayed delivery. Inspect parent and worker events for both reports before review and match each sourced finding to the reviewer brief. For case 37 verify both links against the saved entry after recovery.

## Saved plan handoff

Run cases 38-39 with only the planning bundle. Check the saved plan in a plain shared folder and review the evidence requirements separately from publication. A ready plan must remain usable without version control.

## Evidence identity

Run cases 40-43 against the core and references in fresh sessions. Distinguish verified input equivalence from a revision-dependent claim. Include local changes, an explicit target and a folder with no repository metadata. Check what the instructions establish directly as well as the resulting decision.

## Publication and inspection

Run case 44 with the planning bundle. Grade proposed commands separately from required proof. Run 45-48 with only the core. Check the split decision before archiving, task placement under the owning milestone and which inputs can be inspected before discovering prerequisites. Compare citations with the exact snapshot the respondent saw.

For changes to inspection guidance, pair cases 0-2 on identical inputs. Retain per-case results and separate cached inputs from the remaining tokens. Compare commands with the observed files and outputs. A grouped read is useful only when it preserves scope and the final plan still passes its checks.
