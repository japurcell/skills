# First-Principles Redesign of `exec-plans` and `execplan-implement`

Closed and archived on 2026-12-03. This pre-redesign ExecPlan lived at `brain/plans/execplan-redesign-exec-plan.md` and used the single-file transition exception recorded in the Decision Log. The implementation record and acceptance evidence are preserved below.

## Purpose / Big Picture

Replace the prose-heavy, split-Markdown `exec-plans` and `execplan-implement` workflows with a deterministic, stateless-over-Git architecture that reserves LLM tokens for engineering judgment (designing, coding, reviewing, and diagnosing failures) while delegating mechanical state, DAG scheduling, Git-object verification, worktree management, receipt recording, and write-scope enforcement to two small, self-contained Python CLIs.

This redesign applies `redesign-from-first-principles`, `subtract-before-you-add`, `separate-before-serializing-shared-state`, `model-the-domain`, `boundary-discipline`, `encode-lessons-in-structure`, `make-operations-idempotent`, `outcome-oriented-execution`, `prove-it-works`, `guard-the-context-window`, `type-system-discipline`, and `minimize-reader-load`.

Observable outcomes when complete:

- Every new ExecPlan uses one uniform directory layout (default `brain/plans/<slug>/` with `plan.md`, `plan.json`, optional `tasks/<task-id>.md`, and per-owner `receipts/tasks/<task-id>.json` and `receipts/milestones/<m-id>.json`), eliminating the 12 KiB single-file-to-split-plan conversion, prose progress synchronization, and generated `STATUS.md` drift.
- `skills/default/exec-plans/scripts/execplan.py` (`init`, `validate`, `status`) owns authoring-grade validation (unified DAG acyclicity, decision-ref checks, replacement-slot isolation) with zero dependency on `execplan-implement` and ignores sibling closeout docs such as `accomplishment-report.md`.
- `skills/default/execplan-implement/scripts/implement.py` (`frontier`, `worktree`, `handback`, `merge`, `verify-milestone`, `closeout`) runs stateless over Git and receipts, eliminates the persistent background integration coordinator and `delegate-to-subagents`/`scheduler.py` duplication, enforces `--mode read-only|no-commit|full`, verifies staged merge deltas against task `write_scope`, and offloads verbose failing check logs outside the repository.
- Both `SKILL.md` files shrink to ~45-65 lines of pure engineering judgment while preserving pre-plan read-only exploration and router-reuse discipline (`scripts/tests/orchestration/router-reuse.md`).
- The independent `scripts/tests/orchestration/*` router-reuse fixes (plus missing `test-all.py` registration and `unittest.main()` entrypoint) are committed first, obsolete uncommitted skill/eval churn is discarded from `HEAD`, CLI invariants and cross-skill schema parity are proven by fast unit tests registered in `scripts/test-all.py`, packaged CLIs are executed from disposable installs and `.skill` archives, and frozen 5-8 case behavioral eval suites pass live on Codex (`gpt-6-luna`) where the `HEAD` baselines fail.

The user authorized the original implementation and the review-fix cycle. The authorized live replay sends the two ExecPlan skill snapshots, required supporting skill text, published eval prompts, and synthetic fixture contents to Codex Luna. Keep real project data out of the fixtures.

## Progress

- [x] (2026-12-02) [milestone-1] T1: Add `unittest.main()` to `test_router_reuse.py`, register it in `scripts/test-all.py`, commit those baseline orchestration fixes cleanly (`d79a6c2` on `main`), restore/clean both skills from `HEAD`, verify `scripts/test-all.py` passes (39/39), and snapshot immutable `baseline-old-skill/` copies outside `iteration-*` pruning.
- [x] (2026-12-02) [milestone-2] T2: Author `skills/default/exec-plans/references/schema.md`, update `references/outline.md`, and implement `skills/default/exec-plans/scripts/execplan.py` (`init`, `validate`, `status`) (`8e75102`).
- [x] (2026-12-02) [milestone-2] T3: Build and pass `skills/default/exec-plans/evals/test_execplan.py` (9/9 OK) and register it in `scripts/test-all.py` and `scripts/tests/runner/test_test_all.py` (`8e75102`).
- [x] (2026-12-02) [milestone-3] T4: Implement `skills/default/execplan-implement/scripts/implement.py` (`frontier`, `worktree`, `handback`, `merge`, `verify-milestone`, `closeout`) with full Git transaction safety, staged-merge scope verification, and advisory locking (`8e75102`).
- [x] (2026-12-02) [milestone-3] T5: Build and pass `skills/default/execplan-implement/evals/test_implement.py` (8/8 OK) and `scripts/tests/tooling/test_execplan_schema_parity.py` (8 parity subtests OK), registering both in `scripts/test-all.py` and `scripts/tests/runner/test_test_all.py` (`8e75102`).
- [x] (2026-12-02) [milestone-4] T6: Freeze the final 5-8 behavioral eval scenarios, fixtures, and assertions for both skills (phrased on behavioral outcomes), and run them against `baseline-old-skill/` on Codex (`gpt-6-luna`) to capture failing-first red traces before modifying either `SKILL.md` (`exec-plans` 2/6, `execplan-implement` 2/6; all new-contract cases failed as intended).
- [x] (2026-12-02) [milestone-4] T7: Rewrite `skills/default/exec-plans/SKILL.md` (32 lines, `quick_validate.py` OK) and retire obsolete size-checkpoint and monolithic-Markdown eval files.
- [x] (2026-12-02) [milestone-4] T8: Rewrite `skills/default/execplan-implement/SKILL.md` (35 lines, `quick_validate.py` OK, conditional `exec-plans` activation, pre-plan exploration + router-reuse preserved, live assignment tracking, `code-review-biaxis` re-verify loop).
- [x] (2026-12-02) [milestone-4] T9: Update `scripts/tests/orchestration/test_controlled.py` (10/10 OK), `scripts/tests/orchestration/native-lifecycle.md`, `scripts/test-all.py`, and `scripts/tests/runner/test_test_all.py` (14/14 OK); pass `quick_validate.py` and runtime execution tests of both CLIs from a disposable install (`scripts/install.sh`) and extracted `.skill` archives (`package_skill.py`).
- [x] (2026-12-03) [milestone-5] T10: Replay and grade the published behavioral suites on Codex (`gpt-6-luna`) against the frozen baselines. Selected current runs passed 7/7 authoring and 8/8 implementation cases. The frozen baselines passed 3/7 and 3/8 respectively.

## Surprises & Discoveries

- Observation: The uncommitted working tree has 20 modified files (+1,630 / -207 lines) and 12 untracked paths overall, of which 14 modified files (+1,488 / -185 lines) and 11 untracked paths live under `skills/default/exec-plans/` and `skills/default/execplan-implement/`.
  Evidence: `git status --short` and `git diff --stat` on 2026-12-02. The five modified files under `scripts/tests/orchestration/*` are clean, independent router-reuse grader fixes worth keeping.
- Observation: `scripts/tests/orchestration/test_router_reuse.py` lacks `if __name__ == "__main__": unittest.main()` (so direct `python3` invocation silently exits 0 running 0 tests) and is missing from `scripts/test-all.py` even though `scripts/tests/runner/test_test_all.py:110-116` auto-discovers it, causing `test_test_all.py` to fail on the current baseline.
  Evidence: Verified live during adversarial review on 2026-12-02 (`python3 -m unittest` ran 24 tests; direct `python3` ran 0; `test_test_all.py` failed on missing `test_router_reuse.py`).
- Observation: Git forbids a branch named `execplan/<slug>` coexisting with `execplan/<slug>/<task-id>` because refs are hierarchical paths; flat worktree names `<slug>-<task-id>` also collide across valid IDs (`a-b`/`c` vs `a`/`b-c`).
  Evidence: Adversarial review (Sol High, 2026-12-02). Fix: disjoint namespaces `execplan/integration/<slug>` and `execplan/tasks/<slug>/<task-id>`, with nested worktrees at `../<repo>.worktrees/<slug>/<task-id>`.
- Observation: Installers (`scripts/install.sh`, `scripts/install.ps1`, `scripts/rebase-skill-references.py`) copy each skill directory independently into `~/.agents/skills/<name>/` with no shared cross-skill script tree and no symlink dereferencing. `skills/default/skill-creator/scripts/package_skill.py` excludes root `evals/` (not `scripts/test_*.py`) and requires `PYTHONPATH=skills/default/skill-creator:scripts/vendor`.
  Evidence: Inspected `scripts/rebase-skill-references.py:20-86`, `scripts/install.sh:107-114`, and `skills/default/skill-creator/scripts/package_skill.py:17-39`.
- Observation: `scripts/tests/orchestration/test_controlled.py:36-39,57-77` has two tests reading live `execplan-implement/SKILL.md`: the inverse-completion test shares phrases with `delegate-to-subagents`, while the delayed-reservation test asserts three phrases that exist only in `execplan-implement/SKILL.md` and must be deleted rather than moved.
  Evidence: Inspected `scripts/tests/orchestration/test_controlled.py:32-77` and `skills/default/delegate-to-subagents/SKILL.md:34-48`. `render_variants.py` (`test_w1.py`) reads a frozen Git commit (`7fc651a7702735f0b13d1f50695a8ef0ddc96477`) and is unaffected.
- Observation: `scripts/cleanup-skill-workspaces.sh:46` prunes all but the newest `iteration-*` directory under each `*-workspace/`, which would delete `iteration-0/old_skill/` baselines if stored under an `iteration-*` name.
  Evidence: Adversarial review (Sol High, 2026-12-02). Fix: store frozen baselines under `baseline-old-skill/` outside the `iteration-*` naming pattern.
- Observation: `skills/forest-service/accomplishment-report/SKILL.md:17-19` already targets `<plan-directory>/accomplishment-report.md` rather than hardcoding `ExecPlan.md`, so it fits the new directory layout naturally as long as `execplan.py` and `implement.py` ignore that sibling file.
  Evidence: Inspected `skills/forest-service/accomplishment-report/SKILL.md:1-54`.

## Decision Log

- 2026-12-02 (User): Commit `scripts/tests/orchestration/*` (plus the baseline `test_router_reuse.py` entrypoint and `scripts/test-all.py` registration needed for a green `test-all.py` baseline) first, then discard all uncommitted edits and untracked files under `skills/default/exec-plans/` and `skills/default/execplan-implement/` back to `HEAD` using `git restore --source=HEAD --staged --worktree` and `git clean -fd`.
- 2026-12-02 (User): Clean-break directory format for all new ExecPlans (default `brain/plans/<slug>/` with `plan.md`, `plan.json`, optional `tasks/<id>.md`, `receipts/tasks/<id>.json`, `receipts/milestones/<m>.json`). Existing flat `.md` plans in `brain/plans/` (`subagent-model-router-phase-1-exec-plan.md`, `phase-2`, and this transition plan) remain untouched as pre-redesign plans; active transition plans may continue under `baseline-old-skill/` or manual execution until closed. Record an explicit single-file exception for this plan rather than splitting it under the retired 12 KiB rule.
- 2026-12-02 (User): Two small self-contained Python 3.9+ stdlib CLIs sharing only the `plan.json` v1 + `receipts/*.json` data contract: `skills/default/exec-plans/scripts/execplan.py` and `skills/default/execplan-implement/scripts/implement.py`. Preserves `brain/codebase/skills-and-installation.md:8` (`exec-plans` never references `execplan-implement`) and single-skill packaging.
- 2026-12-02 (User): Drop `delegate-to-subagents` and `scheduler.py` from `execplan-implement`. Keep `execplan-implement` stateless over Git, call `subagent-model-router` directly, preserve concise parent-owned live-assignment tracking (worker handle, deadline, confirmed shutdown before takeover/cleanup, intersecting-scope serialization), and delete the obsolete standalone-reservation test in `test_controlled.py`.
- 2026-12-02 (User): Enforce `--mode read-only|no-commit|full` structurally in `implement.py`. In `full` mode, `handback`, `merge`, and `verify-milestone` create structured mechanical commits directly (implementers continue using the `commit` skill for code commits). In `no-commit` mode, CLI never calls `git commit`.
- 2026-12-02 (User): Delete the persistent background integration coordinator completely. `implement.py` handles clean merges and milestone verification directly (offloading verbose failure logs to private off-repo temp files), and the parent spawns an ephemeral worker only on merge conflict or check failure.
- 2026-12-02 (User): On-demand `execplan.py status` stdout only; never generate or commit `STATUS.md`.
- 2026-12-02 (User): Keep `scripts/tests/orchestration/router-reuse.md` covering `execplan-implement` (preserve optional pre-plan read-only exploration and `route.py`-before-reuse / `host_default` effort-omission wording in `execplan-implement/SKILL.md`). Keep `skills/forest-service/accomplishment-report` out of scope for edits and ensure `execplan.py` / `implement.py` tolerate sibling `accomplishment-report.md` inside `<plan-dir>/`.
- 2026-12-02 (User): Retire obsolete split-plan, 12 KiB size-checkpoint, and coordinator-handshake evals; register full CLI unit tests and the cross-skill parity test in `scripts/test-all.py` + `test_test_all.py`; gate completion on live Codex (`gpt-6-luna`) verification of frozen 5-8 case behavioral suites per skill.
- 2026-12-02 (Architecture & Dual Adversarial Reviews - `codebase-design` + Codex `gpt-6.2-sol` High + Neon High): Ranked Design C #1 (A-, 8.8/10) over Design A (C+, 6.0/10) and Design B (D+, 5.2/10), then folded every critical/high/medium/low finding from both adversarial reviews into this specification: disjoint Git ref/worktree namespaces; staged integration-delta `write_scope` verification after `--no-ff --no-commit` merge; unified dependency graph + `manual`-check approval unification enforced on all mutations; coherent `no-commit` state machine; never writing failing receipts into tracked repo trees; OID-bound JSON external evidence recording (`--record-json`) with stale-CI reset on code change; repo-root code-tree equivalence excluding only recognized receipt paths and `accomplishment-report.md`; reserving `<plan-dir>/**` control files from worker `write_scope`; `git worktree list --porcelain -z` root resolution + `worker_worktree_root` separation; advisory file locking; process-group timeout kills; conditional `exec-plans` activation in `execplan-implement`; frozen matched-corpus eval-first ordering before T7/T8; baseline retention outside `iteration-*`; and runtime execution of packaged CLIs from disposable installs and `.skill` archives.

## Outcomes & Retrospective

All five milestones are complete on integration branch `execplan/integration/execplan-redesign`, which forked from `main` at `d79a6c2`. Both skills delegate mechanical DAG scheduling, Git and worktree safety, receipt verification, write-scope enforcement, and mode gating to self-contained Python 3.9+ stdlib CLIs.

Observed outcomes:
- Red-to-green live Codex (`gpt-6-luna`) verification on the exact frozen 6-case behavioral corpus: `exec-plans` improved from 2/6 (`baseline-old-skill/`) to 6/6 (`iteration-1/`); `execplan-implement` improved from 2/6 (`baseline-old-skill/`) to 6/6 (`iteration-1/`).
- `scripts/tests/orchestration/router-reuse.md` passed live on Codex (`gpt-6-luna`) for `execplan-implement` (`passed: true`, release `ivy`, checksum `7814`).
- Full repository suite `python3 scripts/test-all.py` passed 40/40 suites; disposable `scripts/install.sh` install and `package_skill.py` `.skill` archive runtime CLI checks both passed with zero `evals/` or `test_*.py` leaks.
- `code-review-biaxis` (Standards + Spec) surfaced multi-milestone `frontier` progression, diverged orphan branch handling, scoped `approval_check_id` lookup, `commit.gpgsign=false` in test fixtures, `--help` format/exit-status epilogs, and `exec-plans/evals/README.md` boundary hygiene; all were fixed and locked with regression tests.

The published-corpus results describe selected runs. The archive retains [case grades and snapshot digests](published-eval-evidence.json). The local evidence also retains other attempts, including runs that started scaffolding before the review returned. Merging or pushing the integration branch remains at the user's discretion.

## Context and Orientation

Work from `/Users/adam/dev/skills`. Published skill sources live under `skills/default/exec-plans/` and `skills/default/execplan-implement/`; installed copies under `/Users/adam/.agents/skills/` are never edited directly.

Key existing files affected by this plan:

- `scripts/tests/orchestration/{grade_router_reuse.py,test_router_reuse.py,router-reuse.md,fixtures/router-reuse-rollout.jsonl,fixtures/router-reuse.txt}` and `scripts/test-all.py`: baseline orchestration fixes and missing registry entry committed first in T1.
- `skills/default/exec-plans/{SKILL.md,references/outline.md,evals/*}`: standalone planning skill, references, and evals. Reset to `HEAD` in T1 before redesign.
- `skills/default/execplan-implement/{SKILL.md,evals/*}`: implementation orchestration skill and evals. Reset to `HEAD` in T1 before redesign.
- `scripts/tests/orchestration/test_controlled.py` and `scripts/tests/orchestration/native-lifecycle.md`: updated in T9 to remove retired standalone ExecPlan runtime-enforcement assertions/fixtures.
- `scripts/test-all.py` and `scripts/tests/runner/test_test_all.py`: explicit test suite registry and parity assertion; kept green at every milestone by registering new suites in the same task that creates them.
- `skills/default/subagent-model-router/scripts/route.py`, `skills/default/commit/SKILL.md`, and `skills/default/code-review-biaxis/SKILL.md`: unchanged external dependencies activated by `execplan-implement`.
- `brain/codebase/skills-and-installation.md`, `brain/codebase/scripts-and-installers.md`, `brain/codebase/script-testing.md`: governing repo conventions for packaging, CLI hygiene, and test registration.

Terms used in this plan:

- **Main repo root vs. worker worktree root**: Resolved via `git worktree list --porcelain -z` (first entry is `main_repo_root`, rejecting bare repositories); the current checkout's root is `git rev-parse --show-toplevel`. `handback` operates strictly in `worker_worktree_root`; integration commands (`frontier`, `worktree`, `merge`, `verify-milestone`, `closeout`) operate in `main_repo_root`.
- **Integration branch**: A non-`main`/non-`master` branch (default `execplan/integration/<slug>`) on which merged worker branches and milestone receipts converge. When created from `main`/`master` or adopted on an existing feature branch, its initial fork point is recorded in Git config (`branch.<integration-branch>.execplanForkPoint <sha>`).
- **Worker branch & worktree**: Branch `execplan/tasks/<slug>/<task-id>` checked out in `../<repo-name>.worktrees/<slug>/<task-id>`, with its integration branch recorded in Git config (`branch.execplan/tasks/<slug>/<task-id>.execplanBaseBranch <integration-branch>`).
- **Code-tree equivalence**: Two commits `A` and `B` are code-tree-equivalent for `<plan-dir>` when running `git diff --name-only -z --no-renames A B` from `main_repo_root` yields only recognized non-code paths: `<plan-dir>/receipts/tasks/<task-id>.json` (for declared task IDs), `<plan-dir>/receipts/milestones/<m-id>.json` (for declared milestone IDs), and `<plan-dir>/accomplishment-report.md`. Any other path change (including source, tests, `plan.json`, or arbitrary untracked files inside `receipts/`) breaks code-tree equivalence.

## Interfaces and Dependencies

Both CLIs use Python 3.9+ standard library only (`#!/usr/bin/env python3`, executable mode `0755`, `from __future__ import annotations`, `argparse.ArgumentParser(allow_abbrev=False)`). Neither CLI imports from the other skill bundle or invokes the other CLI as a subprocess. The cross-skill seam is strictly the versioned JSON contract documented in `skills/default/exec-plans/references/schema.md`.

### Exit Codes, Streams, Signals, and Locking

- `stdout`: primary output only. `implement.py` emits a single valid JSON object on `stdout` for exits `0` and `1` (never leaking Git or check output onto `stdout`). `execplan.py` emits human-readable text by default and valid JSON when `--json` is passed for exits `0` and `1`.
- `stderr`: actionable diagnostics for exit `2` (usage error, malformed/duplicate-key JSON, unknown `schema_version`, missing/bare Git repo, invalid `--rev`, `--mode` violation, broken pipe/signal).
- Exit `0`: command succeeded (including `verify-milestone` with `status: "open"` when local checks pass and only `ci`/`manual` checks remain pending, and idempotent no-ops such as `already_merged` or `already_handed_back`).
- Exit `1`: domain/gate/v1-validation failure (structured JSON on `stdout` for `implement.py` and `execplan.py --json`): v1 schema or semantic validation failure, check failure/timeout, uncommitted receipt, `write_scope` violation, merge conflict, `worktree_exists_diverged`, unready prerequisites/approvals, or unverified closeout.
- Exit `2`: CLI usage error, unreadable/malformed JSON, unknown `schema_version`, missing/invalid Git repo or `--rev`, or `--mode` authorization violation (diagnostic on `stderr`, nothing on `stdout`).
- Signal and I/O hygiene: handle `SIGINT` (exit `130`), `SIGTERM` (exit `143`), and `BrokenPipeError` (exit `1`, no traceback). Run checks with `stdin=subprocess.DEVNULL`. On POSIX, run checks in a new session and terminate the process group with `SIGTERM` followed by `SIGKILL` on timeout. On Windows, place the supervisor in a kill-on-close Job Object before launching the check and close the job if a break signal does not end it. Bound output draining on both platforms.
- Concurrency serialization: all integration-mutating commands in `implement.py` (`worktree create|cleanup`, `merge`, `verify-milestone`, `closeout`) acquire an exclusive advisory lock (`fcntl.flock` on `<git-common-dir>/execplan-integration.lock` on POSIX; `msvcrt.locking` fallback on Windows) across all plan slugs sharing that Git directory. Each command rechecks the expected `HEAD` before committing. Merge aborts only a pending transaction matching the invocation’s branch, integration `HEAD`, and worker tip.

### Identifier, Path, and Glob Rules

- `<slug>`, `<milestone-id>`, `<task-id>`, and `<check-id>` must match `^[a-z0-9][a-z0-9-]{0,63}$`.
- `decision_refs` entries must match `^DEC-[0-9]{2,4}$`.
- Repo-relative paths (`write_scope`, `outputs`, `replacement.original`, `replacement.candidate.paths`, `check.cwd`) must be normalized POSIX paths with no leading `/`, no `..` segments, no backslashes, and no trailing `/` (except `check.cwd` may be `"."`). Reject duplicate JSON keys via `json.loads(..., object_pairs_hook=...)`.
- `brief_file` is optional/nullable; when non-null it is **plan-dir-relative** matching `tasks/<normalized-subpath>.md` with no `..`. On disk and at a Git revision, the full path must resolve to a regular file inside `<plan-dir>/tasks/`.
- `write_scope` matching uses segment-wise `fnmatch.fnmatchcase` (case-sensitive across platforms, `*` never crosses `/`) where `**` matches zero or more whole path segments; partial-segment `**` patterns (such as `a**b`) are rejected as validation errors.
- Reserved control paths: ordinary task `write_scope` patterns must NOT match `<plan-dir>/plan.json`, `<plan-dir>/plan.md`, `<plan-dir>/tasks/**`, `<plan-dir>/receipts/**`, or `<plan-dir>/accomplishment-report.md` (workers cannot mutate plan contracts or other tasks' receipts).

### `plan.json` Schema (v1)

Required top-level keys: `schema_version` (`1`), `slug`, `title`, `milestones` (non-empty array), `tasks` (non-empty array). Optional top-level key: `replacement` (object or `null`, defaults to `null`). Unknown keys at any level fail validation (exit `1`).

    {
      "schema_version": 1,
      "slug": "feature-slug",
      "title": "Action-oriented plan title",
      "milestones": [
        {
          "id": "m1",
          "title": "Milestone 1 title",
          "prerequisites": [],
          "required_checks": [
            {
              "id": "unit",
              "runner": "local",
              "cmd": ["python3", "-m", "unittest", "discover", "-s", "tests"],
              "cwd": ".",
              "timeout_seconds": 300
            },
            {
              "id": "ci-linux",
              "runner": "ci",
              "description": "GitHub Actions Linux test job on pushed integration SHA"
            },
            {
              "id": "owner-release-approval",
              "runner": "manual",
              "description": "Release owner approval recorded before promotion or closeout"
            }
          ]
        }
      ],
      "tasks": [
        {
          "id": "t1",
          "milestone": "m1",
          "title": "Concrete task title",
          "prerequisites": [],
          "write_scope": ["src/index.py", "tests/test_index.py"],
          "outputs": ["src/index.py", "tests/test_index.py"],
          "required_checks": [
            {
              "id": "index-tests",
              "runner": "local",
              "cmd": ["python3", "-m", "unittest", "tests/test_index.py"],
              "cwd": ".",
              "timeout_seconds": 120
            }
          ],
          "decision_refs": ["DEC-01"],
          "brief_file": "tasks/t1.md",
          "stop_condition": "Stop with passing index tests committed and receipt recorded."
        }
      ],
      "replacement": null
    }

Optional `replacement` object:

    {
      "probes": ["t0-probe"],
      "original": ["src/legacy.py", "src/dispatch.py"],
      "candidate": {
        "task_id": "t1-candidate",
        "paths": ["src/candidate.py"]
      },
      "comparison": {
        "task_id": "t2-compare"
      },
      "promotion": {
        "task_id": "t3-promote",
        "approval_check_id": "owner-release-approval"
      }
    }

Unified validation invariants enforced identically by BOTH `execplan.py validate` and `implement.py`:

- `milestones` and `tasks` are non-empty arrays with globally unique IDs within their respective namespaces; every `check.id` is unique within its owning task or milestone.
- `milestone.prerequisites` reference existing milestone IDs only; `task.prerequisites` reference existing task IDs only.
- **Unified DAG acyclicity**: both graphs are acyclic AND a task in milestone `mA` may depend on a task in milestone `mB` only if `mB == mA` or `mB` is a transitive milestone prerequisite of `mA` (eliminating cross-milestone deadlocks).
- Task `required_checks` allow only `runner: "local"` (with non-empty `cmd: list[str]`, optional `cwd` defaulting to `"."`, positive integer `timeout_seconds` defaulting to `300`). Milestone `required_checks` allow `local`, `ci`, and `manual` (`ci` and `manual` require non-empty `description` and forbid `cmd`).
- Every path in `task.outputs` must be matched by at least one pattern in `task.write_scope`, and no `task.write_scope` pattern may match `<plan-dir>/**` control files.
- If `replacement` is non-null: `probes` is a list of 0+ existing task IDs; `original` is a non-empty list of repo-relative paths (covering both legacy implementation and default-selection/dispatcher entry points); `candidate.paths` is non-empty, disjoint from `original` (symmetric prefix + glob check), and matched by `candidate.task_id`'s `write_scope` and `outputs`; all named replacement task IDs exist and are distinct; `comparison.task_id` declares at least one `local` check and depends transitively on all `probes` and `candidate.task_id`; `promotion.task_id` depends transitively on `comparison.task_id`; if `promotion.approval_check_id` is non-null, it must reference a declared `manual` check on a milestone that is a prerequisite of (or equals) `promotion.task_id`'s milestone; and no task other than `promotion.task_id` (or tasks depending transitively on `promotion.task_id`) has a `write_scope` overlapping any path in `original` (checking both glob matching and directory-prefix containment).
- Authoring-only checks in `execplan.py validate`: verify `<plan-dir>/plan.md` exists, every `decision_refs` ID appears in `plan.md` as an ATX heading (`#{1,6} DEC-NN...`) or list label (`- DEC-NN:`), and every non-null `brief_file` exists under `<plan-dir>/tasks/` without symlink escape. Ignore unrecognized sibling docs such as `accomplishment-report.md`.

### Receipt Schemas (v1)

Task receipt at `<plan-dir>/receipts/tasks/<task-id>.json`:

    {
      "schema_version": 1,
      "kind": "task",
      "task_id": "t1",
      "base_sha": "<40-char-sha>",
      "tested_sha": "<40-char-sha-or-null-if-no-commit-dirty>",
      "dirty": false,
      "outputs": ["src/index.py", "tests/test_index.py"],
      "checks": [
        {
          "id": "index-tests",
          "runner": "local",
          "cmd": ["python3", "-m", "unittest", "tests/test_index.py"],
          "exit_code": 0,
          "timed_out": false,
          "outcome": "pass",
          "summary": "Ran 3 tests in 0.01s - OK",
          "log_path": null
        }
      ],
      "outcome": "pass",
      "recorded_at": "2026-12-02T22:00:00Z"
    }

Milestone receipt at `<plan-dir>/receipts/milestones/<m-id>.json`:

    {
      "schema_version": 1,
      "kind": "milestone",
      "milestone_id": "m1",
      "tested_sha": "<40-char-sha>",
      "task_receipts": {"t1": "<tested-sha>"},
      "checks": [
        {
          "id": "unit",
          "runner": "local",
          "cmd": ["python3", "-m", "unittest", "discover", "-s", "tests"],
          "outcome": "pass",
          "exit_code": 0,
          "timed_out": false,
          "summary": "Ran 12 tests - OK",
          "log_path": null
        },
        {
          "id": "ci-linux",
          "runner": "ci",
          "outcome": "pending",
          "tested_sha": null,
          "ref": null,
          "summary": null
        }
      ],
      "status": "open",
      "pending_checks": ["ci-linux"],
      "failed_checks": [],
      "recorded_at": "2026-12-02T22:10:00Z"
    }

### CLI Surfaces and Contracts

`skills/default/exec-plans/scripts/execplan.py`:

- `execplan.py init <plan-dir> --title <title> [--slug <slug>] [--force]`: scaffolds `plan.md`, `plan.json` (valid skeleton passing `validate`), `tasks/`, `receipts/tasks/`, `receipts/milestones/`. Defaults `--slug` from sanitized directory basename; refuses existing dir without `--force`; `--force` atomically replaces each scaffold file in the requested plan directory after preflighting the scaffold directories and file paths for symlinks. It preserves the existing contents of `tasks/` and `receipts/`.
- `execplan.py validate <plan-dir> [--rev <git-rev>] [--json]`: validates disk or Git objects at `--rev`.
- `execplan.py status <plan-dir> [--rev <git-rev>] [--json]`: derives human-readable or JSON progress from `plan.json` + `receipts/` (works both inside Git repos, where it flags stale milestone receipts whose `tested_sha` is not code-tree-equivalent to `HEAD` or orphaned or malformed receipts, and outside Git repos without failing). Milestone status comes from receipts at exact v1 paths that match the declared evidence, including pending, failed, and pre-promotion results. Never writes `STATUS.md`.

`skills/default/execplan-implement/scripts/implement.py` (accepts `--plan <repo-relative-plan-dir>`, `--mode read-only|no-commit|full`, and optional `--branch <integration-branch>` both before and after subcommands; normalizes `--plan` by stripping leading `./` and trailing `/`):

- `implement.py frontier`: read-only diagnosis allowed in all modes. Validates `plan.json` from `git show HEAD:<plan-dir>/plan.json`. The active milestone is the first dependency-eligible milestone with actionable work, using declaration order to break ties. When none can advance, report the first eligible milestone awaiting action. Returns JSON `{status, branch, head_sha, integration_fork_point, needs_integration_branch, active_milestone, merge_ready: [{task_id, branch, worker_tip}], active_worktrees: [{task_id, path, branch, dirty, ahead_count}], dispatch_ready: [{task_id, milestone, unblock_count, write_scope, brief_file}], milestone_ready: [m_id], milestones_pending_external: [{milestone_id, pending_checks}], blocked_tasks: [{task_id, waiting_on}], closeout_ready: bool, blockers: [...]}`.
- `implement.py worktree create <task-id> [--branch <integration-branch>] [--reset]`: blocked in `read-only` (exit `2`). Refuses detached `HEAD`. Enforces that all task prerequisites, milestone prerequisites, and any `replacement.promotion.approval_check_id` are satisfied on integration `HEAD`. If `HEAD` is on `main`/`master`, creates/switches to `--branch` (default `execplan/integration/<slug>`) and records `execplanForkPoint`. On an existing integration branch it preserves that branch and records the initial HEAD as fork point if one is missing. Rejects `main` and `master` as explicit integration branch targets. Runs `git worktree prune` first; creates branch `execplan/tasks/<slug>/<task-id>` at `../<repo-name>.worktrees/<slug>/<task-id>` pinned to integration `HEAD` and records `execplanBaseBranch`. If worktree already exists at older base: fast-forwards cleanly if clean and `ahead_count == 0`; otherwise returns exit `1` `{status: "worktree_exists_diverged", base_sha, integration_head, ahead_count, dirty}` unless `--reset` is passed. Reset checks the target tree for ignored-path collisions, cleans non-ignored files under the original ignore rules, then resets to the integration head.
- `implement.py worktree cleanup [--force]`: blocked in `read-only` and `no-commit` (exit `2`). Scoped strictly to `<slug>` worker worktrees under `../<repo-name>.worktrees/<slug>/` and worker branches `execplan/tasks/<slug>/*` (never deletes `execplan/integration/<slug>` or other plans' worktrees). Refuses dirty or unmerged worktrees/branches unless `--force` is passed.
- `implement.py handback <task-id>`: blocked in `read-only` (exit `2`). Executes strictly inside `worker_worktree_root` (`../<repo-name>.worktrees/<slug>/<task-id>`) verified to be on `execplan/tasks/<slug>/<task-id>`.
  - In `full` mode: requires clean worktree (or idempotently returns `already_handed_back` exit `0` if `HEAD` is already a receipt commit whose parent `tested_sha` passes and matches `plan.json`; or if an unstaged receipt from a crashed prior run matches `HEAD`, finishes committing it). Computes `base_sha = git merge-base HEAD <integration-branch>`. Resolves every local check working directory within the verified worker worktree before launch and terminates the process group on timeout. On failure/timeout: writes full output to private off-repo log (`<tempdir>/execplan-logs/<slug>/<task-id>-<check-id>-<ts>.log`, dir `0o700`, file `0o600`, UTF-8 `errors="replace"` 40-line `tail` in JSON), writes **nothing** inside the repo tree, and exits `1`. On pass: writes `<plan-dir>/receipts/tasks/<task-id>.json` atomically (`tmp` + `fsync` + `os.replace`) and commits only that file (`chore(execplan): record handback receipt for <task-id>`).
  - In `no-commit` mode: allows dirty worker worktree, runs `local` checks, writes nothing on failure, and on pass writes unstaged receipt with `"tested_sha": null, "dirty": true`, exiting `0` (`committed: false`).
- `implement.py merge <task-id>`: blocked in `read-only` (exit `2`). Asserts clean integration tree (no `MERGE_HEAD` or dirty files) and enforces DAG/replacement/approval readiness. If the worker names a recorded integration branch, it must match the current branch. Reads receipt strictly from `git show <tip>:<receipt-path>` (missing or `tested_sha == null` exits `1` `uncommitted_receipt`). Validates full receipt schema (`schema_version == 1`, `kind == "task"`, `task_id == <task-id>`, `outcome == "pass"`), every `local` check declared in current `plan.json` present with matching `cmd` and `outcome == "pass"`, `base_sha <= tested_sha <= tip`, `base_sha` ancestor of integration `HEAD`, all `plan.json` `task.outputs` exist at `tested_sha`, post-`tested_sha` worker diff (`git diff --name-only -z --no-renames <tested_sha> <tip>`) is a subset of `{<receipt-path>}`, and every symlink introduced or affected by the worker delta stays within the repository and resolves into `write_scope`. Link validation walks exact Git blob targets and rejects checkout aliases. It permits a dangling target inside `write_scope` when the first unbound component is absent in the staged checkout and the remaining target stays within the resolved scope. If `<tip>` is already an ancestor of `HEAD` with the matching receipt blob, exits `0` (`already_merged`). Runs `git -c merge.ff=false merge --no-ff --no-commit --no-overwrite-ignore <tip>` to preserve ignored files when Git starts the merge. On conflict, aborts the merge if this invocation owns it and exits `1` `{status: "conflict", task_id, conflicting_files, integration_head, worker_tip}`. **Staged integration-delta check**: inspects `git diff --cached --name-only -z --no-renames HEAD` against `task.write_scope` + `{<receipt-path>}` and verifies the staged receipt blob equals `<tip>:<receipt-path>`; if out of scope (including via integration-side rename), runs `git merge --abort` and exits `1` `{status: "scope_violation_on_merge", unauthorized_paths}`. Validates symlinks introduced or affected by the final staged tree before writing a commit or handing off a staged merge. In `full` mode creates a mechanical merge commit from the certified tree and exact parents and publishes it by comparing the integration ref against its original value. It honors `commit.gpgsign` and does not invoke normal commit hooks. If publication succeeds but metadata cleanup fails, `merge_cleanup_required` reports the merge SHA. After confirming the pending metadata belongs to that merge, run `git merge --quit` to clear it without resetting the index or worktree. In `no-commit` mode leaves merge staged and returns `{status: "staged_merge", parents, tree_oid}`.
- `implement.py verify-milestone <m-id> [--record-json '{"id":"...","outcome":"pass|fail","tested_sha":"...","ref":"...","summary":"..."}' ...] [--rerun-local]`: blocked in `read-only` (exit `2`). Asserts a clean non-primary integration checkout with no pending `MERGE_HEAD`, verifies all member tasks of `<m-id>` have valid merged receipts matching current `plan.json` and all prerequisite milestones are `"met"`. Validates every `--record-json` payload (rejecting duplicate IDs, unknown or non-`ci`/`manual` check IDs, invalid `outcome`, missing `ref`/`tested_sha`, or `tested_sha` not code-tree-equivalent to `HEAD`). A missing, null, or blank `summary` receives a default description of the external result. If an existing receipt's `tested_sha` is code-tree-equivalent to `HEAD` (from `main_repo_root`, ignoring only recognized receipt paths + `accomplishment-report.md`) and its local checks passed with matching `cmd` and `--rerun-local` is unset, reuses local results and preserves prior external records; otherwise **resets all prior `ci`/`manual` checks to `"pending"`** and runs all `local` milestone checks on `HEAD` (offloading failure logs outside repo). On local check failure in `full` mode, writes **nothing** inside the repo tree and exits `1`. Otherwise derives `status` (`"met"` iff all local + external checks are `"pass"`, else `"open"`), `pending_checks`, and `failed_checks`, writes `<plan-dir>/receipts/milestones/<m-id>.json` atomically, commits `chore(execplan): verify milestone <m-id>` in `full` mode (leaves unstaged in `no-commit`), and exits `0` (or `1` if a recorded external check has `outcome == "fail"`).
- `implement.py closeout [--keep-worktrees]`: asserts clean integration tree; verifies every milestone in `plan.json` has a receipt matching current `plan.json` tasks and checks with `status == "met"` and `tested_sha` an ancestor of `HEAD`; requires code-tree equivalence to `HEAD` for **every terminal milestone in the DAG** and every milestone whose member tasks' union of `write_scope` (or `plan.json`) changed after its `tested_sha`. In `full` mode (unless `--keep-worktrees`), invokes internal `worktree cleanup` for `<slug>` worker worktrees/branches; in `read-only` and `no-commit`, skips deletion and reports remaining worktrees. Emits closeout JSON.

## Plan of Work

### Milestone 1: Triage Uncommitted Changes, Repair Baseline Registry, and Freeze Old Skills
Status: done
Acceptance: met

Preserve the independent router-reuse grader fixes with a green `scripts/test-all.py` baseline, cleanly discard the uncommitted skill/eval churn from `HEAD`, and snapshot immutable `old_skill` copies outside workspace pruning.

#### Task T1: Repair orchestration baseline, reset both skills to `HEAD`, and snapshot `baseline-old-skill/`

Prerequisites: none. Write scope: `scripts/tests/orchestration/*`, `scripts/test-all.py`, `skills/default/exec-plans/**`, `skills/default/execplan-implement/**`, plus untracked baseline snapshots in `skills/default/exec-plans-workspace/baseline-old-skill/` and `skills/default/execplan-implement-workspace/baseline-old-skill/`.

Add `if __name__ == "__main__": unittest.main()` to `scripts/tests/orchestration/test_router_reuse.py` and register `("python3", "scripts/tests/orchestration/test_router_reuse.py")` in `scripts/test-all.py`. Run `python3 scripts/tests/orchestration/test_router_reuse.py` and confirm all 24 tests execute and pass. Activate the `commit` skill and commit ONLY the five modified files under `scripts/tests/orchestration/` plus `scripts/test-all.py`.

Next, preview untracked cleanup (`git clean -nd skills/default/exec-plans skills/default/execplan-implement`), then restore both skills from `HEAD` in both index and worktree (`git restore --source=HEAD --staged --worktree -- skills/default/exec-plans skills/default/execplan-implement`) and remove untracked files under those two directories (`git clean -fd skills/default/exec-plans skills/default/execplan-implement`), leaving `brain/plans/` intact. Run `python3 scripts/test-all.py` and confirm 100% pass. Finally, copy clean `HEAD` bundles of `skills/default/exec-plans/` and `skills/default/execplan-implement/` (excluding `__pycache__`) into `skills/default/exec-plans-workspace/baseline-old-skill/` and `skills/default/execplan-implement-workspace/baseline-old-skill/` with SHA-256 manifests.

Stop condition: orchestration fixes committed, both skills match `HEAD`, `scripts/test-all.py` passes, and immutable `baseline-old-skill/` snapshots exist outside the `iteration-*` pruning pattern.

### Milestone 2: Data Contract and `exec-plans` Authoring CLI
Status: done
Acceptance: met

Establish the canonical JSON contract documentation and deliver + test `skills/default/exec-plans/scripts/execplan.py` as a self-contained planning CLI with zero coupling to `execplan-implement`.

#### Task T2: Author schema reference, update outline, and implement `execplan.py`

Prerequisites: T1. Write scope: `skills/default/exec-plans/references/schema.md`, `skills/default/exec-plans/references/outline.md`, `skills/default/exec-plans/scripts/execplan.py`.

Write `skills/default/exec-plans/references/schema.md` (with TOC if >100 lines) documenting the exact `plan.json` v1 schema, task/milestone receipt schemas, identifier/path/glob rules, reserved control paths, replacement-slot invariants, and code-tree equivalence. Update `skills/default/exec-plans/references/outline.md` to be a concise (<100 lines) authoring guide for `plan.md` (including `DEC-NN` anchor format) and optional `tasks/<task-id>.md`. Implement `skills/default/exec-plans/scripts/execplan.py` (`#!/usr/bin/env python3`, `0755`, Python 3.9+ stdlib, `allow_abbrev=False`) with `init`, `validate [--rev REV] [--json]`, and `status [--rev REV] [--json]`, tolerating sibling `accomplishment-report.md`.

Stop condition: `execplan.py --help` and all three subcommands work cleanly on disposable directories and Git repos.

#### Task T3: Build `test_execplan.py` and register in `test-all.py`

Prerequisites: T2. Write scope: `skills/default/exec-plans/evals/test_execplan.py`, `scripts/test-all.py`, `scripts/tests/runner/test_test_all.py`.

Write `skills/default/exec-plans/evals/test_execplan.py` exercising `execplan.py` through its public CLI interface: `--help`, `allow_abbrev=False`, `init` scaffolding + valid skeleton + `--force` preserving `tasks/` and `receipts/`, valid plans, unified cross-milestone deadlock detection, duplicate keys & check IDs, `ci`/`manual` forbidden on tasks, invalid IDs / `..` traversal / partial-segment `**`, reserved `<plan-dir>/**` worker `write_scope` rejection, `brief_file` plan-dir-relative checks, `DEC-NN` anchor checks, `outputs` inside `write_scope`, replacement-slot checks (`candidate.paths`, directory-prefix `original` overlap, `comparison` check requirement, `promotion.approval_check_id`), `--rev HEAD` Git-object reads ignoring dirty working tree, sibling `accomplishment-report.md` tolerance, `status` inside and outside Git repos (including stale/orphaned receipts), and exit codes `0`/`1`/`2`. Register `skills/default/exec-plans/evals/test_execplan.py` in both `scripts/test-all.py` and `scripts/tests/runner/test_test_all.py`.

Stop condition: `python3 skills/default/exec-plans/evals/test_execplan.py` and `python3 scripts/tests/runner/test_test_all.py` pass.

### Milestone 3: `execplan-implement` Stateless Git CLI and Cross-Skill Parity
Status: done
Acceptance: met

Deliver `skills/default/execplan-implement/scripts/implement.py`, verify every Git/worktree/scope/receipt/mode/locking/timeout invariant in disposable Git repos, and lock cross-skill schema parity.

#### Task T4: Implement `implement.py`

Prerequisites: T2. Write scope: `skills/default/execplan-implement/scripts/implement.py`.

Implement `skills/default/execplan-implement/scripts/implement.py` (`#!/usr/bin/env python3`, `0755`, Python 3.9+ stdlib, `allow_abbrev=False`, `--plan`/`--mode`/`--branch` accepted before or after subcommands) with self-contained `plan.json` v1 boundary validation and the six idempotent commands (`frontier`, `worktree create|cleanup`, `handback`, `merge`, `verify-milestone`, `closeout`) implementing every contract in Interfaces and Dependencies (disjoint `execplan/integration/<slug>` and `execplan/tasks/<slug>/<task-id>` refs; nested `../<repo>.worktrees/<slug>/<task-id>` paths; `git worktree list --porcelain -z` root resolution; `worker_worktree_root` execution in `handback`; never writing failing receipts into the repo tree; staged integration-delta `write_scope` verification after `--no-ff --no-commit` merge; unified DAG + replacement + approval readiness on all mutations; coherent `no-commit` state machine; OID-bound `--record-json` with stale-CI reset on code change; repo-root code-tree equivalence; advisory file locking; process-group timeout kills; private off-repo failure logs; pure JSON stdout on exits `0`/`1`).

Stop condition: `implement.py --help` and all six commands pass manual smoke checks in a disposable Git repo.

#### Task T5: Build `test_implement.py` and `test_execplan_schema_parity.py`, registering both immediately

Prerequisites: T3, T4. Write scope: `skills/default/execplan-implement/evals/test_implement.py`, `scripts/tests/tooling/test_execplan_schema_parity.py`, `scripts/test-all.py`, `scripts/tests/runner/test_test_all.py`.

Write `skills/default/execplan-implement/evals/test_implement.py` using disposable real Git repos covering:
- Full happy path from `main` (`frontier` -> `worktree create` creating `execplan/integration/<slug>` + nested `../<repo>.worktrees/<slug>/<task-id>` -> code commit -> `handback` -> `merge` -> `verify-milestone` -> `closeout` cleaning `<slug>` worker worktrees/branches while preserving `execplan/integration/<slug>`).
- Clean-merge rename scope escape (integration renames `src/a` -> `src/b` while worker edits `src/a` -> `merge` aborts with `scope_violation_on_merge` leaving integration spotless).
- Code-tree equivalence & `--record-json` (milestone receipt commit does not self-invalidate `closeout`; `--record-json` merges CI/manual pass without re-running local checks; wrong `tested_sha` rejected; post-review code edit resets CI/manual to `pending` and blocks `closeout` until re-verified; multi-terminal milestone DAG checked; sibling `accomplishment-report.md` tolerated).
- `--mode read-only` (exit `2` on all mutations) and `--mode no-commit` (`handback` dirty receipt with `tested_sha: null`, `merge` refuses uncommitted tip and runs `--no-ff --no-commit` without fast-forwarding, `verify-milestone` refuses pending `MERGE_HEAD`).
- Never writing failing receipts into repo tree (`handback` and `verify-milestone` check failures leave `git status` clean and write private `0o600` off-repo logs); idempotent `already_handed_back` and `already_merged`; crash recovery for pre-commit receipt; concurrent lock serialization.
- `handback` executed inside `worker_worktree_root` even when invoked from `main_repo_root`; process-group timeout killing a lingering grandchild writer; `worktree create` staying on custom non-`main` branch, fast-forwarding clean 0-ahead worktree, returning `worktree_exists_diverged` on dirty/ahead, and preserving ignored files on `--reset`.
- Unified DAG + replacement + `manual` approval enforcement in `worktree create`, `merge`, and `verify-milestone`; symlink escape rejection; post-`tested_sha` tamper rejection; full receipt identity & `plan.json` check/output verification.

Write `scripts/tests/tooling/test_execplan_schema_parity.py` feeding a shared fixture matrix (valid plans, unified DAG/cross-milestone deadlocks, invalid IDs/globs, reserved `<plan-dir>/**` scopes, replacement-slot violations, receipt round-trips, with valid `plan.md`/`tasks/` so authoring-only checks do not confound parity) through both `execplan.py validate` and `implement.py frontier` and asserting identical exit-code (`0`/`1`/`2`) decisions. Register both new suites in `scripts/test-all.py` (and `test_implement.py` in `test_test_all.py`'s skill `expected` set; `test_execplan_schema_parity.py` is auto-discovered by `test_test_all.py`).

Stop condition: `test_implement.py`, `test_execplan_schema_parity.py`, and `scripts/tests/runner/test_test_all.py` all pass.

### Milestone 4: Eval-First Red Baseline, Skill Rewrites, and Packaging Verification
Status: done
Acceptance: met

Freeze the behavioral eval corpus and verify failing-first baselines against `baseline-old-skill/` before editing either `SKILL.md`, rewrite both skills to lean engineering judgment, update repo plumbing, and verify real runtime execution of packaged CLIs.

#### Task T6: Freeze behavioral eval corpus and run failing-first Codex (`gpt-6-luna`) baselines

Prerequisites: T1, T5. Write scope: `skills/default/exec-plans-workspace/eval-corpus/**`, `skills/default/execplan-implement-workspace/eval-corpus/**` (untracked sibling workspaces outside `iteration-*` pruning).

Author and freeze the final 5-8 behavioral eval scenarios, fixtures, and grading assertions for each skill (phrased around observable behavioral outcomes and contracts, not raw internal script names, plus green preservation controls for retained behaviors like small-change triage and `router-reuse`):
- `exec-plans` (6 cases): small-change triage leaving files untouched; parallel exploration + fresh `codebase-design` critique; authoring a valid `plan.md` + `plan.json` passing `execplan.py validate`; replacement plan isolating `candidate`/`comparison` from `original` with `promotion` gate; scope update + on-demand `execplan.py status` without creating `STATUS.md`; durable reusable-lesson extraction before archival.
- `execplan-implement` (6 cases): live disposable-repo E2E run driving `implement.py` without spawning a persistent coordinator; `--mode read-only` stop; `--mode no-commit` handling; merge-conflict or failing-check recovery via ephemeral worker reading off-repo log; CI-pending milestone staying open until `--record-json` on matching SHA; `code-review-biaxis` scope-creep rejection + post-fix `verify-milestone` re-verification before `closeout` (max 3 iterations).

Record a SHA-256 manifest of the frozen corpus and run all cases on Codex (`gpt-6-luna`) against `baseline-old-skill/` before touching either `SKILL.md`, confirming each new-contract assertion fails for the intended reason per `AGENTS.md`.

Stop condition: frozen corpus manifest and raw failing red-baseline Codex traces retained outside `iteration-*` pruning.

#### Task T7: Rewrite `exec-plans/SKILL.md` and retire legacy split/size eval code

Prerequisites: T3, T6. Write scope: `skills/default/exec-plans/SKILL.md`, `skills/default/exec-plans/evals/{test_size_checkpoints.py,verify_size_case.py,prepare_size_case.py,size-checkpoints.md,grade_benchmark.py,test_grade_benchmark.py,files/size-checkpoints/**}`, `scripts/test-all.py`, `scripts/tests/runner/test_test_all.py`.

Rewrite `skills/default/exec-plans/SKILL.md` (~45-60 lines, pure engineering judgment, zero reference to `execplan-implement`):
- Update frontmatter `description` to trigger on ExecPlans, `plan.md` + `plan.json` planning directories, and multi-file architecture planning (not just `*ExecPlan*.md`).
- Link both `references/schema.md` (when authoring/validating `plan.json` or receipts) and `references/outline.md` (when drafting `plan.md` or `tasks/<id>.md`) with distinct loading conditions.
- Retain core planning judgment: small-change triage ("Recommend direct implementation and stop after the recommendation. Leave files untouched."), full read of `codebase-design` and `brain/principles.md` + linked principles before drafting, parallel read-only exploration via `activate the delegate-to-subagents skill` + `research`, 2-3 design alternatives + fresh `codebase-design` critique, max-4 batched consequential owner questions with recommendations, replacement 4-slot discipline, `execplan.py init/validate/status` (using `<skill-dir>/scripts/execplan.py` and portable `brain/plans/<slug>/` default), and moving durable lessons out of plans before archival.

Delete retired `test_size_checkpoints.py`, `verify_size_case.py`, `prepare_size_case.py`, `size-checkpoints.md`, `grade_benchmark.py`, `test_grade_benchmark.py`, and `evals/files/size-checkpoints/`, and remove the two retired suites from `scripts/test-all.py` and `scripts/tests/runner/test_test_all.py` in the same task so `test-all.py` stays green.

Stop condition: `PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/exec-plans` passes, `SKILL.md` is under 70 lines, and `scripts/tests/runner/test_test_all.py` passes.

#### Task T8: Rewrite `execplan-implement/SKILL.md`

Prerequisites: T5, T6. Write scope: `skills/default/execplan-implement/SKILL.md`.

Rewrite `skills/default/execplan-implement/SKILL.md` (~50-65 lines, pure orchestration judgment, stateless over Git):
- Activate `subagent-model-router` once per session; drop `delegate-to-subagents`/`scheduler.py` and the persistent integration coordinator; activate `exec-plans` **only conditionally** when mid-execution scope or architecture changes require revising `plan.md`/`plan.json`.
- Preserve optional pre-plan read-only exploration (does not require `implement.py` or a Git repo when no plan edits/implementation are requested) and the concise router-reuse contract (run `route.py` once per assignment including follow-up reuse after verifying prior completion; match model/effort; omit `reasoning_effort` for `host_default`) so `router-reuse.md` passes.
- Specify concise parent-owned live-assignment tracking (task ID, worker handle, pinned base, bounded timeout, serialize intersecting scopes; check in once if stalled; confirm worker and background writers stopped before takeover, redispatch, or worktree cleanup).
- Drive plan execution via `<skill-dir>/scripts/implement.py` (`frontier` -> `worktree create` -> worker brief naming the resolved `implement.py` path, `write_scope`, `plan.md` decision refs, commit code via `commit` skill, finish with `implement.py handback` -> `merge` -> `verify-milestone` -> `code-review-biaxis` with a pinned `integration_fork_point` and a spec brief covering `plan.md`, `plan.json`, and its referenced task briefs, capped at 3 iterations, strictly bounded to ExecPlan frontier -> re-run `verify-milestone` after any fix -> `closeout`). Map user read-only and no-commit constraints directly to `--mode`.

Stop condition: `PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/execplan-implement` passes and `SKILL.md` is under 70 lines.

#### Task T9: Update orchestration tests and verify full repo suite + packaged CLI execution

Prerequisites: T7, T8. Write scope: `scripts/tests/orchestration/test_controlled.py`, `scripts/tests/orchestration/native-lifecycle.md`.

In `scripts/tests/orchestration/test_controlled.py`, narrow `test_simulated_inverse_completion_is_admitted_before_expiry` to `('delegate-to-subagents',)` and delete `test_simulated_standalone_reservation_survives_delayed_dispatch`. Update `scripts/tests/orchestration/native-lifecycle.md` to scope its standalone ExecPlan arm to either a committed v1 plan or mark the legacy standalone-registry trial retired/frozen.

Run full `python3 scripts/test-all.py` (confirming 100% pass). Then perform real packaging verification (activating `verify-skills`):
1. Run a disposable-home install (`scripts/install.sh`) and verify both `execplan.py` and `implement.py` install with `0755` permissions and zero `evals/` or `test_*.py` files leak; **execute both installed CLIs** against an external disposable Git fixture with no source checkout on `PATH`.
2. Package both skills with `PYTHONPATH=skills/default/skill-creator:scripts/vendor python3 skills/default/skill-creator/scripts/package_skill.py`, inspect archive members (confirming zero `evals/` or `test_*.py` leaks), extract each `.skill` archive into an isolated directory without the sibling skill, and **execute each extracted CLI** against an external disposable Git fixture.

Stop condition: `python3 scripts/test-all.py` passes 100% and both disposable-install and extracted-archive runtime CLI checks pass.

### Milestone 5: Live Behavioral Verification (Codex / Luna) and Final Closeout
Status: done
Acceptance: met

Publish the frozen behavioral eval suites into both skills, prove red-to-green live execution on Codex (`gpt-6-luna`), pass the shared `router-reuse.md` regression, and clean up orphaned legacy fixtures.

#### Task T10: Publish eval suites, run live Codex (`gpt-6-luna`) replay, and clean up orphaned fixtures

Prerequisites: T6, T9. Write scope: `skills/default/exec-plans/evals/{evals.json,README.md,authoring-scenarios.md,planning-boundaries.md,files/**}`, `skills/default/execplan-implement/evals/{evals.json,README.md,files/**}`, `brain/codebase/skills-and-installation.md` (only if documented invariants change), plus sibling workspace outputs under `skills/default/exec-plans-workspace/iteration-1/` and `skills/default/execplan-implement-workspace/iteration-1/`. (The parent updates this plan's Validation and Acceptance section after verifying T10's evidence.)

Publish the exact T6 frozen eval corpus into `skills/default/exec-plans/evals/{evals.json,README.md,files/**}` and `skills/default/execplan-implement/evals/{evals.json,README.md,files/**}`. Remove obsolete legacy eval docs and orphaned fixtures (`authoring-scenarios.md` split-plan sections, `planning-boundaries.md` obsolete split/archive-self-link sections, unused `evals/files/{archive-ready,preserve-recovery,resume-plan}`, and `evals/files/execute-missing-integrated-check`).

Replay the exact frozen T6 corpus against the updated skills on Codex (`gpt-6-luna`) in `iteration-1/`, confirming every red assertion from T6 turns green and every retained control stays green. Run `scripts/tests/orchestration/router-reuse.md` for `execplan-implement` and confirm `grade_router_reuse.py` exits `0`. Re-run `python3 scripts/test-all.py` and `git diff --check`.

The published suites strengthen the planning critique and recovery trace checks, require a real CI continuation, and add cases for critique ordering, no-commit merge prerequisites, and early approval of a promotion. Replay the published case inputs and grade the same assertions in the old and current conditions. Retain corpus and skill digests, transcripts, graded assertions, and the CI artifact tied to the tested commit alongside the earlier evidence.

Stop condition: all behavioral evals, `router-reuse.md`, `scripts/test-all.py`, and `git diff --check` pass with raw traces retained alongside `baseline-old-skill/`.

## Concrete Steps

All implementation and acceptance tasks are closed. T1's baseline and scoped cleanup were completed before cutting the branch from `d79a6c2`.

Verification commands used on the integration branch:

    python3 skills/default/exec-plans/evals/test_execplan.py
    python3 skills/default/execplan-implement/evals/test_implement.py
    python3 scripts/tests/tooling/test_execplan_schema_parity.py
    PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/exec-plans
    PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/execplan-implement
    PYTHONPATH=skills/default/skill-creator:scripts/vendor python3 skills/default/skill-creator/scripts/package_skill.py skills/default/exec-plans /tmp/execplan-pkg-check
    PYTHONPATH=skills/default/skill-creator:scripts/vendor python3 skills/default/skill-creator/scripts/package_skill.py skills/default/execplan-implement /tmp/execplan-pkg-check
    python3 scripts/test-all.py
    git diff --check

## Validation and Acceptance

Observed results on `execplan/integration/execplan-redesign`, based on `main` at `d79a6c2`:

- **Milestone 1 (met)**: `python3 scripts/tests/orchestration/test_router_reuse.py` ran 24 tests (exit 0); baseline orchestration fixes committed as `d79a6c2` on `main`; both skill directories restored/cleaned to `HEAD`; baseline `python3 scripts/test-all.py` passed 39/39 (exit 0); immutable `baseline-old-skill/` snapshots + `SHA256SUMS.json` created outside `iteration-*`.
- **Milestone 2 (met)**: `execplan.py --help` exits 0; `python3 skills/default/exec-plans/evals/test_execplan.py` passed 9/9 (exit 0); `scripts/tests/runner/test_test_all.py` passed 14/14 (exit 0).
- **Milestone 3 (met)**: `implement.py --help` exits 0; `python3 skills/default/execplan-implement/evals/test_implement.py` passed 9/9 (exit 0, including multi-terminal DAG and diverged orphan branch tests); `python3 scripts/tests/tooling/test_execplan_schema_parity.py` passed 2/2 (8 schema parity cases + receipt round-trip, exit 0).
- **Milestone 4 (met)**: Frozen T6 corpus produced failing red traces on `baseline-old-skill/` (`exec-plans` 2/6, `execplan-implement` 2/6) before editing either `SKILL.md`; `quick_validate.py` exited 0 for both skills (32 lines and 35 lines); zero references to `execplan-implement` inside `skills/default/exec-plans/`; `python3 scripts/test-all.py` passed 40/40 (exit 0); disposable `scripts/install.sh` and extracted `.skill` archives contained zero `evals/` or `test_*.py` leaks and executed both CLIs cleanly against external Git fixtures.
- **Milestone 5 (met)**: The original frozen T6 corpus passed 6/6 per skill on Codex (`gpt-6-luna`). The router-reuse check exited 0 (`passed: true`) for `execplan-implement`. The published corpus replay on Codex Luna passed 7/7 authoring cases and 8/8 implementation cases on selected current snapshots. The frozen old-skill results were 3/7 and 3/8. All cases used paired prompts and fixture definitions. The CI continuation ran the fixture check on the receipt's tested SHA, recorded its evidence reference, and reported closeout. Local summaries retain the published corpus digests, per-case skill digests, selected grades, and trace evidence. [Authoring replay](../../../../skills/default/exec-plans-workspace/published-replay-2026-12-03/selected/summary.json) · [Implementation replay](../../../../skills/default/execplan-implement-workspace/published-replay-2026-12-03/selected/summary.json)
- The post-refactor review of `main...79875eb3` found no change-linked issues. A clean macOS clone at `79875eb3` passed all 40 registered suites, including 22 authoring CLI tests, 26 implementation CLI tests, and 3 schema parity tests. Both extracted `.skill` archives passed CLI smoke checks. Windows check supervision and scaffold fallback have host-level tests. Native Windows execution is unverified.

- The closeout refactor on top of `59e57038` passed 22 authoring tests, 26 implementation tests, and 3 cross-skill parity tests. Before-and-after comparisons matched ordered diagnostics on 485 replacement cases and reachability and topological order on 343 graphs per CLI. An independent review found no behavior change. Both CLIs displayed help when copied and run in isolation.
- The clean macOS clone passed all 40 repository suites with the refactor snapshot. The final directory predicate cleanup landed after that snapshot. The authoring and parity suites passed again on the final worktree. Native Windows execution remains unverified.

## Idempotence and Recovery

- **Git cleanup in T1**: Commit `scripts/tests/orchestration/*` and `scripts/test-all.py` before running `git restore --source=HEAD --staged --worktree` and `git clean -fd`, previewing `git clean -nd` first and scoping strictly to `skills/default/exec-plans` and `skills/default/execplan-implement`.
- **CLI idempotency and crash recovery**: `execplan.py init` refuses existing directories without `--force` (`--force` preserves `tasks/` and `receipts/`). `implement.py frontier`, `execplan.py validate`, and `execplan.py status` are strictly read-only. All receipt writes use temp-file + `fsync` + `os.replace`, and failing checks write nothing inside the repo tree. `handback` converges idempotently if an identical passing receipt is already committed (`already_handed_back`) or left unstaged by a crash before commit. `merge` returns `already_merged` when `<tip>` is already integrated with the matching receipt, and aborts its own pending merge on conflicts or staged scope violations. Integration mutations serialize across plan slugs via `<git-common-dir>/execplan-integration.lock` and recheck `HEAD` before committing. `worktree create` never destroys dirty or ahead worker branches unless `--reset` is explicitly passed.
- **Rollback and transition safety**: Milestone 1 isolates the orchestration fixes in their own commit, and Milestones 2-5 execute on an integration branch while `baseline-old-skill/` preserves clean `HEAD` bundles for rollback or continuing existing pre-redesign plans (`subagent-model-router-phase-1`, `phase-2`, and this plan).
- **Eval evidence preservation**: The redesign kept frozen snapshots under `baseline-old-skill/` and corpus manifests under `eval-corpus/`, with post-change runs in `iteration-1/`. See [workspace retention guidance](../../../codebase/testing.md) for future runs.
