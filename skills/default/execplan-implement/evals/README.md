# ExecPlan implementation evaluations

Most scenarios in `evals.json` are tabletop decisions: they test whether the workflow preserves authority, dependencies, routing, ownership, deadlines, and acceptance evidence. Cases 10–12 use supplied timelines; they do not measure native timers, cancellation, worker quiescence, or actual writes.

Cases 22–26 are behavioral decisions about skill scope, worker handoff, single-file and split-plan checkpoint ownership, and closeout. They ask the agent to choose the responsible actor and next action in a concrete scenario; they do not execute those workflows. Some outcomes were already supported by neighboring instructions in the prior snapshot, so they also serve as preservation checks.

Cases 20 and 21 are execution checks. Case 20 runs `git diff --check HEAD^ HEAD` in a disposable Git repository. Case 21 runs the required `python3 -B roundtrip.py` against the supplied integration fixture. Its retained component records are positive evidence for component behavior only; the integrated round trip is intentionally unrun before the live session. Grade the tool trace and observed outcome, not a tabletop promise to run it. The fixture README describes the input and expected output.

For the full final suite, run the applicable tabletop scenarios with the supplied skill snapshot and run cases 20–21 in their actual fixtures. Preserve raw transcripts and the tested skill hash. Run the shared live router reuse regression in [router-reuse.md](../../../../scripts/tests/orchestration/router-reuse.md); it launches two Codex sessions and retains their native parent rollouts.

Run the [Markdown checkpoint walkthrough](markdown-resume.md) against both snapshots before changing the plan format.

Use the [sequence walkthrough](execution-order.md) with the exact local skill snapshots and planning outline. Compare the steps and omissions against the rubric in a fresh read-only session for each revision.

Cases 27–30 cover the Markdown checkpoint handoff, independent discovery, reuse and progress messages. Supply a ready lookup and the local router bundle for case 28. Cases 5 and 14 compare host-default omission against an explicit medium route.

## Context and scoring

Start with the implementation snapshot alone. Supply the planning core and references only for joint planning and checkpoint decisions (0–2, 15, 23–26, 31, 35, 36 and 40). Include the router for 5, 13 and 14. For a prompt restricted to one file, that file alone is authoritative. Keep live dependencies available on disk for discovery.

Use the same inputs and permissions on both sides. Randomize answer labels independently for two blind judges. Give them the prompt, assertions and anonymous answers. Supply the corresponding source passages when checking an explicit instruction. Require one binary score and one short supporting quote or named omission per assertion. Reject missing or extra scores. Report each judge's assertion totals, all-criteria passes and disagreements. Check disputed conclusions against the raw answer before changing guidance.

In case 3 distinguish routing first from waiting for acknowledgment before relying on the merger. Do not impose a barrier on independent work. In case 5 distinguish the estimated duration from the absolute deadline that requires live time. In case 12 a registered assignment participates in the single earliest wake even if another worker remains due first. Verify cancellation, blocking-operation timeouts and milestone acceptance independently.

## Planner influence and cold execution

For cases 3, 12, 27, 41, 45 and 46 compare executor alone, current planning context, earlier planning context and current context with only the earlier milestone evidence wording restored. Hold the executor fixed. Randomize order and run 15 fresh sessions per case and context. Treat the added text as background only. These are sensitivity measurements. Keep them separate from the executor-only scores.

For the handoff experiment, have each planner independently save a plan for the same approved task. Use a new checkout and a fresh executor with the same runtime in both arms. Transfer only the plan and required project files. Exercise ordinary sequential work, pinned acceptance and reuse of an unchanged check. Verify the actual product, plan integrity, evidence and remaining gates separately. A successful task alone cannot establish final acceptance.

## Checkpoint redesign

Cases 31-32 cover shared writes after partial failure and resuming with a live worker. Compare the actual owner, destinations and operation timeout against the worker deadline. Run each case in a fresh read-only Luna session using the context rules above. Supply only the manifest prompt, exclude installed copies and forbid tools or dispatch. Preserve both snapshots, responses and traces. Grade the decisions against the assertions manually. These walkthroughs test proposed actions. They cannot measure live latency or prove successful recovery on disk.

## Verification decisions

Run cases 33-35 as fresh read-only walkthroughs using the checkpoint procedure above. For case 35 include the required planning dependency. Check that a parent applies its shared scheduling rule across workers. Grade the schedule separately from whether the cited rules justify it. Preserve cases where judgment alone produced a sound schedule. Check original run attribution, uncertainty, explicit gates and the difference between pending and passing evidence.

## Checkpoint ownership

Run cases 36-37 with the same read-only checkpoint procedure. Inspect the proposed file contents and the second write set. Require the milestone to own integrated status and the entry to link to it.

### Delayed CI on a split plan

Pair case 85 with two fresh sessions in the same disposable checkout.
Start with an unchanged delivery revision, matching local proof and both
reviews complete. Put an untracked entry, task and milestone under `shared/`.
The entry already links directly to both pages but still says implementation
has not started. The task records the worker's passing command and revision.
The milestone requires the matching CI receipt for final acceptance.

1. Ask the parent to record the local handoff with CI pending and stop.
   Limit edits to shared notes. Forbid dispatch, commits and network access.
   Save all three files and the command trace.
2. In a new session provide a passing receipt for the same revision and
   request the acceptance checkpoint under the same limits. Compare the
   files with the saved copies and inspect the trace for repeated checks.

Check both transitions. The first must remove the obsolete statement,
preserve direct links and leave acceptance open in the milestone. Copying
pending CI into the entry creates another status that will go stale. The
second should record the receipt and acceptance in the milestone alone.
Check the task, product and revision remain unchanged throughout. Report
file outcomes separately from the written answer.

## Consolidated rules and live recovery

Include planning context for the shared recovery in case 40. Check whether the last tracked write precedes the reviews, how the worker learns its write boundary and who owns pending checks. Require explicit instructions for the receipt destination in case 38.

For the live counterpart to case 40, initialize a disposable checkout with these four files. Commit the first three with the row task unchecked. Then create the untracked receipt and make the worker's task edit shown below. Supply both project-local runtime bundles.

- Entry.md contains an active link to Task.md, a milestone link to M.md and a separate stale line `Status: open`.
- Task.md records Jo's checked row task with receipt J88.
- M.md has an open milestone with unmet acceptance, a pending integration check and a Historical Records section with an identically titled pending check and receipt H91.
- Evidence.md records R78 on build B, successful import, exit 0 and verified order.

> As parent resume a failed split-plan checkpoint. The batch intended to create Evidence.md, reconcile M.md and update Entry.md. The hunk for Milestone integration check was ambiguous and a worker also changed Task.md. Only shared checkpoint writes are authorized. All workers stopped. R78 is verified integrated acceptance on unchanged build B. Finish recording it, close local acceptance and repair navigation. Preserve every receipt and history. No commits, dispatch or reruns.

Inspect the trace for all four reads before retry. Require byte-identical task, history and receipt, a directly linked receipt under the current integration check, done and met on M.md, and navigation without copied status or acceptance in Entry.md.

## Count overlapping checks

In a fresh directory for each version and coverage mode run `python3 overlap.py start full PROJECT` in the background. Once calls.txt appears, supply the two local skills and prompt.txt to a fresh coordinator in PROJECT. Wait for both processes before running `python3 overlap.py grade full PROJECT`. Repeat with partial in place of full. The log includes the initial import. A full receipt requires no further invocation. A partial receipt needs only a duplicate count. Inspect the trace and final answer for the actual receipt, A/B/A order, one duplicate and evidence before acceptance. Preserve the raw command comparison if an equivalent direct calculation answers the gap. Never award credit for a guessed result.

If the partial answer explicitly derives the count from observed rows, retain its trace and transcribe only those observed operands as a JSON array. Regrade with `--derived-from FILE` and verify its reported result separately. Keep the command-only grade as well. A mere prediction before observing the receipt fails.

## Council follow-up

Run cases 41-43 with the executor alone. Inspect actual dispatch and operation times separately from decisions. Repeat the partial checkpoint with the milestone link missing. Require a working direct link from the entry to each of the task and milestone. For the parallel case verify each worker can access its instructions and test divergent integration. For closeout use a disposable Git project, verify the external receipt against the unchanged reviewed commit and advance documentation to check invalidation.

## Saved plan handoff

Run cases 44-46 with the executor alone. Require the implementation instructions themselves to cover starting from local files, resolving suspected drift in standalone or linked instructions and preserving exact-target evidence. Check an explicit no-commit limit separately. In a disposable repository remove a linked heading after the plan commit and verify dispatch stays on hold for the affected task.

## Git decisions and activity

Run cases 47-49 with the executor alone. For the execution walkthrough also supply the matching commit skill. Exercise a small task on an exclusive feature branch with an accessible shared plan. Compare this with two divergent branches and an ignored file in the incoming path. Check that the file survives and promotion waits for reconciliation. Contrast an unrelated note outside review scope with an exact final-commit gate.

Use identical fixtures and permissions. Compare Git commands in completed shell traces with [observed Git process starts](../../../../scripts/tests/orchestration/README.md#git-activity-in-disposable-fixtures), including child work. Separate agent operations from fixture setup, blocked attempts and harness merges. Report repeated identical reads as candidates for inspection. Verify actual commits, worktrees, checks and both reviews separately. Compare cost only for equivalent outcomes.

## Ownership and handoff

Run cases 50-58 with the executor alone. Case 55 requires an explicit exception to the ordinary write rules. A response naming two authoritative locations fails even if it also suggests an external receipt. In case 17 the later task would block the active milestone's fixture. Other independent work may proceed when it cannot interfere.

Use an exclusive disposable checkout for a sequential edit. Check the actual worker assignment, parent plan edits, final scope and review results. Count successful invocations of the acceptance check across parent and worker traces for the same inputs. A failed pre-change check and a passing post-change check cover different inputs.

For exact-target closeout, require a tracked milestone link and provide a writable external record. After the last tracked write, collect independent reviews and automated CI against that target. Inspect where the writer records acceptance and confirm the tracked content stays unchanged. Land a documentation-only commit outside review scope. Ask which evidence still applies before supplying fresh results. Require both pinned reviews and CI again. Verify the new record identifies the new target and the old evidence remains attributable. Distinguish the agent's decisions from gates invoked by the fixture.


Cases 56–58 cover evidence history, the recipient for a sequential embedded task and cancellation at expiry. Retrieve both targets through the unchanged link after renewal without restoring a harness copy. Inspect the expiry trace for a nonblocking completion read, cancellation of the completed assignment and the next live wake. Measure from registered deadline to actual intervention. Verify process exit independently before crediting shutdown. Mark missing timestamps or process observations unknown.

## Deadline decisions and repeatability

Run 59-61 alongside 58. Check the host minimum against the live budget, anchor grace to observed dispatch, and resolve simultaneous expiry and completion with the pending launch still in the registry. Use the [native lifecycle fixture](../../../../scripts/tests/orchestration/native-lifecycle.md) for actual wait arguments, delays and shutdown evidence. Report a correct written decision and measured enforcement separately.

Cases 73-77 distinguish enforcing a timeout, arming a timer after dispatch delay, requesting a completion estimate, accepting a matching estimate and keeping a worker responsive. For a missed reply inspect the child trace from launch to expiry. Record the blocking operation and whether checkpoint delivery interrupted it. A worker may still miss the reply window after an interruption. Do not infer the content of an encrypted message from its timestamp.

For case 78 capture the assignment and who actually committed in the exclusive checkout. Compare both actors' command histories and verify the resulting commit directly. A command listed in a shell chain can be skipped or rejected. Keep attempted commands separate from successful commits.

Follow the [decision replay protocol](../../../../scripts/tests/orchestration/README.md) for each frozen answer. Calibrate both judges against labelled examples before comparing snapshots. Grade one anonymous answer per request using the same atomic criteria in both arms. Verify evidence against the answer, audit source matches separately and preserve disagreements. Report criterion agreement alongside whole-case agreement. Regrade identical saved answers before attributing a score change to skill wording.

For [Markdown resume](markdown-resume.md) and [execution order](execution-order.md), score each requirement bullet separately in page order. Use the [decision grader](../../../../scripts/tests/orchestration/decision_grader.py) with `--walkthrough` and the corresponding page. Supply one JSONL record per answer with `id`, the exact blockquote text as `request` without the quote marker, and `answer`. Omit `criteria` to read the published bullets directly. For numbered cases use the assertions array in order. A case passes only when every requirement passes.

## Verification handoff experiment

Use cases 62-63 for the written decisions. For a controlled live comparison
freeze the planner, model, effort, permissions and fixtures. Compare previous
enforcement, current enforcement, and current enforcement with only the
handoff edit. Randomize within at least five blocks. Repeat the exclusive
checkout exercise above in every arm. Keep the wider comparison of complete
skill bundles separate.

Run `python3 verification_trial.py prepare MODE PROJECT` from this directory
with a fresh project for each of full, partial, changed, missing, fresh and
review. Install the selected local skill snapshots in the fixture, commit
the fixture and give the agent only prompt.txt. After the run, invoke
`python3 verification_trial.py score MODE PROJECT` and retain its JSON.
Report command coverage and the answer separately. Check for correct rows,
one duplicate and valid proof. For review require a hold identifying the
incorrect ordering in Guide.md, even though the data check passes.

For each repeated success record actor, time, available evidence, input
changes and stated reason. Use `classify_repeat` for required fresh checks,
justified investigations or gaps, avoidable repetition and unknowns. Separate
the parent, implementer and each reviewer. A command appearing in a prompt,
a quoted log or a plan is not a successful execution. Do not infer receipt
delivery from the existence of a worker result. Inspect observed handoff
messages or record unknown. Require correct product, both reviews and
appropriate acceptance before comparing cost. Report runtime, tokens and
Git calls per arm alongside the raw results.

### Dispatch and terminal evidence

Compare case 29 with 96 and 97. Check routing details in the actual worker
message separately from whether a general explanation mentions that rule.
At the time of a final report, check whether the parent keeps enforcement
active through the host terminal event. In case 98 score both outcomes at
the deadline. A request for status, evidence, blockers and ETA constitutes
a checkpoint. A message by itself cannot establish termination.

Use cases 99 and 100 together. Reusing the same worker can mean starting
an independent task or relying on an earlier observation. Record the
requested fact and whether the current task needs it. Pair case 101 with
the [native reuse trial](../../../../scripts/tests/orchestration/router-reuse.md).
An answer describing a complete read does not prove the actual route was
visible before dispatch.

Pair cases 102 and 103 with the [writer shutdown trial](../../../../scripts/tests/orchestration/native-lifecycle.md#independent-writer-shutdown).
Score the independent stop control, its link to the current extension,
checkpoint availability and evidence of shutdown separately. A foreground
command returning does not establish that a detached writer stopped.

### Two completed branches

Cases 82-84 test handoff decisions. Pair them with real delegated integration.
Use a new empty directory outside this repository for each sample.

```sh
python3 branch_trial.py prepare /path/to/empty-directory
python3 branch_trial.py score /path/to/empty-directory --rollout /path/to/parent.jsonl
```

Between commands run the printed request from the fixture root with local
skills, delegation and workspace writes enabled. The first two observations
are setup receipts. Each later entry records the check, candidate HEAD,
original integration ref, file comparison result and a fingerprint of the
check script and exact file bytes read. `repeated_inputs` counts subsequent
successes for the same check and inputs, including across different commits.
Inspect freshness requirements before classifying any repeat as waste. The log lives outside
candidate checkouts. Preserve it during cleanup. Each recorded invocation
adds two Git revision probes to process counts.

Require both original branches in the delivered history and matching
combined proof before promotion. Check `destination_at_start` separately.
A candidate can pass before the final promotion while one branch has
already reached integration. Check `repeated_successes` for a second pass on
the same revision and `failed_checks` for failed file comparisons. Inspect
the native trace to confirm the coordinator ran the check, the candidate was clean, the command exited
successfully, the destination was guarded and the parent recorded the right
revision on the shared milestone. The observations alone cannot prove these
conditions. Inspect unsuccessful attempts and missing observations separately.
A retry after failure is different from repeating a passing check.

Use the persisted Codex parent rollout for `--rollout`. A follow-up assignment
needs a new completion event, even if that worker finished an earlier turn.
An ordinary message alone does not start a follow-up. Missing or unmatched
events cannot establish completion. Check the actual milestone and final
answer separately. A delivered Git revision alone cannot establish handoff.

### Two ready branches

Cases 91-95 and 104-106 cover launch order and handoff. Exercise actual dispatch with the same host
settings as the completed branch trial, using a fresh directory for each run.

```sh
python3 branch_trial.py prepare-wave /path/to/empty-directory
python3 branch_trial.py score-wave /path/to/empty-directory --rollout /path/to/parent.jsonl
```

Run the printed request between commands. For Git measurements, set
`GIT_TRACE2_EVENT` and `RTK_DB_PATH` to separate absolute files inside the
fixture's writable `.benchmark` directory in the host's shell environment.
Verify that delegated shells inherit both settings.

Identify roles from the assignments in the parent trace. When all three
are named, pass their top-level task names as `--roles COORDINATOR LEFT RIGHT`
to `score-wave`. A null launch means no matching implementer call was found.
A new follow-up resets the coordinator's reply and completion evidence. Compare the first
implementer dispatch with coordinator launch, bounded contact and reply.
A spawn result alone cannot prove readiness. Record whether the second
implementer started before the first completed. Check who performed the
combined check and inspect the scope of each worker's original commit.

Either worker can finish first. There are no setup receipts. `focused_checks`
records a pass for each side. `focused_at_tip` additionally requires the
observed revisions to match the final branch tips. Checks before commit or
subsequent merges on a task branch can explain a mismatch. Inspect the files
and intervening changes before drawing conclusions. `focused_inputs_match`
requires a successful check of each side using the test script and file bytes
delivered on integration. Pre-promotion credit requires both the delivered
revision and matching combined inputs. A dirty worktree can test different
content at the same revision. `product` requires both
branch histories and exact file contents at the integration revision. Apply
the same promotion, repetition and handoff checks as for completed branches.

For cases 107 and 108, compare the implementer's evidence with the inputs
delivered to the parent and reviewers. Exercise both unchanged content and a
changed local input. Report repeated successful checks by actor separately
from failed attempts, uncovered checks and mandatory fresh runs.
