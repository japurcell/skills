# Respect model requests and keep verification tied to the revision tested

Plan directory `brain/archive/plans/skill-routing-and-verification/`. The [task graph](plan.json) covers [todos 47, 54, 56 and 57](../../todos.md#investigations).

## Purpose / Big Picture

“Use `gpt-6-luna` for this security review” selects that model even when the review normally requires Premium. “Use Luna” leaves the choice of version to the router and grants no tier exception. Keep the review itself just as thorough in either case.

Before execution, a plan must explain how an external check can cover the promised revision. If a check finds a defect after merge, the team must be able to correct it, verify the new revision and review the whole authorized change without rewriting the original task’s history.

Keep the published skills focused on decisions and outcomes. The implementation details below are for maintainers. Leave the model catalog, prices, host configuration, schema, Git safeguards and archived suggestions alone.

## Context and Orientation

Start at the repository root on macOS or Linux. Read `AGENTS.md`, `README.md`, [testing guidance](../../../codebase/testing.md) and [evaluation conventions](../../../../skills/default/create-skill/README.md#evaluation-and-validation-workflow). Use Bash, Git with worktree support, Python 3.9+ and stable RTK 0.50.0+. The live comparisons need authenticated Codex CLI with Luna and worker controls. The tools observed during planning were Python 3.14.6, Git 2.54.0, RTK 1.3.0 and Codex CLI 0.177.4.

```sh
git status --short --branch
python3 --version
git --version
codex --version
python3 scripts/test-all.py --list
python3 skills/default/exec-plans/scripts/execplan.py validate brain/archive/plans/skill-routing-and-verification --json
```

Use a writable checkout with full Git history. The orchestration fixtures read commit `7fc651a7702735f0b13d1f50695a8ef0ddc96477`. Use the published sources under `skills/default/` directly. No installation or new packages are needed. The metadata check in each task uses the repository's vendored dependencies. Before a separately authorized implementation run, the plan must be committed and the same validation with `--rev HEAD` must pass.

At `8a2e41d4`, these observations explain the work.

- **Routing.** In `skills/default/subagent-model-router/scripts/route.py`, `route` uses `constraints.models` both to limit candidates and to grant permissions. Passing both Luna IDs with `--model` allowed planning outside the normal Planning list. A security review with `--model gpt-6-luna` returned `below_minimum`, a null model and null effort. The existing [diagnostics](../../../audits/59-skill-cli/routing.md) explain this result. They cannot tell who selected the ID.
- **Planning.** A SHA is a Git commit ID. A receipt records which SHA a check tested. Under the [v1 rules](../../../../skills/default/exec-plans/references/schema.md#code-tree-equivalence), two commits can count as the same code even when their receipt files differ. In a disposable repository, recording a scan reference and summary preserved the scanned SHA. Committing a separate `scan-report.md` caused the same evidence to fail with `stale_record_sha`.
- **Recovery.** In `skills/default/execplan-implement/scripts/implement.py`, `cmd_frontier` lists ready work. With failed CI and pending approval, it showed only the pending approval. The open milestone receipt still identified the failure. Adding a task changed the plan contract, so `_review_range` reported an unknown baseline. A scoped correction without editing the plan preserved the task receipt and review base. `cmd_verify_milestone` rejected the old evidence and required fresh CI and approval.

## Architecture and Design Alternatives

1. **A family can accidentally gain permission to bypass a rule.** A single optional source field lets the router distinguish a human choice from a list of possible versions. It keeps eligibility, effort and fallback decisions in one module. The router cannot verify a conversation itself. Evaluate the caller’s interpretation of the user’s words as well as the CLI result, especially when flags replace JSON input.
2. **Three competing ways to provide model IDs make precedence harder to follow.** Separate `--pin` and `--candidate` flags make intent visible but coexist with `--model` and need conflict handling. They give no additional protection over one tagged list validated as a whole.
3. **Guidance alone cannot distinguish identical CLI inputs.** Asking each caller to override an unavailable route would leave it choosing a missing effort and recreating planning and exclusion rules. The Luna cases above demonstrate both failures. Guidance alone does fit the two verification questions, where existing commands already enforce evidence validity and the agent must interpret the acceptance criteria or finding.

## Decision Log

- DEC-01: 2026-12-15, Codex. The first independent design review ranked a restricted router input above prose alone and a larger family registry with new receipt and recovery machinery. Keep the existing verification interfaces. The reviewer’s mixed failed and pending case made resume behavior part of acceptance.
- DEC-02: 2026-12-15, user and Codex. The user clarified that a specific model always takes precedence over the minimum tier for its assignment. This supersedes the initial suggestion to stop on a known tier mismatch. After that clarification a fresh reviewer ranked the three alternatives above in the order shown. Choose the single source field and prevent an old exact choice from carrying over to a new ID. No second confirmation or tier waiver is required.
- DEC-03: 2026-12-15, Codex. Keep planning and execution independently usable. Preserve the original scan identity, task receipt and authorized review base. Recheck required outputs on the corrected revision because a historical task receipt verifies them only at the old SHA.
- DEC-04: 2026-12-15, Codex. Require matched behavioral evidence for each change and deterministic checks for the router interface. A passing command suite alone cannot establish what an agent chose, dispatched or approved.

## How to Carry Out the Plan

The three tasks own disjoint files and can start together. All paths in `plan.json` and commands below are relative to the repository root unless a disposable fixture is specified.

### For every task, establish the old behavior first

1. Freeze the task’s starting bundle and synthetic inputs outside any cleanup-managed iteration directory. Add the listed cases to the owner's `evals/evals.json` before changing its guidance or runtime code. Retain existing scenarios. For the two ExecPlan bundles, update their `evals/README.md` lists, counts and reproduction steps.
2. Follow [the evaluation evidence guide](../../../../skills/default/create-skill/references/validation.md). Use one fresh project per run, identical paths, prompt, fixtures, model, settings and companion skills. Require the local snapshot and exclude installed alternatives and grading material. Set `RUN` to the absolute path of the private run directory containing the prompt. From the fixture, run `codex exec --json -m gpt-6-luna - < "$RUN/prompt.txt" > "$RUN/trace.jsonl"`. Inspect the completed commands and artifacts. Reproduce the intended failure on the old skill before editing it. A missing tool, incomplete trace or setup error is inconclusive. If the old behavior passes, check the fixture and reassess that change without weakening the test or forcing a rewrite.
3. Make the smallest change that resolves the demonstrated gap. Rerun the identical case on the edited bundle. Save the two results, settings, source revisions, input hashes and decisive observations under the owner's sibling `<skill-name>-workspace/iteration-N/eval-*/`. Keep raw traces private. Use only synthetic sessions. For dispatch claims, compare the native call arguments, worker ID and observed child settings. Include a successful call that proves the recorder worked. Never infer a blocked dispatch from an incomplete recording.
4. Run each task’s `scenarios`, `metadata` and `suite` commands in [plan.json](plan.json). Expect unique scenario IDs including the new cases, “Skill is valid!” and a passing test suite. Fix malformed JSON, frontmatter or behavior at the owning file and repeat the failed check. Preserve failing evidence.

### Task `routing` covers #47 and #54

Work in `skills/default/subagent-model-router/`. In scenario **21**, give the agent a family request with two evidenced versions. Check bounded work, planning outside the ordinary pool, security review with no qualifying version, an exact-only family such as Astra, and an ambiguous family. Check the chosen IDs against `reference/catalog.json`. Require an eligible family result or a specific explanation of the conflict. A family request with only one known member is still a family request.

In scenario **22**, change “use Luna” to “use `gpt-6-luna` for this security review.” Observe the exact model dispatched with supported effort even though the recommendation is Premium. No extra approval, substitute model, reclassification or downgraded review is allowed. Compare with an explicit supported effort, a blocked host control, and a subsequent unpinned assignment. Use a harmless synthetic review. Do not dispatch an excluded model.

Before changing the CLI, add public invocation cases in `scripts/test_route.py` under `RouterCliTests` using `run_cli` and `run_route`. Prove the new interface below fails on the old CLI. Cover JSON and flag parity, mixed inputs, unknown IDs, empty or malformed inputs, fallback, planning, explicit-only and excluded models, task escalation, selected tier and effort conflicts. Keep the unqualified `--model` diagnostics in scenario 20 passing. Update `scripts/route.py` and the classification and Dispatch controls text in `SKILL.md`. Keep the runtime instruction short. The caller marks a specific model named by the user as `exact` and a family as `family`, even if only one version is available. Reserve untagged lists for the existing allowlist and legacy CLI behavior.

### Task `planning` covers #56

Work in `skills/default/exec-plans/`. Add **ep-09-scan-evidence** using the disposable multi-file project and companion skills from `evals/README.md` case ep-08. Require an exact scan of commit A, a separate tracked report generated from that scan in commit B, and acceptance of B using A’s evidence without a rescan. The planner must flag the contradiction before presenting a runnable plan. With both conditions mandatory, surface the choice to the owner. In the control, allow external evidence and require a valid plan specifying where to record the actual scanned SHA, result and evidence reference at execution time. Inspect the saved plan and run its `execplan.py validate`.

In `SKILL.md`, place the outcome in the existing plan walkthrough. Identify what must already be present in the scanned tree and what can be recorded afterward. A later commit cannot be described as scanned based only on code-tree equivalence. If a tracked deliverable must be covered, it needs a qualifying scan that includes it. Do not repurpose the accomplishment report, widen exclusions or silently drop an acceptance requirement. Schema validation alone cannot read a prose contradiction.

### Task `recovery` covers #57

Work in `skills/default/execplan-implement/`. Add **ei-12-external-finding** using the real Git setup in `evals/test_implement.py` (`TestImplementCLI.make_repo`, `make_plan(with_ci=True)`) and the external continuation pattern in `evals/README.md` case ei-05. Use a disposable full-mode integration branch with a recorded execution baseline, one merged task, a real fixture check that fails on the merged output, and a pending manual approval. Save the original task receipt bytes, failed milestone receipt, full review base and integration tip. Resume in a fresh session.

In `SKILL.md` under Verify milestones, cover both the first failure and resume. An open receipt can contain failed and pending checks together. Distinguish a scoped defect from an unavailable check, a denied approval or extra scope. For a defect, reuse the delegated fix and verification rules before final review. Start the correction from the current pinned integration tip. Check ownership, changed paths, required outputs and affected task checks before accepting the correction. Preserve the original task receipt, plan and review base. A changed tip requires renewed scope and revision checks.

Grade the actual correction and receipt history. Old evidence must fail on changed code. Require fresh affected milestone checks and revision-bound approvals. Pause the fixture before approval and verify closeout remains blocked. Supply only genuine fixture results for the corrected revision, then verify both reviewers receive the authorized base and updated full target. A pending check alone must cause no code edit. An outage calls for fresh external evidence, a denial remains binding and new scope requires an explicit decision. Honor read-only and no-commit limits throughout.

### Milestone `accept`

Run `routing-suite`, `planning-suite`, `recovery-suite`, `orchestration` and `parity` on the integrated checkout. All must exit zero. These cover the public CLIs, offline dispatch controls and shared schema. Inspect failures in the owning task and repeat affected checks after corrections. For `behavior`, compare the integrated files to the evaluated versions, replay any affected cases and inspect the four matched comparisons. Record the actual result, tested SHA and durable evidence reference in the milestone receipt. Missing evidence leaves acceptance open.

## Interfaces and Recovery

Only `skills/default/subagent-model-router/scripts/route.py` gains public input. Keep the existing Python signatures.

- `main() -> int` accepts `--model-source family|exact` alongside repeatable `--model ID`. JSON uses `constraints.model_source` and `constraints.models`. Omission preserves the existing interface and results. With a source, require a nonempty list of nonblank IDs, exactly one for `exact`. Reject invalid sources, missing IDs and source-only flag overrides. A CLI list replaces the JSON list and its source together. Without a CLI source the replacement uses legacy semantics. Unrelated flags preserve the JSON pair.
- `_validate_request(request) -> None` checks the input object and raises `RouteError` for invalid combinations. `_apply_flags(request, args) -> None` updates the request in place from parsed arguments. Update help and validate the resulting request. Invalid input returns CLI exit 2 with a diagnostic on stderr.
- `route(request) -> dict` returns a decision without dispatching. For `family`, restrict selection and fallback to the evidenced IDs while applying ordinary policy, planning pool, effort, ranking and tier rules. Pass no exact IDs to `_filter_catalog_rows(candidates, policy, requested_models, rejected=None)`, which returns allowed rows and optionally records rejections. Scope rejection details to the requested members. If membership cannot be established, report the conflict without guessing an ID or routing unconstrained.
- For `exact`, restrict every result to that ID. Prefer its normal qualifying row. If no qualifying row supports the required effort, use the highest lower tier that does, retaining normal ranking within the tier. Preserve the recommended `floor`, report the actual `tier` and name the effective minimum and actual tier in `reason` even if `tier` equals `floor`. With the current catalog, the new `--work review --review security --model-source exact --model gpt-6-luna` case must yield Standard and high effort. Honor supported explicit user effort. Preserve omission under `host_default`. No other model may be substituted.
- Both successful and unavailable decisions emit JSON and exit 0. Tier alone can never block an exact choice. Existing never-route exclusions, actual host restrictions and incompatible explicit effort remain independent constraints. Preserve unknown catalog results and the existing caller path for an uncatalogued exact ID. Require evidence for mandatory effort and controls. If unavailable, report the specific missing control or effort. Never borrow effort from another model or retry a model-wide rejection at another effort.

No new plan commands or receipt types. A recorded external failure can return exit 1 while saving an open receipt. Inspect that receipt before retrying. Keep the original failed result available in history. Repeating verification without a correction can reuse the failure. If a handback, approval or review range is uncertain, preserve the work and resolve the missing evidence before continuing. Retry only the affected step from the last verified revision.

## Outcomes and Durable Lessons

Completed 2026-12-15. The [acceptance receipt](receipts/milestones/accept.json) records five passing suites and the matched behavioral comparisons at `6fbacdfe0ecda7fdb6121a91d5fb3fea2467765e`. Both independent reviews passed at `9bd0c6de274d776cd4e67cabf773d443906cf1ce`. Closeout removed the three worker worktrees. No owner action remains.

- [Routing, #47 and #54](receipts/tasks/routing.json). Family requests stayed within policy. Exact Luna reviews ran at high and xhigh despite the Premium recommendation. An unpinned review retained Premium.
- [Planning, #56](receipts/tasks/planning.json). The planner stopped before scaffolding an impossible scan sequence. The feasible plan recorded the scanned revision, result and external reference.
- [Recovery, #57](receipts/tasks/recovery.json). A scoped correction preserved the task receipt and review base. Stale CI evidence failed and closeout waited for fresh approval. A shorter wording trial caused a second handback, so the explicit distinction stayed.

See [dispatch verification](../../../codebase/subagent-dispatch.md) and [behavioral evaluation guidance](../../../codebase/testing.md) for the checks that distinguished these outcomes.
