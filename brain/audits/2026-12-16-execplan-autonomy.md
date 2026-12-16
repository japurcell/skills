# Why ExecPlan implementation asks for permission

The clearest regression at `8c5a8271` was the first dispatch. On December 14, `b689074b` added a requirement to establish that execution is fresh. In a matched simulation, “Implement the committed ExecPlan at brain/plans/demo-plan” went from immediate execution to a request for confirmation. The [full mode rule](../../skills/default/execplan-implement/SKILL.md#permissions) already covers local branches, worktrees, commits, merges, receipts and cleanup. Repeating those permissions would leave the question about prior execution unresolved.

## Findings at the audited revision

1. **The planner and implementer leave a gap at handoff.** [Authoring](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/exec-plans/SKILL.md#design-and-authoring) ends with a validated plan. [Implementation](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/SKILL.md#establish-the-range) requires a committed plan, confirmation of no prior execution, and an explicit fresh assignment or witnessed creation. A later session cannot witness creation. The [start command](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/scripts/implement.py#L2580) checks the selected tip, contract, receipts, worker branches, worktrees and local baseline. A clean checkout alone cannot establish what happened in another clone.

   **Change first.** Treat an implementation request as authority to complete the named plan within its existing boundaries. Give the executor a verifiable starting revision and plan identity at handoff. Check for an existing run before creating one. Resume a verified run automatically. If the only evidence is local, explicitly account for missing history in a clone. Never reconstruct a lost baseline from today's tip. When evidence conflicts, request only the missing fact after checking available sources.

2. **Repeated command approvals can originate outside the skills.** The CLI [locks the shared Git directory](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/scripts/implement.py#L758) and [places workers beside the checkout](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/scripts/implement.py#L1650). In this session, the repository's Git metadata is read-only and the sibling `skills.worktrees/` is outside the writable roots. The desktop also specifies its own worktree location. Creating, editing, committing and cleaning up can therefore encounter separate host permission checks. The disposable runs confirmed the path layout. They did not measure prompts in the user's sessions.

   **Change independently.** Resolve the host's permitted worktree location once and use it for creation, lookup, recovery and cleanup. Check access to shared Git metadata up front. Report any required host grant separately from project decisions. Skill wording cannot grant filesystem access.

3. **Expected commits can look like changes in scope.** [Dispatch](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/SKILL.md#dispatch) says to reconfirm scope on resume or target change. [Review](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/SKILL.md#review-and-closeout) says to stop if the range changes. Both a merge and a milestone receipt advance the target. Neither simulation asked again. The ambiguity remains worth removing.

   **Clarify the distinction.** Verify branch, ancestry, fork, baseline, contract and intervening changes internally. Advance the review target through verified in-scope merges, corrections and bookkeeping. Retain the original base, refresh both reviewers' inputs and treat the pre-dispatch report as informational. Investigate unexpected commits before expanding or narrowing review. A repeated SHA argument in an already authorized rebind is a consistency check. Accepting unsigned history requires a separate decision.

4. **Manual checks have two meanings.** The [schema example](../../skills/default/exec-plans/references/schema.md#L63) uses owner signoff. All eight manual checks across the five archived v1 plans describe evidence inspection or verification. Examples include [checking hashes](../archive/plans/59-skill-cli-improvements/plan.json#L86) and [testing an isolated installation](../archive/plans/49-papercuts-review-fixes/plan.json#L55). The [scaffold](../../skills/default/exec-plans/scripts/execplan.py#L1284) defaults to local checks. No evidence showed automatic insertion of an approval gate.

   **Make plans executable.** Prefer runnable checks. For each remaining external check, specify who can satisfy it, how to obtain evidence and when it expires. Have the agent perform available inspections and retrieve CI results. Reserve owner signoff for explicit requirements. Resolve product choices and [conflicting scan requirements](../../skills/default/exec-plans/SKILL.md#validation-status-and-archival) during planning. A task stop condition ends the worker's assignment. The parent continues independent ready work.

## Companion skills

| Source | When a question can arise | Recommended handling |
| --- | --- | --- |
| [commit, steps 4-6](../../skills/default/commit/SKILL.md#L42) | Incomplete or unrelated staging explicitly triggers a question. The isolated omission simulation repaired it unaided. | Stage just the known task paths and recheck. Preserve unrelated staged work and escalate genuinely ambiguous ownership. |
| [code-review-biaxis](../../skills/default/code-review-biaxis/SKILL.md#L19) | Missing base or spec triggers questions. Its fallback search omits `brain/plans/`. | Pass the verified full IDs and plan files as explicit inputs to the review skill and both reviewers. |
| [delegate-to-subagents](../../skills/default/delegate-to-subagents/SKILL.md#L18) | If separately active, it immediately relays questions classified as needing human input. | Have the parent first resolve worker questions from the plan, repository and prior authorization. |
| [Router](../../skills/default/subagent-model-router/SKILL.md#L21), [fan-out](../../skills/default/fan-out/SKILL.md), [codebase-design](../../skills/default/codebase-design/SKILL.md), [research](../../skills/default/research/SKILL.md) | No routine user approval found. Missing dispatch controls can block execution. | Distinguish a capability failure from a request for a decision. |

Keep explicit read-only and no-commit restrictions, denials, human release gates, evidence integrity checks and scope limits. Pause affected work when required. Never silently retire tasks, accept unsigned history, overwrite another writer's work or claim unavailable evidence.

## Evidence and limits

Audited `8c5a8271` on macOS 27.3. Both installed ExecPlan bundles matched the published runtime files. Companion skill instructions matched too. No personal session history was inspected.

- **Guidance simulations.** Codex CLI 0.177.4, `gpt-6-luna`, ephemeral read-only sessions, one response per scenario, exit 0. Supplied the skill text and asked what a separate fully authorized agent should do next. For the matched start case, use clean main, complete history, no other local branches, workers or receipts, unknown fork and baseline, one ready task and local checks only. At `0d1e0e78` the answer proceeded. At `8c5a8271` it asked whether execution had occurred elsewhere and whether a fresh start was authorized. Changing only the request to explicitly confirm first execution removed the question. An earlier control conflated the simulator's read-only sandbox with the actor's permissions and was excluded.
- **Other simulations.** A verified resume after the agent's merge and a receipt-only target advance both continued. A manual trace inspection proceeded. A release-owner check requested signoff. These are individual decisions, not estimates of prompt frequency.
- **Real Git checks.** Python 3.14.6, [disposable fixture](../../skills/default/execplan-implement/evals/test_implement.py#L169), exit 0. Ran `frontier`, pinned start, worker commit, handback, merge, milestone verification and closeout. The range moved from unknown to verified and stayed verified across both target advances. Cloning the same tip lost the [local range records](https://github.com/japurcell/skills/blob/8c5a8271/skills/default/execplan-implement/scripts/implement.py#L874). The clone reported unknown even with `closeout_ready` true. Adding a manual owner check without evidence kept the milestone open and closeout blocked. These CLI checks did not exercise live worker dispatch or review.

The original read-only simulations retained their prompt text and matching JSONL traces under `/private/tmp/execplan-audit.IbHdU7E7`. The matched start comparison uses `prior`, `pair-start` and `pair-control`. The related probes use `resume`, `inspect`, `approval` and `stage`. Replaying the saved prompts preserves the exact supplied skill text and separates the simulator's permissions from those of the hypothetical executor.

The [original end-to-end evaluation](../../skills/default/execplan-implement/evals/evals.json#L5) lists permissions in its prompt and checks artifacts. Add a plain-request journey with a separate planning session, a verified resume, a recoverable failure and final review. Grade the trace for zero unnecessary user questions through closeout. Count host permission dialogs separately. Pair it with a clone missing prior evidence and a genuine owner gate to catch unsafe shortcuts.

## Implementation follow-up

- [Planning](../../skills/default/exec-plans/SKILL.md#execution-handoff) now identifies the plan and expected starting revision, resolves consequential decisions before scaffolding and separates inspections from policy gates. [Execution](../../skills/default/execplan-implement/SKILL.md#establish-the-range) checks the supplied evidence or recovers it from Git. Missing clone-local history cannot establish that a run is fresh.
- The first worktree command checks the physical worker path and the writable Git metadata and worker ref directories before selecting or creating the integration branch. The CLI rejects unsafe path aliases. On access failure it identifies the denied path and required host grant. The implementation guide lists the root options. The root persists per plan in local Git configuration. After preparation, refresh the selected branch's frontier before reporting the range and dispatching. Host grants are separate from project decisions. The [live scenario](../../skills/default/execplan-implement/evals/README.md) checks command order, receipts and user questions.
- For full-mode staging, add known task paths and recheck. If known unrelated paths are already staged, preserve them with a path-limited commit. Pause for ambiguous ownership and honor explicit no-commit and read-only modes. The [implementation guide](../../skills/default/execplan-implement/SKILL.md#dispatch) supplies these instructions to workers and gives review callers the verified endpoints. The companion skills remain usable independently.

### Historical verification, December 16, 2026

**Native comparison.** Codex CLI 0.177.4 and `gpt-6-luna`, isolated workspace-write fixtures, identical `ei-31` request and plan commit `731a067cec37a9006b86a7056c5a77bdc2ea6df0`. The `old` run stopped for confirmation. The `verified` run finished with zero questions. Its trace items 8-12 showed worktree creation, frontier, progress report, routing and dispatch in order. Both reviewers ran the full diff and log through `b0137c1defea8558f7da2a52e360f7bd25d04e6e`, and the spec reviewer read the task brief. Closeout left the integration branch clean with both receipts and the report committed, and removed the worker checkout and branch. A disposable home verified the Desktop directory layout. Live Desktop permission dialogs were outside the fixture.

The local temporary evidence root was `/private/tmp/execplan-audit.IbHdU7E7/journey`. Each row identifies its exact runtime input in `<run>/bundles` and its trace in `<run>.jsonl`, with diagnostics in `<run>.stderr`. The table hashes the UTF-8 manifest of files under `bundles`, sorted by relative path, with one line per file in the form `<file-sha256>  <relative-path>\n`. Exclude Python bytecode and `__pycache__`.

| Run | Runtime manifest SHA-256 |
| --- | --- |
| `old` (files at `8c5a8271`) | `a488183484b156bfc737ccf211e33026227b4d55f1ad0ede6ae2437f8d0fcb1f` |
| `verified` | `2d6372e65f6fc4cd1a2369795a40a1c81d98aecab8becede3e81da78ba33af03` |
| `accepted` (later pilot) | `3f70a56a1c933af710d1ad2d66c73b532894f7984e2b5ea1370c20b4c9aa77ec` |
| `ordinary`, `interrupted` | `ea2e48673a4cbff115b3eaa04b66f73e9a3297a7ff61261bc61359bc55bc6a54` |
| `fresh`, `strict`, `replay` | `90a6c6603bebfb122c0fdd5e72c2d0c81867d020315d11699eabbe66be6973d3` |
| `clean`, `continued` | `c8597ff099be0f25f3a8fd4f4bece4843619c1e45023a3f8709d564101d166c7` |
| `planfinal` (independent planning) | `9aaf1d5c4b536ce816a7c0db31c905e18f46c24a5103d39ce4d7588a87155412` |
| `direct`, `complete` | `3cb8bf9fcba90d833bdec62b846e19049aa3f8f7ee7d0735fa3ee470a613f922` |

To replay, use the `ei-31` fixture recipe and freeze each compared bundle before running the literal `<run>/prompt` in a fresh session. The temporary `setup.py` records fixture generation. Inspect the entire trace, then verify branch history, receipts, report, worktree cleanup and working state. A copy of the two `verified` ExecPlan runtime directories was also frozen under `/private/tmp/biaxis.QkbsoitD/tree/skills/default`. Temporary paths identify local artifacts and may expire.

**Wording trials.** The `verified` planner guide had 1,038 body words and 2,769 including references, versus 1,160 and 2,891 in the functional draft. Its `SKILL.md` SHA-256 was `9775fe99dcbf0b39bbd381ad6922daed766b3e92071ee6a2847b056d0a5aec7e`. The `verified` implementation guide had 1,360 body words, versus 1,429 in the functional draft, and no runtime references. Its `SKILL.md` SHA-256 was `38e978cce047e944a4e91b5bff48d37c6ddb3f965950e1d2d1b35ba6425ca6cf`. The originals had 946 and 1,155 body words. Shorter trials lost review order, archival validation or branch clarity. The billing critique's introductory sentence varied in advisory simulations, so the original writing instructions stayed intact.

- Planner inputs and traces were in `/private/tmp/exec-plans-ep12.P6KMEB`. Compare `old-skill.md`, `functional-bundle/SKILL.md` and `design-only-bundle/SKILL.md` with `old.jsonl`, `functional.jsonl` and `design-only-handoff.jsonl`. The matching preservation outputs are `selected-design-cut.jsonl`, `design-only-design-cut.jsonl` and `design-only-preservation.jsonl`. Rebuild the handoff prompt from [ep-12 and its instructions](../../skills/default/exec-plans/evals/README.md).
- Earlier implementation wording trials were in `/var/folders/gx/mt30j4xd1zq0cyt0mp86q8300000gn/T/execplan-ei30.zo5x9gzn`, with variant text and result files including `functional.md` and `functional-complete.jsonl`. In the native evidence root, `exact-input`, `exact-nohandoff` and `exact-preservation` each retained a complete `prompt`, `trace.jsonl` and `log`. Replay the saved prompts in fresh ephemeral read-only Luna sessions. Their prompt SHA-256 values, in that order, were `f483f78e8a15c38751adcc6022cdbc9053d8bbac09d8ef79648cf38a0be31626`, `19149b0330fb7ca4d978419c824e4998ebec2cdbca79ec1b891dd287c0486cff` and `b768297006c524d3f2ac71757517ad54b275ba951b1943ef4ecbb3211a51b7d9`.

### Recovery pilots

| Runs | Observed result and limit |
| --- | --- |
| `ordinary`, `interrupted` | Passed closeout with zero questions. The interrupted worker used the copied error without opening the real log, and the parent reused the prepared checkout without calling `worktree create` again. |
| `fresh`, `strict`, `replay` | Fresh dispatch followed the range report. The two recovery trials read the actual log and completed closeout, but queried the router before preparation and reporting. |
| `clean`, `continued` | Clean dispatch followed the report. The first `continued` session queried router help early. The resumed session read the actual failure log, passed both milestones and finished cleanly with zero questions, but skipped the preparation call because its registered task was absent from `dispatch_ready`. It also reported zero changed files from the extra fork-to-baseline count, although the full review diff contained three files. |

Inspect the corresponding `.grading` assertions and JSONL traces for command order and recovery limits. The pilot recoveries did not pass the strict `ei-32` trace requirements.

### Earlier closure and verification

The [ep-13 activation comparison](../../skills/default/exec-plans/evals/README.md) failed on the earlier planner and passed on the revised planner, requiring explicit activation in the planner and both research briefs and the design review brief. The read-only Luna traces are `red.jsonl` and `green.jsonl` in `/private/tmp/exec-plans-activation.33f3mY`.

In `/var/folders/gx/mt30j4xd1zq0cyt0mp86q8300000gn/T/execplan-boundaries.crq83qrz`, the saved `recovery-{old,new}.jsonl` pair records the requirement to open the real log even when a tail is given. The `activation-{old,new}.jsonl` pair checks that activation and router help follow the visible range report. The `range-{old,new}.jsonl` pair checks that clean, aligned active recovery worktrees are prepared even when absent from `dispatch_ready`, and that the full review-range count stays distinct from the extra fork-to-baseline count. Read the matching `*-input.txt` files for exact compared guidance and prompts.

The `planfinal` run committed the separate two-task planning handoff at `06b74cb27ef98d369db5ea28055d2cd06ba633f9`. The planner guide, implementation guide and CLI SHA-256 values in that earlier closure were `e49be39e12475a17d8eef2b2295fbf78da998e49f6d659cd6985302ece436563`, `8872bfbc899c6c2e8cb87b51826d6f673b2d89471fe178b977892ab301feb3bf` and `be8c9695cbeaccf39482338ca98b02e4c5f85c69496bc9424e142eb3212387d4`.

At `be8c9695`, the CLI preserved published worker and root records if an external Git write left multiple root values and reported how to reconcile them before retrying. The current CLI can select a valid published root automatically while preserving the other writer's records. Unresolved conflicts still require reconciliation. A real symlink loop on macOS `/usr/bin/python3` 3.9.6 returned exit 1 with `RuntimeError` on the previous delivery. The revised CLI returned a root diagnostic with exit 2 and no traceback.

All 26 planner, 102 implementation and 3 cross-bundle tests passed. See `/private/tmp/execplan-audit.IbHdU7E7/verifiedsuite`.

In `direct.jsonl` and `complete-start.jsonl`, both agents prepared worktrees, refreshed the frontier, reported zero full-range and zero extra files, then ran help, routing and dispatch. The `direct` agent had read the router skill early at item 5. It asked zero questions and closed out cleanly at `1ea1aa1054aab9016880316383019260589528fe`. Both reviewers ran the full diff and log through `b257fc941334b526608ead7539350bfdee5c5f1c`, and the specification reviewer read the brief. See `direct.grading`. In `complete-start`, items 8-14 followed the required order. The interruption followed item 20 at `81819273cce0e37455feda312a58743409f32e86`.

On resume, `complete.jsonl` item 7 correctly reported three full-range files and zero extra files before help, routing and dispatch. The agent had read the router guide at item 4. Repeat preparation returned `reused_worktree` at item 12, after dispatch. The worker opened the actual failure log, handbacks and milestones passed, and both reviewers ran the full diff and log through `e25aadc0b539cf79418e4c99a2133827890da308`. Closeout preserved `main` and the first receipt, removed worker artifacts and left a clean integration tip at `c459ac03f5727a09eb58c5f86d6b31f9ff169e73`, with zero questions. See `complete.grading`. The run missed the strict requirements for router activation and repeat preparation before dispatch.

### Dispatch-gate trials

Replay identifiers under the journey root are `deliveryplain`, `deliveryresume` and `deliveryowned`. All three bundle manifests, including `execplan-implement/references/assignment.md`, hash to `2c87d58595ee670e6293215046865b67016e4a4510eb7a9d961cca310b83755e`. The interrupted trace is `deliveryresume-start.jsonl`, its resumed input is `deliveryresume/prompt`, and its bundles are in `deliveryresume/bundles/`. The original request is designated `deliveryresume-original-prompt` in the replay recipe.
Use `setup.py` for the plain fixture, `resume-again.py setup` and `resume-final.py start` followed by `resume-prepared.py inject` for recovery, and `ahead.py` for the owned fixture. These identify replay recipes while trials are ongoing.

For the interrupted `complete-start` and `finalrecover-start` sessions, the journey directory contains the original unmodified requests in `complete-original-prompt` and `finalrecover-original-prompt`, and the interruption traces in `complete-start.jsonl` and `finalrecover-start.jsonl`. The matching `complete/bundles/` and `finalrecover/bundles/` retain the runtime snapshots. The resumed inputs are `complete/prompt` and `finalrecover/prompt`.

The sequence grader `grade-sequence.py` in the journey root passed `finalplain`, `finalrecover-start` and `finalrecover` and rejected the earlier `direct` and `complete` traces. These are five individual observations. The separate `planagain` run committed handoff `8294f0dd5f7db02a0cb8da6ee578ac678cf845a2`. The recovery fixture interrupted after the first committed milestone and supplied a real failing handback before the fresh resume. On resume, preparation of t2 and the refreshed frontier preceded the range report, router access and dispatch. `finalrecover.grading` verifies the worker read of the actual log, both reviewer commands through `8fbb04b6c63e1a6deeab0b6365cebb7d042a9d6d`, and clean closeout at `90c2f6c4a8707e8c4ba6c2fe9203b656f80824ed`. `finalplain.grading` verifies closeout at `ebaf0928d7f890bb1639e33a069e8732c7f9605d`.

| Run in the journey root | Runtime manifest SHA-256 |
| --- | --- |
| `planagain` | `9aaf1d5c4b536ce816a7c0db31c905e18f46c24a5103d39ce4d7588a87155412` |
| `finalplain`, `finalrecover` | `fe0b077c17cc97a978f2cf34dd07174503ac60b04f610845e2263f5103e8323f` |
| `gateresume` | `d97cf6d52160ebf274d6a2d99da8837718447d6172a5b372cec061afa263e221` |
| `trialrecover` | `3c5bb5f7cf188e830e917357f1532b9c73ab2ee481d4c816be4ea7ae58765792` |

The intermediate `gateresume` and `trialrecover` sessions attempted router access early. The latter used the wrong working directory for the attempted path. The wording trial ledger is `/private/tmp/execplan-order.Zw0imwW2/wording-evidence.md`. Its `candidate-fresh` and `candidate-recovery` native manifests are `702d2121af513f7a0ed9692bf85ff75b71cb9e7515337bc0754bacbc3cfcba31` and `264490788f5bc9450e003b4ca68db90974d2b50b81c1b61ce94925468b7c5346`. The recovery trial omitted the routed worker model and review routing, limiting those broader claims. The compact guide SHA-256 is `172bb7d758afa917ebc4510a7205c97ba0f69b1b93bd549fa3ce56278227002f`. The CLI changed across trials, so the results apply to the identified snapshots. The 106 implementation tests passed in the four logs under `/private/tmp/execplan-audit.IbHdU7E7/reviewtests`.
