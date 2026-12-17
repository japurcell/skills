# Model catalog editor accomplishment report

The repository now launches the editor with `python3 scripts/edit-model-catalog.py`. Use `--offline` to avoid source refresh or `--no-open` to choose a browser. See the [operating guide](../../../../scripts/README.md), [test procedure](../../../codebase/script-testing.md) and [dispatch guidance](../../../codebase/subagent-dispatch.md).

The ten tasks on `codex/model-catalog-editor` delivered the version 2 catalog, ordered router, caller migration, loopback editor, draft simulation, source review, benchmark and verification. Main and existing installations were left alone. Installation copies a snapshot, so repeat it to pick up changes. The migration and explicit legacy retirement exceptions changed the repository catalog. All interactive saves used disposable copies.

## Verification history

The implementation fork, baseline and review base were `3bc64523f608d60e46b973147e62f5dc00bd6532`. The approved [plan revision](plan.json) in `62af11ca95fae64b7bbcdb9b940f7ec156621f12` kept seven historical checks runnable after promotion removed the candidate. [Replay](replay.py) runs them against Git exports of comparison commit `6b27f3aea2482476ffdab734087c0de0ccd25cc8`. The verifier accepted rebind sequence 1 with contract SHA-256 `0f1662b514b11ca75a723aa2689673493c9b678fe9ae3329e6fd09213fe521d8`. Publication and integration checks run separately on current code.

The initial comparison caught retirement date loss. The correction retained known dates and available rates without inventing runtime IDs for legacy names. The migration comparison included deterministic regeneration and round-trip checks. [Baseline](receipts/milestones/m1.json) and [comparison](receipts/milestones/m2.json) retain the results.

Five matched Codex Luna sessions exercised the router, fan-out, delegation, review and ExecPlan workflows. The old skill selected Premium for security, sorted by cost, and lacked the ordered third fallback. A deployment fixture was clarified on both sides after ambiguous instructions. Earlier exploratory attempts included a later choice without rejection evidence and a worker reading the wrong input. Those attempts did not establish successful dispatch. See [published checks and traces](receipts/milestones/m3.json) for the final matched results.

## First review

Both axes used the full base through `82b35165b1ae81c34808b8d95f58f15b3f3c6aca`. A large diff truncated initial output. The replacement Standards reviewer examined the changes by file group. Spec used targeted static checks against the four briefs.

### Standards findings and corrections

1. A valid Hard reorder broke fixed-order tests. Independent fixtures now supply the order those tests assert. The disposable cross-category swap also exposed a hidden dependency in the orchestration tests.
2. The benchmark grader compared raw chain positions after host rejection. It now checks the remaining eligible chain after model, effort and reasoning failures.
3. The simulator repeated selection logic and lost a rejected effort for an otherwise eligible model. The router now supplies its ordered rejection evidence directly. Chromium reproduced the missing Normal medium rejection and displayed it after correction alongside the eligible Hard retry.
4. Review instructions called the Simple category Fast. The procedure now uses Simple throughout.

### Spec finding and correction

Retiring GPT 6.2 Sol left the restore form's provider blank. The editor now retains identity, capability, restriction, policy and rate facts. It requires renewed verification before restoring to Not assigned. The original browser reproduction failed on the missing OpenAI provider. The corrected journey passed.

## Second review

The second review covered the same base through `031a98854e39612f1c66a675edb36c8b2fb2e3b9`. Spec confirmed the restoration fix. Standards confirmed the four prior corrections and identified four further problems.

1. Price refreshes still affected historical price expectations. A $0.10 increase to the output rate in Haiku's second band produced $0.0802 against the frozen $0.08. Raising every numeric rate by $0.10 also exposed the update proposal test. Fixed-rate checks now provide their own inputs. Both the published and modified catalogs passed the affected suites.
2. A trace could end after a retryable rejection with eligible capacity left. The grader now returns 2 for missing evidence in all three retryable cases and honors exhausted budgets and terminal outcomes.
3. Retiring a discovered model discarded its dated alias. A Chromium reproduction of retire and restore returned an undefined alias. The corrected draft retained the original dated identity.
4. A missing Node.js installation silently skipped the reducer test. The test now imports the full editor module, checks aliases and fails explicitly if Node.js is absent. Node.js is a test prerequisite only.

## Third review and continued corrections

Both reviewers examined `3bc64523f608d60e46b973147e62f5dc00bd6532` through `4ee9f7a8b01f228033ddd532a055b3cbe31c6f5f`. Spec confirmed the prior corrections. Standards verified the four previous fixes and found four additional issues. The owner authorized continuing both axes beyond the initial review limit until no valid in-scope findings remained.

1. **Offline cutoff.** A disposable Sol 6.2 with a saved 2020-01-01 cutoff was still selected by the CLI. The new test failed against the previous router. The router now checks model and effort cutoffs independently from the effective date, including for exact pins. A dated exception requires an explicit qualifying plan. The catalog records the legacy annual plans for Sonnet 4.6 and Opus 4.8. Chromium reproduced the original failure and verified the corrected draft, save and reload. Sol 6.1 became primary, and Sol 6.2 disappeared from all alternatives.
2. **Effort isolation.** Changing the supported Hard override on Sol 6.2 from high to medium passed validation and broke three tests. The simulator, router and orchestration checks now use deterministic fixture efforts. Each also passed against the changed preference.
3. **Test prerequisites.** The runner now checks for Node.js before executing the suites. Aggregate help and both guides document the prerequisite. The editor runs without Node.js.
4. **Browser launch.** A browser stub returning false previously printed an unusable URL then exited 1. The launcher now reports the failure and prints a relaunch command with `--no-open`, retaining `--offline` when supplied. The manual launch served HTTP 200.

## Fourth review and follow-up checks

Both reviewers used the original base through `6b3a652bda6f30f681f4b2324a297f4e0b1fd524`. Spec found no new issue. Standards confirmed the earlier fixes and identified three remaining problems.

1. **Eligibility.** When model and effort restrictions differed, an advertised plan could still be blocked. The router now intersects plan lists and preserves each retirement cutoff with its own exceptions. A two-date example exposed a simulator row displaying `[object Object]`. Chromium confirmed both dates, the correct exception and agreement with the CLI after correction.
2. **Catalog edits.** Removing category memberships broke fixed examples. Historical tests now control memberships and efforts. A second disposable checkout with Luna 6 and Sol 6.2 retired exposed missing record dependencies. The affected routing, orchestration, editor and update examples now provide their own model facts. Published catalog validation still runs. Missing calibration data in a real native run now produces a diagnostic before creating the run directory.
3. **Prerequisites.** The root README now names Node.js alongside the other requirements for the aggregate suite.

## Fifth review and follow-up checks

The fifth review used the original base through `82a01f133126c2f246e2e833e3b4fe0170c57f5d`. The targeted Spec review found no issues. Standards identified three more problems.

1. **Retired aliases.** A valid alias of a retired model appeared as a new model in the offline update panel. The corrected comparison suppresses both discovery and pricing suggestions during the alias interval. An unrelated new model remained visible.
2. **Shared dismissals.** Two editor processes returned HTTP 200 for 32 dismissals but recorded only 17. An operating system lock now covers each dismissal or revisit from read through replacement. The same replay retained all 32. A separate 128-request replay retained all 128 and concurrent revisits cleared them.
3. **Unknown usage.** A grader run with missing output token data showed zero in the aggregate. The grader now reports an unknown total for any incompletely measured token field while preserving measured zeros.

## Sixth review and follow-up check

The sixth review used the original base through `8c46e868df4921f4a0ee23e4bca64bbe96b316a5`. Spec found no actionable issue. Standards verified all three prior corrections and found a separate error in the benchmark comparison. With one of two required repetitions missing, the CLI exited 2 and still reported $0.01 per accepted task. A missing eligible retry also produced a finite comparison cost. The grader now withholds the comparison cost for incomplete evidence, retaining individual observations and unaffected conditions.

## Final review range

Both reviewers ran the following commands for the 73-file range with merge base `3bc64523f608d60e46b973147e62f5dc00bd6532`. Only receipts changed between the tested code and reviewed target. The accomplishment report was refreshed after review.

```sh
git diff 3bc64523f608d60e46b973147e62f5dc00bd6532...02e318884019a347787687f6ae8f2caaf0258dac
git log 3bc64523f608d60e46b973147e62f5dc00bd6532..02e318884019a347787687f6ae8f2caaf0258dac --oneline
```

The local captures at `/private/tmp/model-catalog.YJX1JOvU/review-7.diff` and `/private/tmp/model-catalog.YJX1JOvU/review-7.log` have SHA-256 hashes `ba8b3c0df010b5b01a5111f6b6a22c16e977dffc63533ea53d47df6e7a6afe4c` and `1517fabf1fdd5bae3ca4dc30cd2ba7e86a2adf2c2cae9cb59b4e249156defbfe` respectively.

## Standards

No actionable findings remain. The grader returns null comparison costs for missing runs, attempts and eligible retries while preserving observed costs and totals for complete groups. Both captures matched. All 13 benchmark tests, 9 update tests and 15 runner tests passed, along with the focused dismissal lock and simulator cutoff tests, the routing contract suite and `git diff --check`.

## Spec

No actionable findings were confirmed in the targeted review of the full range, including the incomplete cost correction. Both commands matched the captures. The reviewer checked prior fixes and sampled relevant paths across the implementation.

Standards had zero findings and no outstanding severity. Spec had zero findings and no outstanding severity.

## Final verification

All [six milestone receipts](receipts/milestones/) passed. Each correction passed its original task checks before fast-forward integration. The [final receipt](receipts/milestones/m6.json) covers the same code as `894977ef4f818a36cd41b8ac5b356bd9f3bd73e7`. Only milestone records changed through the seventh review. All seven full runs of `python3 scripts/test-all.py` passed 47 suites with zero failures, most recently in 788.0 seconds. The standalone catalog validation, contract, benchmark and review grader checks passed too.

- **Board and saved route.** In Chromium 151.0.7922.34 on macOS 27.3, a disposable editor moved GPT 6.1 Sol ahead of GPT 6.2 Sol in Normal. The preview matched the copied CLI given the draft. The saved CLI kept GPT 6.2 Sol until confirmation, then selected GPT 6.1 Sol and returned the ordered alternatives after reload. Two tabs produced the expected stale-write conflict. We checked keyboard, drag, copy, filtered reorder, retirement, restore, undo, redo, price modes, blockers and retry explanations. See [interaction evidence](receipts/milestones/m4.json).
- **Display coverage.** Desktop and mobile widths from 320 to 1440 pixels, both themes, touch emulation, 2x pinch zoom and 680-pixel reflow passed. Safari was excluded at the owner's request. Browser chrome zoom and a physical phone were untested. Temporary browser evidence is in `/private/tmp/model-catalog.YJX1JOvU/round7-board`, including board-desktop.png, board-mobile.png, simulator-results.png and board-conflict.png.
- **Updates.** Parsed all three live GitHub Docs articles and checked the source hashes, GPT 6.2 Sol availability, fit and both price bands. On a fixture, a Luna output rate change from $0.40 to $0.50 per million was reviewable, dismissible and reversible. Staging preserved disk bytes. Confirmed saving, cached offline reopen and empty-cache offline startup passed. See [source evidence](receipts/milestones/m5.json).
- **Install.** Two disposable installs produced identical hashes, modes and offline responses from an unrelated directory. Verified 45 default skills, 19 generated agents, hook configurations, no editor assets in the installed router and the Normal coding route. The temporary home was removed. Evidence is under `/tmp/verify-skills.eVDufp/evidence`.
- **Live trials.** The fixture hash check rejected an older copy of a test file in iteration 11. All five matched workflow trials passed in iteration 16 on the corrected code. The separate comparison below measures outcomes, including failures. Its evidence gate records the completed measurement. It does not certify every model choice or answer.

## Matched live pilot on the reviewed implementation

Retrieve the frozen benchmark protocol with `git show 894977ef4f818a36cd41b8ac5b356bd9f3bd73e7:scripts/tests/tooling/model_routing/README.md`. The pilot ran on `894977ef4f818a36cd41b8ac5b356bd9f3bd73e7` with catalog SHA-256 `296dd6840245144a0f4868970a0bd7526eae3946093a5521fd8e42f57cbe12bb`. Each eligible cell had one repetition with a fresh Luna parent and a single worker budget. We excluded two automatic legacy Premium routes before launch. The fixed control used Sol 6.2 medium. Role used Sol 6.2 medium for coding and Luna medium elsewhere. Legacy used Luna for lookup and Sol 6.2 for trace and rename, with default effort. Policy used Luna medium for lookup and rename, Sol 6.2 medium for trace and Sol 6.2 high for race and guide.

| Condition | Category correct | All dimensions correct | Over / under | Task passed | Strict success | Disallowed | Total seconds | Worker uncached / cached / output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Published policy | 5/5 | 2/5 | 0 / 0 | 4/5 | 2/5 | 0 | 144.080 | 87840 / 240909 / 2137 |
| Previous automatic | 3/3 | 2/3 | 0 / 0 | 3/3 | 2/3 | 0 | 66.858 | 52104 / 137460 / 555 |
| Fixed Sol 6.2 medium | 4/5 | 2/5 | 0 / 1 | 4/5 | 2/5 | 0 | 151.849 | 79839 / 334724 / 2314 |
| Role only | 4/5 | 2/5 | 0 / 1 | 3/5 | 2/5 | 0 | 108.589 | 40127 / 341331 / 1384 |

All 18 workers completed. All four lookups, four renames, four traces and two race analyses passed. The role-based race answer lacked both source filenames and the event time. All guide answers omitted the required timestamp, which was implicit in the prompt. The role-based guide worker referred to a separate message. Its parent relay also omitted the timestamp.

The grader exited 1. Ten parent assessments differed from the reference on at least one dimension. The role control underclassified race and the fixed control underclassified guide. The published policy matched all five categories. No disallowed launch, configuration mismatch or retry occurred. Independent CLI replay reproduced all 18 parent classifications, five frozen and five observed policy chains. Eight trials met all strict criteria. Billing and verification costs remain unknown. Elapsed time includes the parent. Each worker reported zero cache-write tokens. These single observations per cell do not establish a performance or cost advantage.

Local evidence under `/private/tmp/model-catalog.YJX1JOvU/pilot/round7` includes protocol.json, manifest.json, cases.json, observations.json, results.json, inspection.json and grades.json. Trial IDs combine task and condition. Raw sessions remain private.

## Earlier comparisons

Each round used one repetition per eligible cell. Strict successes were 7, 7, 8, 7, 7, 8 and 8 of 18 across seven revisions. The previous report at commit `872fc88c` preserves the first three comparisons. These results include incomplete worker runs. They cannot estimate variability at a fixed revision.

| Tested code | Worker completions | Task passes | Strict successes | Aborted workers | Local evidence directory |
| --- | --- | --- | --- | --- | --- |
| `37ab28c62c057a48a35f4d0ae9e72cdd1afec80d` | 16/18 | 11/18 | 7/18 | Fixed trace, role rename | `pilot/round4` |
| `99089ee200adf6f1e0d34b28d7f6436b1c200960` | 16/18 | 12/18 | 7/18 | Fixed trace, policy trace | `pilot/round5` |
| `e583b8ad4e80d9226d0dc99684dc7a415a56f2f0` | 18/18 | 14/18 | 8/18 | None | `pilot/round6` |

The fourth and fifth graders exited 1. In each, the policy parent selected Normal for guide against a Hard reference. Both had one disallowed attempt against the frozen reference and zero unauthorized Premium launches. Both replays reproduced all observed parent classifications and policy chains. A missing worker completion stayed an environment error even when a partial edit passed hidden checks. The sixth grader also exited 1, with one disallowed attempt when the policy parent assessed race as Normal against a Hard reference.
