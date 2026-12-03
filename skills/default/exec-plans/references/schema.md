# ExecPlan Data Contract (Schema v1)

## Contents

- [Directory Layout](#directory-layout)
- [Identifiers, Paths, and Globs](#identifiers-paths-and-globs)
- [plan.json Schema (v1)](#planjson-schema-v1)
- [Validation Invariants](#validation-invariants)
- [Receipt Schemas (v1)](#receipt-schemas-v1)
- [Code-Tree Equivalence](#code-tree-equivalence)
- [CLI Exit Codes and Streams](#cli-exit-codes-and-streams)

## Directory Layout

Every ExecPlan lives in its own directory (default `brain/plans/<slug>/`):

- `plan.md`: human-readable architecture, rationale, context, `DEC-NN` decision log, and acceptance notes.
- `plan.json`: machine-verified execution graph (Schema v1).
- `tasks/<task-id>.md`: optional deep task brief for complex tasks.
- `receipts/tasks/<task-id>.json`: per-task verification receipt (one file per task).
- `receipts/milestones/<m-id>.json`: per-milestone integration receipt (one file per milestone).

Sibling closeout documents such as `accomplishment-report.md` inside `<plan-dir>/` are tolerated and ignored by plan validation and code-tree equivalence checks. Never generate or commit a `STATUS.md` file; derive progress on demand with `execplan.py status`.

## Identifiers, Paths, and Globs

- **Identifiers** (`slug`, `milestone.id`, `task.id`, `check.id`): must match `^[a-z0-9][a-z0-9-]{0,63}$`.
- **Decision references** (`decision_refs`): each entry must match `^DEC-[0-9]{2,4}$`.
- **Repo-relative paths** (`write_scope`, `outputs`, `replacement.original`, `replacement.candidate.paths`, `check.cwd`): normalized POSIX paths with no leading `/`, no `..` segments, no `.` segments (except `check.cwd` may be `"."`), no backslashes (`\`), no empty `//` segments, and no trailing `/`.
- **JSON strictness**: duplicate keys in any JSON object are rejected (exit `2`). Unknown keys at any schema level fail validation (exit `1`).
- **`brief_file`**: optional/nullable. When non-null, it is **plan-dir-relative**, normalized POSIX, matching `tasks/<subpath>.md` with no `..` segments. In both filesystem and Git revision validation, the complete path must resolve to a regular file within the plan's `tasks/` directory.
- **`write_scope` matching**: segment-wise case-sensitive glob matching (`fnmatchcase`) where `*` never crosses `/` and `**` matches zero or more whole path segments. Partial-segment `**` patterns (such as `a**b`, `**a`, or `a**`) are invalid.
- **Reserved control paths**: ordinary task `write_scope` patterns must not match `<plan-dir>/plan.json`, `<plan-dir>/plan.md`, `<plan-dir>/tasks/**`, `<plan-dir>/receipts/**`, or `<plan-dir>/accomplishment-report.md`.

## `plan.json` Schema (v1)

Required top-level keys: `schema_version` (integer `1`), `slug`, `title`, `milestones` (non-empty array), `tasks` (non-empty array). Optional top-level key: `replacement` (object or `null`, default `null`).

```json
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
```

Optional `replacement` object for replacement or migration work:

```json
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
```

## Validation Invariants

1. **Unique IDs**: `milestones` and `tasks` are non-empty arrays with globally unique IDs in their namespaces; `check.id` is unique within each owning task or milestone.
2. **Unified DAG acyclicity**: `milestone.prerequisites` reference existing milestone IDs; `task.prerequisites` reference existing task IDs; both graphs are acyclic; a task in milestone `mA` may depend on a task in milestone `mB` only if `mB == mA` or `mB` is a transitive milestone prerequisite of `mA`.
3. **Check runner constraints**:
   - Tasks allow only `runner: "local"` with non-empty `cmd: list[str]`, optional `cwd` (default `"."`), and optional positive integer `timeout_seconds` (default `300`).
   - Milestones allow `local`, `ci`, and `manual`. Both `ci` and `manual` require non-empty `description` and forbid `cmd`.
4. **Output and scope containment**: every path in `task.outputs` must match at least one pattern in `task.write_scope`, and no `task.write_scope` pattern may match `<plan-dir>/**` control files.
5. **Replacement-slot isolation** (when `replacement` is non-null):
   - `probes` is a list of 0+ existing task IDs; `original` is a non-empty list of repo-relative paths covering both the legacy implementation and default-selection/dispatcher entry points.
   - `candidate.paths` is non-empty, disjoint from `original` (symmetric prefix and glob overlap check), and matched by `candidate.task_id`'s `write_scope` and listed in `candidate.task_id`'s `outputs`.
   - All named replacement task IDs (`probes`, `candidate.task_id`, `comparison.task_id`, `promotion.task_id`) exist and are distinct.
   - `comparison.task_id` declares at least one `local` check and depends transitively on all `probes` and `candidate.task_id`.
   - `promotion.task_id` depends transitively on `comparison.task_id`.
   - If `promotion.approval_check_id` is non-null, it references a declared `manual` check on a milestone that equals or is a transitive prerequisite of `promotion.task_id`'s milestone.
   - No task other than `promotion.task_id` (or tasks depending transitively on `promotion.task_id`) has a `write_scope` overlapping any path in `original` (glob match or directory-prefix containment).
6. **Authoring-only checks** (`execplan.py validate`):
   - `<plan-dir>/plan.md` exists.
   - Every `decision_refs` ID appears in `plan.md` as an ATX heading (`#{1,6} DEC-NN...`) or list label (`- DEC-NN:`).
   - Every non-null `brief_file` exists under `<plan-dir>/tasks/` without symlink escape.

## Receipt Schemas (v1)

### Task Receipt (`<plan-dir>/receipts/tasks/<task-id>.json`)

```json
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
```

### Milestone Receipt (`<plan-dir>/receipts/milestones/<m-id>.json`)

```json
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
```

## Code-Tree Equivalence

Two commits `A` and `B` are code-tree-equivalent for `<plan-dir>` when `git diff --name-only -z --no-renames A B` (run from the main repository root) yields only recognized non-code paths:

- `<plan-dir>/receipts/tasks/<task-id>.json` for declared task IDs
- `<plan-dir>/receipts/milestones/<m-id>.json` for declared milestone IDs
- `<plan-dir>/accomplishment-report.md`

Any other path change (including source code, tests, `plan.json`, `plan.md`, or arbitrary files under `receipts/`) breaks code-tree equivalence.

## CLI Exit Codes and Streams

- Exit `0`: command succeeded.
- Exit `1`: v1 schema or semantic validation failure, or domain/gate failure (structured JSON on `stdout` when `--json` is used).
- Exit `2`: CLI usage error, malformed or duplicate-key JSON, unknown `schema_version`, missing/bare Git repository, or invalid `--rev` (diagnostic on `stderr`, nothing on `stdout`).
- Signals: `SIGINT` exits `130`, `SIGTERM` exits `143`, `BrokenPipeError` exits `1` without a traceback.
