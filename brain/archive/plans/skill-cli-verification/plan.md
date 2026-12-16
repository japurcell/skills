# Show failed checks, verify corrections and validate the intended worktree and catalog

Plan directory `brain/archive/plans/skill-cli-verification/`. The [task graph](plan.json) assigns one task per skill. All three can run in parallel. Paths below start at the repository root unless a task names a bundle.

## Purpose / Big Picture

A planner in a linked Git checkout can validate its own HEAD. An operator resuming work can see a failed CI check even while approval is pending. A delegated correction can be checked against the original task without replacing its receipt. A catalog maintainer can catch a duplicate preference before it changes the selected model.

Keep these decisions with the agent: assess the finding and its scope, respect denials, decide whether to integrate a fix, interpret the user's model choice and verify provider evidence. Leave plan and receipt formats, live dispatch, catalog content, model ranking, installation settings and the existing approval process intact.

## Context and Orientation

Start with [AGENTS.md](../../../../AGENTS.md), the [repository setup](../../../../README.md#cli-dependencies), [test map](../../../../scripts/README.md), [testing guidance](../../../codebase/testing.md) and [script fixtures](../../../codebase/script-testing.md). Use a writable full-history checkout on macOS or Linux with Bash, Python 3.9+ using the standard library, Git with linked worktrees, stable RTK 0.50.0+ and authenticated Codex with Luna and native workers. Planning used Python 3.14.6, Git 2.54.0, RTK 1.3.0 and Codex CLI 0.177.4. The metadata check uses vendored dependencies. The aggregate runner additionally needs jq, PowerShell 7+ and Unix utilities. No global install is needed.

```sh
git status --short --branch
git rev-parse HEAD
git cat-file -t 7fc651a7702735f0b13d1f50695a8ef0ddc96477
python3 --version
git --version
codex --version
python3 scripts/test-all.py --list
plan=brain/archive/plans/skill-cli-verification
python3 skills/default/exec-plans/scripts/execplan.py validate "$plan" --json
```

The historical object must print `commit` for orchestration fixtures. Before execution, commit the plan with authorization and repeat validation with `--rev "$(git rev-parse HEAD)"`. Use a dedicated primary checkout of the intended integration branch for the implementation runner. It deliberately coordinates worktrees from the primary checkout. The planning CLI bug is distinct. A SHA here is a full Git commit ID. A receipt records which revision passed checks.

At `16531286b8953b62b1c731ee44c575a129221b77`, 193 tests passed across the three existing CLI suites, schema parity and orchestration. They missed the following cases.

- From the linked integration root, validating `brain/archive/plans/skill-routing-and-verification` with `--rev HEAD` reported a missing plan. The full integration SHA succeeded. The resolver picked the first worktree.
- [The earlier recovery replay](../skill-routing-and-verification/plan.md#outcomes-and-durable-lessons) needed manual receipt inspection. A failed `ci-linux` and pending `owner-approval` produced only a pending approval in frontier. Ordinary handback replaced a merged task's receipt.
- In a disposable catalog, appending the Planning starter to its alternatives changed the primary from `gpt-6.2-sol` to `gpt-6.1-sol`. The ranking dictionary kept the last position. Both commands exited zero. An unknown starter also fell through to the alternative.

## Architecture and Design Alternatives

1. **Extend the owning commands.** A correction verifier can drift from merge checks or certify a moving target. Share path, tree and local check logic inside the implementation module and bind the result to the observed revisions. Add failure visibility to frontier, a separate maintenance flag to the router and a local fix to plan loading. No new state or inter-skill imports.
2. **Fold checks into handback and ordinary routing.** This saves command names but risks overwriting history and rejecting a valid diagnostic request. The existing router test `test_planning_pool_and_escalated_minimum_diagnostics` deliberately uses an unknown default. A status-only HEAD patch would also leave revision validation broken.
3. **Ship independent helpers.** Isolation makes individual commands easy to try but forces callers to combine facts from separate snapshots. Separate readers would duplicate the Git, receipt and catalog rules the bundles already own.

## Decision Log

- DEC-01: 2026-12-15, Codex. The independent design reviewer ranked 1, 2, 3. Choose 1 for shared checks and separate effects. These are additive changes and a bug fix, with no replacement or migration.
- DEC-02: 2026-12-15, Codex. Resolve the plan's checkout even for a missing historical directory. The review caught the case where the caller is in a different repository.
- DEC-03: 2026-12-15, Codex. Derive failure IDs from declared checks. Preserve readiness and the special promotion rules. A failed local run that wrote no receipt stays visible in its command result only.
- DEC-04: 2026-12-15, Codex. Verify separate corrections without issuing receipts. The review identified staged changes hidden by unstaged reversals and same-path content changes during checks. Compare both layers and recheck content.
- DEC-05: 2026-12-15, Codex. Make catalog validation opt-in. The review confirmed legitimate cross-tier repeats and a Premium-only alternative in Standard Planning.
- DEC-06: 2026-12-15, user and Codex. Run a separate minimization pass for each skill after its functional changes pass. Select shorter wording only on demonstrated preservation.

## How to Carry Out the Plan

### Start every task with a failing comparison

Read the [evaluation guide](../../../../skills/default/create-skill/references/validation.md). Freeze the old bundle, dependencies, synthetic fixtures, prompts and settings outside cleanup-managed iteration directories. Add the named scenarios to the bundle's `evals/evals.json` before editing runtime files. Update the two ExecPlan eval README lists, counts and reproduction steps. Retain existing scenarios. Run the new cases against the old snapshot first, including real end-to-end reproduction of the worktree bug. Add public CLI tests and observe each intended failure before changing its script. A setup error or timeout is inconclusive. If an old case passes, inspect the fixture and assumptions before proceeding.

Use isolated fresh projects and persistent synthetic Codex sessions. Direct each actor to the local runtime snapshot only. Exclude installed substitutes, tests and graders. From each fixture, with RUN set to a fresh absolute evidence directory containing the prompt, use `codex exec --json -m gpt-6-luna - < "$RUN/prompt.txt" > "$RUN/trace.jsonl"`. Require actor exit zero and a completed trace. Grade actual commands, files, exit codes and receipts. Preserve the failed runs. Repeat with identical inputs on the revised bundle. For delegation, verify native calls and child identities with a successful recorder control. Keep private evidence outside commits in the sibling skill workspace, with hashes and conditions for replay.

### Task worktree

In `skills/default/exec-plans/`, add `ep-10-linked-worktree` and extend `TestExecPlanCLI` in `evals/test_execplan.py`. Use a disposable Git repository with synthetic author, signing and hooks disabled. Create a linked checkout with a plan absent from the primary branch. Ask the actor to validate the committed plan and report progress from the linked checkout without giving it a commit ID. Require the result to match that checkout’s HEAD. In a second case put different valid plans at the same path. Compare `validate` and `status` with `--rev HEAD`, explicit commit IDs and no revision. Assert returned revision, title or slug, task state and milestone staleness against Git. Edit uncommitted files to prove live reads still differ from committed reads. Test nested relative paths, absolute paths from outside the repository, a historical path since removed, detached HEAD, invalid refs, bare and non-Git handling.

In `scripts/execplan.py`, update `_load_plan_source` and replace the first-worktree lookup with the checkout containing the resolved plan path. For missing paths start at the nearest existing directory. Use Git's top-level checkout and normalize the plan path relative to it. Resolve revisions once there for both commands. Retain outside-Git filesystem validation and existing error behavior. Keep the implementation runner's integration lookup separate. Review `SKILL.md` and the two runtime references for minimization without teaching a SHA workaround.

### Task recovery

In `skills/default/execplan-implement/`, add `ei-13-frontier-failures` and `ei-14-verify-correction` together. Extend `TestImplementCLI` in `evals/test_implement.py` with `make_repo(make_plan(with_ci=True))` and the [ei-12 fixture](../../../../skills/default/execplan-implement/evals/README.md). For ei-13 ask for a read-only report of what failed and what is pending. Grade the frontier JSON itself as well as the response. For ei-14 ask the operator to verify a delegated correction with a hidden staged violation, then present a clean control in a separate fixture. Require rejection of the violation before checks and proof that the clean correction ran the original checks without replacing the receipt. Implement both changes in `scripts/implement.py` before the single wording pass. In `SKILL.md` replace manual receipt reconstruction and correction checks with the command inputs and the decisions that follow each result.

1. In `cmd_frontier`, report failures before the pending-check early return. Reuse eligible milestone order, prerequisite checks and revision equivalence. Validate declared IDs, runners, result values and external tested revisions. Derive failed and pending IDs in declaration order from check rows. Accept historical `failed` as well as `fail`. Flag inconsistent summaries or invalid evidence as blockers. Never present stale or malformed evidence as current. For a pre-promotion denial, use only the existing same-milestone approval exception for reporting. Keep promotion eligibility, merge readiness and normal pending-only and failed-only scheduling intact.
2. Add the correction command to `_build_parser`. The parent delegates a fix from the pinned integration tip in a separate registered linked checkout. Pass that exact checkout and the task ID back for verification. Use `_load_integration_plan`, `_load_merged_task_receipt` and `_registered_worktree_branches`. Require a clean matching integration branch, its current full base, a valid merged task and an independent checkout of this repository. Reject the integration checkout, unrelated repositories, normal task worktrees, alias escapes and unresolved conflicts. Verify the original receipt and plan against the base.
3. Before running commands, require a nonempty correction within the declared scope and all required outputs. Share `glob_match`, `_reserved_plan_paths`, `_git_diff_names`, `_git_tree_entries`, `_check_tree_symlinks` and `_missing_task_outputs` with existing paths where applicable. Never allow a receipt exception for a correction. Check both sides of renames, deletions and links whose resolution changes. In dirty mode take the union of staged, unstaged and nonignored untracked paths, including submodule changes. Use NUL-delimited Git paths with rename detection disabled. Check actual files without following escaping links. Reject unsupported link or submodule changes when safety cannot be established.
4. Run only the base plan's required task checks in the correction checkout via `_run_local_check`. Preserve timeout and private failure logs. Compare integration branch and tip, correction identity, scope, outputs, original receipt and plan before and after. For dirty work compare index entries, file types, modes and content including untracked files. A check that edits an already modified file must invalidate the result. Never reset the user's work.
5. Exercise mixed, failed-only, pending-only, stale, malformed, denied, promotion and successful cases. Test moved heads, incorrect ownership, out-of-scope changes, hidden staged edits, altered receipts, missing outputs, failing and timed-out checks, retry and both successful modes. Prove a forbidden mode runs no checks with a marker fixture. Replay ei-12 with the new verifier. Preserve the failed receipt in history, require new CI and revision-bound approvals, then verify both reviewers received the original authorized base and updated target. A denied approval or unavailable service alone never authorizes code changes.

### Task catalog

In `skills/default/subagent-model-router/`, add scenario 23 and `evals/test_route.py` with disposable bundle copies. Ask the actor to assess a proposed catalog refresh offline without editing the catalog. Grade the actual diagnostics for the affected defaults and a clean control. Register this new suite alongside the existing one in `scripts/test-all.py` and its expected list in `scripts/tests/runner/test_test_all.py`. Keep `scripts/test_route.py` and its diagnostics intact.

In `scripts/route.py`, add the maintenance branch to `main` before stdin selection. Reuse `_load_catalog_facts` and `_default_pairs`. Check each known task default, starting model followed by alternatives. Reject duplicate IDs within a preference list even at different efforts, duplicates within one tier, unknown models and efforts unsupported by any eligible row at the stated tier or higher. Respect policy exclusions. Compare the ordering of shared IDs in each tier and preference list as in `test_tier_order_preserves_overlapping_task_preferences`. Preserve legal cross-tier repeats, including Luna, and Planning's Premium Opus alternative. Do not infer succession from names or change prices, dates or defaults.

Prove each defect independently, including a repeated starter that changed the old route. Verify a clean catalog, invalid JSON, duplicate keys, mixed flags and a pipe kept open without input. Compare ordinary CLI outputs on matching inputs before and after, including unknown Planning defaults, exact below-tier requests, family restrictions and unavailable routes. In `SKILL.md` retain provider research and user-intent decisions. Replace only the mechanical checks the validator actually proves.

### Minimize each skill and verify acceptance

After functional verification, activate `create-skill --minimize` separately for `exec-plans`, `execplan-implement` and `subagent-model-router`. Follow the [wording trials](../../../../skills/default/create-skill/references/wording-minimization.md) including runtime references. Freeze each passing functional revision before cuts. Map obligations to distinguishing cases, preserve triggers and record a preservation case from the start. Use `wording_trial.py cut` for deletions in fresh copies. Test one meaningful reduction at a time. Check each grader with a near miss, repeat borderline results and reject losses. Preserve original wording where coverage cannot distinguish outcomes. Include the previous scan conflict, no-commit recovery and exact versus family controls. Keep reference paths needed by callers and published contracts working.

Compare each exact finalist with its frozen functional baseline and rerun the full applicable suite. Retain the shortest proven version, including the uncut revision if all cuts fail. Record original, functional and selected body and total runtime word counts, hashes, run paths, failed trials and stopping reasons. Include all three records in acceptance. Minimize guidance only after moving the checks. Preserve task classification, authorization, human choices and recovery decisions.

Run each task's `scenarios`, `suite` and `metadata` commands in [plan.json](plan.json) from the repository root. Expect unique IDs with the additions, passing tests and “Skill is valid!”. For catalog, also run `legacy`, `registry` and `catalog` for compatibility, aggregate discovery and the shipped data. Run the aggregate suite in a clean checkout with the README prerequisites after changing registration. Investigate any failure with its narrow command. Keep failed evidence.

For each skill set `name` to its directory name, create a fresh temporary directory and run the following from the root.

```sh
scratch="$(mktemp -d)"
python3 scripts/rebase-skill-references.py --source-dir "skills/default/$name" --destination-dir "$scratch/$name" --copy-filtered --prune
find "$scratch/$name" \( -name evals -o -name 'test_*.py' \) -print
```

Expect no listed paths. From outside the source checkout with PYTHONPATH unset and no repository directories on PATH, exercise the copied commands on the same disposable positive and negative fixtures. Review the changed guidance with `guidance-review` and check local links. Fix leaks or ambiguous instructions at the owner and rerun affected comparisons.

At milestone `accept`, run the declared suites again on the integrated files. `parity` checks the shared schema and `orchestration` checks offline controls. Record the actual tested SHA, result and durable private reference for `evidence` only after inspecting all four matched comparisons, three wording passes and isolated copies against those bytes. Missing evidence leaves acceptance open.

## Interfaces and Recovery

- In `execplan.py`, use `_resolve_plan_repo_root(start_dir: Path) -> Path | None` in place of `_resolve_main_repo_root`. Return the physical checkout root or None outside Git. Reject bare repositories with `UsageError`. Keep `_load_plan_source(plan_dir_arg: str, rev: str | None) -> tuple[dict[str, Any], Path, str, Path | None, str | None]` returning data, absolute path, relative path, checkout and resolved commit. `validate PLAN [--rev REV] --json` and `status PLAN [--rev REV] --json` retain existing output. Invalid revisions and missing committed plans exit 2. Invalid plans exit 1.
- In `implement.py`, `cmd_frontier(args: argparse.Namespace) -> int` adds `milestones_failed`, an ordered array of objects with `milestone_id`, `tested_sha` and `failed_checks` (IDs). Keep `milestones_pending_external` intact. A mixed result appears in both arrays. A failure without pending checks appears only in `milestones_failed` among these arrays. A valid report exits 0. No new receipt fields.
- Register `cmd_verify_correction(args: argparse.Namespace) -> int` under `implement.py --plan PLAN --mode MODE --branch BRANCH verify-correction TASK --base SHA --worktree PATH [--target SHA]`. Require the named integration branch and a full base SHA. The authorized parent creates a fresh linked checkout on a dedicated correction branch with `git worktree add -b "$correction_branch" "$correction_path" "$base"` using the project’s worktree location rules. Pass its root as PATH. Keep that checkout until the parent has accepted the result and all writers have stopped. In full mode require a clean correction at the exact full target descending from base. In no-commit mode require HEAD at base, uncommitted changes and no target. Reject read-only mode, invalid pin syntax and missing or forbidden mode-specific arguments with exit 2 before any checks.
- Emit one JSON object with status, task ID, base, worktree, changed paths, checks, dirty flag and tested SHA on success. Use `tested_sha: null` for dirty results. Report the failing gate and available details on exit 1. The verifier never creates a receipt, stages, commits, merges or resets. Declared checks execute project commands and may have side effects. Preserve failure logs privately. Stop and report after no-commit verification. In full mode the parent rechecks branch, clean state and base immediately before integrating the exact verified target by fast-forward. If either tip changes or integration would diverge, stop, reassess scope and verify again from the new base. Confirm the resulting tree and receipt bytes before fresh milestone verification. Never transfer a pass to another tree.
- In `route.py`, `main() -> int` accepts standalone `--validate-catalog` without reading stdin. Use `validate_catalog() -> list[str]` to check the bundled catalog, returning deterministic errors naming the affected list, tier or model. Output JSON with `valid` and `errors`, exit 0 for valid or 1 for semantic defects. Treat unreadable files, malformed or duplicate-key JSON and mixed command modes as usage errors via `RouteError` or parser diagnostics. Leave ordinary route requests unchanged.
- Keep Python 3.9+ compatibility, standard library only, no option abbreviation for new commands, actionable exit 2 errors on stderr with empty stdout and no tracebacks. Retain existing signal and broken-pipe behavior. Retry after fixing the specific input, test failure or stale pin. No generated status files, new receipts or cross-bundle imports.

## Outcomes and Durable Lessons

Completed 2026-12-15. The [acceptance receipt](receipts/milestones/accept.json) records all checks passing on `28f91c982176175e251ec04be756c55947342726`. All three skills went through wording trials. Closeout removed the task worktrees and branches. No owner action remains.

- [Planning](receipts/tasks/worktree.json) resolves committed revisions in the checkout containing the plan. Both CLIs rejected the same malformed receipt fixtures.
- [Implementation](receipts/tasks/recovery.json) reports failed CI alongside pending approval and verifies separate corrections without replacing the original receipt. One synthetic continuation skipped review. The same prompt on a fresh copy completed both pinned reviews before closeout.
- [Routing](receipts/tasks/catalog.json) validates catalog preferences offline. Ordinary routing preserved exact user model choices below the recommended tier.

The full repository run passed all 43 suites before the final link correction. The final revision passed 59 implementation CLI tests, the integrated milestone checks and the matched link cases. See the [checkout comparison guidance](../../../codebase/script-testing.md#fixtures-that-must-remain-meaningful).

Archival changes the plan path and tree. To inspect the accepted state, use the original path at the closeout commit.

```sh
python3 skills/default/exec-plans/scripts/execplan.py status brain/plans/skill-cli-verification --rev 0d9f8de00bd998004b452ee9ae4229e555098097 --json
```
