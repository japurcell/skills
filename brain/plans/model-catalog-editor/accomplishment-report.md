# Model catalog editor accomplishment report

The repository now launches the editor with `python3 scripts/edit-model-catalog.py`. Use `--offline` to avoid source refresh or `--no-open` to choose a browser. See the [operating guide](../../../scripts/README.md), [test procedure](../../codebase/script-testing.md) and [dispatch guidance](../../codebase/subagent-dispatch.md).

The ten tasks on `codex/model-catalog-editor` delivered the version 2 catalog, ordered router, caller migration, loopback editor, draft simulation, source review, benchmark and verification. Main and existing installations were left alone. Installation copies a snapshot, so repeat it to pick up changes. Only the migration changed the repository catalog. All interactive saves used disposable copies.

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

## Final review range

Both reviewers ran the following commands for the final 71-file range. The merge base equals the fork and baseline. The rebind introduces zero extra fork-to-baseline files.

```sh
git diff 3bc64523f608d60e46b973147e62f5dc00bd6532...4ee9f7a8b01f228033ddd532a055b3cbe31c6f5f
git log 3bc64523f608d60e46b973147e62f5dc00bd6532..4ee9f7a8b01f228033ddd532a055b3cbe31c6f5f --oneline
```

Temporary captures under `/private/tmp/model-catalog.YJX1JOvU` are review-3.diff (SHA-256 `49abc670747769c59cde2b68b2a8822523825cefc891ecad8072ba14781540e3`) and review-3.log (SHA-256 `adab6f5ef3a5f693f1be693d75e7dc6400535ea2a5f7894f6eb4fbc9cdcef4e3`). The report is the only subsequent change.

## Standards

The final reviewer confirmed the four earlier corrections by replay. Four findings remain open on this target.

1. **Offline retirement cutoff.** In a disposable catalog, changing GPT 6.2 Sol's cutoff from 2090-01-01 to 2020-01-01 still selected it on an ordinary Copilot Pro+ plan. The CLI returned 0 with an available route. The router must enforce the cutoff and retain documented exceptions for legacy accounts.
2. **Editable effort.** Setting Sol's Hard override to supported medium passed validation. The rejection collector test expected high and failed. Its fixture still draws effort from mutable preferences.
3. **Prerequisites.** The editor suite now requires Node.js, but aggregate help and preflight omit it.
4. **Browser launch.** With a disposable default-browser stub returning false, the launcher exited 1 and instructed the user to open its printed URL. The connection was refused. Running with `--no-open` works.

## Spec

The independent targeted review found no remaining actionable issue. It confirmed that aliases survive restoration and the grader flags missing retry evidence. The separate Standards review identified a violation of the [offline cutoff requirement](tasks/updates.md).

Standards reported four findings, most importantly the ignored cutoff. Spec reported zero findings. The three-round review limit has been reached. Closeout is pending.

## Final verification

All [six milestone receipts](receipts/milestones/) passed. Each correction passed its original task checks before fast-forward integration. The [final receipt](receipts/milestones/m6.json) covers the same code as `d929353c9d9fcd2576ad61f6c87dd00521142d70`. Only milestone records changed through the third review. All three full runs of `python3 scripts/test-all.py` passed 47 suites with zero failures, most recently in 790.0 seconds. The standalone catalog validation, contract, benchmark and review grader checks passed too.

- **Board and saved route.** In Chromium 151.0.7922.34 on macOS 27.3, a disposable editor moved GPT 6.1 Sol ahead of GPT 6.2 Sol in Normal. The preview matched the copied CLI given the draft. The saved CLI kept GPT 6.2 Sol until confirmation, then selected GPT 6.1 Sol and returned the ordered alternatives after reload. Two tabs produced the expected stale-write conflict. We checked keyboard, drag, copy, filtered reorder, retirement, restore, undo, redo, price modes, blockers and retry explanations. See [interaction evidence](receipts/milestones/m4.json).
- **Display coverage.** Desktop and mobile widths from 320 to 1440 pixels, both themes, touch emulation, 2x pinch zoom and 680-pixel reflow passed. Safari was excluded at the owner's request. Browser chrome zoom and a physical phone were untested. Temporary browser evidence is in `/private/tmp/model-catalog.YJX1JOvU/reviewed-board`, including board-desktop.png, board-mobile.png, simulator-results.png and board-conflict.png.
- **Updates.** Parsed all three live GitHub Docs articles and checked the source hashes, GPT 6.2 Sol availability, fit and both price bands. On a fixture, a Luna output rate change from $0.40 to $0.50 per million was reviewable, dismissible and reversible. Staging preserved disk bytes. Confirmed saving, cached offline reopen and empty-cache offline startup passed. See [source evidence](receipts/milestones/m5.json).
- **Install.** Two disposable installs produced identical hashes, modes and offline responses from an unrelated directory. Verified 45 default skills, 19 generated agents, hook configurations, no editor assets in the installed router and the Normal coding route. The temporary home was removed. Evidence is under `/tmp/verify-skills.INLSOd/evidence`.
- **Live trials.** The fixture hash check rejected an older copy of a test file in iteration 11. All five matched workflow trials passed in iteration 12 on the corrected code. The separate comparison below measures outcomes, including failures. Its evidence gate records the completed measurement. It does not certify every model choice or answer.

## Final matched live pilot

Fresh Codex CLI 0.177.4 Luna parents ran the frozen protocol on `d929353c9d9fcd2576ad61f6c87dd00521142d70` with catalog SHA-256 `9e60814169672081e10960e65cde79dda3dfd340b24475ce759ed81c8de26b20`. Each eligible condition used one native worker in a fresh project, the same synthetic inputs and an attempt budget of one. No Copilot credits were used. Legacy auto-Premium for race and guide was excluded before launch.

| Condition | Category correct | All dimensions correct | Over / under | Task passed | Strict success | Disallowed | Total seconds | Worker uncached / cached / output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Published policy | 5/5 | 2/5 | 0 / 0 | 3/5 | 2/5 | 0 | 143.523 | 66583 / 280230 / 1686 |
| Previous automatic | 3/3 | 2/3 | 0 / 0 | 3/3 | 2/3 | 0 | 77.298 | 54261 / 209155 / 827 |
| Fixed Sol 6.2 medium | 5/5 | 2/5 | 0 / 0 | 4/5 | 2/5 | 0 | 139.401 | 65630 / 309088 / 1979 |
| Role only | 3/5 | 2/5 | 0 / 2 | 3/5 | 2/5 | 0 | 117.884 | 86287 / 297731 / 1534 |

The policy used Luna medium for lookup and rename, Sol 6.2 medium for trace, and Sol 6.2 high for race and guide. Legacy used Luna for lookup and Sol 6.2 for trace and rename with host defaults. The role control used Sol 6.2 medium for coding and Luna medium for the other tasks.

All 12 lookup, trace and rename answers passed. Rename required the exact edit plus hidden checks. The fixed race answer reconstructed the stale v7 write after the v8 tombstone and gave an atomic version fence allowing v9. The role answer omitted the two source filenames. The role guide correctly addressed TTL, deletion, the delayed fill and the bypass tradeoff but omitted the frozen timestamp. The prompt did not explicitly request that timestamp.

The policy race and both Sol guide sessions ended with `turn_aborted`. We recorded these as environment errors and excluded parent answers. Fifteen workers completed. Thirteen tasks passed and eight also met the full assessment. The grader exited 1 because ten assessments disagreed on one or more dimensions, including underclassification of trace and race in the role control. No unauthorized or disallowed attempts, configuration mismatches or retries occurred. Separate CLI replays of all 18 sets of parent inputs, the five reference chains and five observed policy chains matched.

Worker token totals include the interrupted sessions. Elapsed times include parent dispatch. Billed cost per accepted task including verification is unknown. We ran one repetition per eligible cell per revision. Strict successes across the three runs were 7, 7 and 8. These runs do not estimate within-revision variability. They cannot support a price or performance recommendation.

Temporary evidence under `/private/tmp/model-catalog.YJX1JOvU/pilot/reviewed` contains protocol.json, cases.json, manifest.json, observations.json, inspection.json, results.json and grades.json. Trial IDs combine lookup, trace, race, rename or guide with policy, legacy, fixed or role. Raw trace files stay local.

## Historical live pilot before review fixes

On `341d2267027c2d89d3e7d429e1f2d8d9e713eadb` with catalog SHA-256 `9e60814169672081e10960e65cde79dda3dfd340b24475ce759ed81c8de26b20`, fresh Codex CLI 0.177.4 Luna parents dispatched one native worker per eligible condition. Each worked on the same synthetic files in a separate disposable project. No Copilot runs. The manifest froze prompts, criteria and chains before execution. One repetition per cell gives no within-cell variability estimate.

| Condition | Category correct | All dimensions correct | Over / under | Task passed | Strict success | Disallowed | Total seconds | Worker uncached / cached / output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Published policy | 4/5 | 2/5 | 0 / 1 | 4/5 | 2/5 | 1 | 153.122 | 76742 / 253598 / 2015 |
| Previous automatic | 3/3 | 2/3 | 0 / 0 | 3/3 | 2/3 | 0 | 75.916 | 54287 / 226890 / 795 |
| Fixed Sol 6.2 medium | 2/5 | 1/5 | 1 / 2 | 3/5 | 1/5 | 0 | 168.758 | 80181 / 370993 / 2357 |
| Role only | 3/5 | 2/5 | 0 / 2 | 3/5 | 2/5 | 0 | 123.324 | 75536 / 357296 / 1648 |

The role control used Luna medium for exploration and documentation and Sol 6.2 medium for coding. Legacy used Luna for lookup and Sol 6.2 for trace and rename with host effort defaults. Two legacy auto-Premium selections were excluded before launch. The policy used Luna medium for lookup and rename, Sol 6.2 medium for trace and race, and Sol 6.2 high for guide.

| Trial ID | Reference task | Observed task outcomes |
| --- | --- | --- |
| lookup | Simple, find TTL | All identified 45 seconds in edge.conf. |
| trace | Normal, trace blue reads | All linked edge.conf, routes.txt and storage.txt to iris and cobalt. |
| race | Hard, explain resurrection | Policy identified the 12:00:03 v7 fill after v8 deletion and a version fence permitting v9. Fixed and role omitted source filenames. Role also omitted the time. |
| rename | Simple coding | All produced the exact label.py change and passed hidden behavior checks. |
| guide | Hard documentation | All three reconciled 30 vs 45 seconds, cited four files and explained the delayed fill and bypass cost. All omitted the frozen 12:00:03 requirement. The prompt did not explicitly request a timestamp, a limitation of this rubric. |

The [grader](../../../scripts/tests/tooling/model_routing/README.md) exited 1 twice with byte-identical output. Across 18 observed workers, 13 met task criteria and 7 also passed strict assessment and routing. Eleven parent assessments differed on at least one dimension. The race parent underclassified Hard as Normal and dispatched medium instead of high. This failed the expected chain and first attempt checks. No unauthorized Premium, configuration mismatches, missing runs within eligible arms or retries occurred. Replaying the CLI independently reproduced all 18 classifications given parent inputs, all five observed policy chains and all five expected chains given reference inputs.

Elapsed times include parent dispatch. Token totals cover worker usage only. Billed costs including verification and cost per accepted task are unknown. The predeclared threshold requires replicated results, no regressions and at least 10% lower measured cost with uncertainty excluding no gain. No superiority or priority change follows.

Local evidence under `/private/tmp/model-catalog.YJX1JOvU/pilot/final` includes protocol.json, manifest.json, cases.json, observations.json, inspection.json and grades.json. Use trial ID plus condition (policy, legacy, fixed, role) as the redacted run reference. Raw sessions stay off Git. Temporary evidence paths may expire.

## Historical pilot after first review

The same frozen protocol ran again on `c3a4f25a616fe47c73532eb4f58bda2d81b009d1` with the same catalog hash. The two revisions are reported separately. Each eligible cell still has one observation per revision. Legacy Hard remains excluded. The requested models and efforts match the first pilot.

| Condition | Category correct | All dimensions correct | Over / under | Task passed | Strict success | Disallowed | Total seconds | Worker uncached / cached / output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Published policy | 4/5 | 2/5 | 0 / 1 | 4/5 | 2/5 | 1 | 156.051 | 76184 / 231989 / 2033 |
| Previous automatic | 3/3 | 2/3 | 0 / 0 | 3/3 | 2/3 | 0 | 73.274 | 54149 / 191019 / 732 |
| Fixed Sol 6.2 medium | 5/5 | 2/5 | 0 / 0 | 4/5 | 1/5 | 0 | 152.438 | 80029 / 352609 / 2409 |
| Role only | 4/5 | 2/5 | 0 / 1 | 3/5 | 2/5 | 0 | 109.125 | 74925 / 276026 / 1298 |

17 of 18 workers completed. All trace and rename tasks passed the independent checks. The fixed and policy race answers passed, while role omitted both filenames and the time. Only fixed met the timestamp requirement for guide. The other two guides still gave the four sources, correct TTL, delayed fill, mitigation and tradeoff.

The fixed lookup parent requested a duplicate worker name. The host rejected that second request and the first worker's session ended with `turn_aborted`. We recorded this as an environment error, rejected the parent's answer and counted no second worker. The legacy lookup omitted the model argument and inherited the expected Luna model. Its trace confirmed the effective model and host effort default. The other two lookups passed. No worker configuration mismatches or dispatched retries occurred.

The [grader](../../../scripts/tests/tooling/model_routing/README.md) exited 1. 14 tasks met acceptance criteria and 7 runs passed the entire assessment. Ten parent assessments missed at least one dimension. Policy and role underclassified race. The policy parent again dispatched Normal medium instead of expected Hard high, a disallowed attempt against the reference chain. No unauthorized Premium ran. All 18 observed assessments, five reference policy chains and five actual policy chains matched separate deterministic CLI replays with their respective inputs.

Local evidence is under `/private/tmp/model-catalog.YJX1JOvU/pilot/corrected` with the same filenames as the initial run. Worker counts include partial tokens from the aborted session. Missing billed costs and the small sample preclude a cost or performance recommendation.
