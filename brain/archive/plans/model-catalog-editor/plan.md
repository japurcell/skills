# Edit the model catalog visually and route assignments in chip order

[Accomplishment report](accomplishment-report.md) · Closed at `63f0067d`. Historical commands and receipt paths use the original directory `brain/plans/model-catalog-editor/` · [Execution graph](plan.json) · [Interactive visual reference](reference/prototype.html) · [Phone layout](reference/mobile.png)

## Purpose / Big Picture

Run `python3 scripts/edit-model-catalog.py` in a checkout. Drag a chip to the front of Normal, simulate a routine fix and see that model first. The CLI must still use the saved order. Review the diff and save. Run the same request again and see the new first choice and all eligible alternatives. Installed skills continue working offline with their own catalog snapshot.

![Approved desktop prototype showing five stacked categories and compact prices](reference/board.png)

Open the HTML locally to try the design at different widths. This frozen reference and the screenshots live only with the plan. Its 34-model snapshot, demonstration ranks, local demo saves, simulated feed and JavaScript routing illustrate the interactions. Production uses the repository file, verified model capabilities, real documentation checks and one Python policy. Do not ship or import this prototype. In particular, its Premium examples require exact IDs. A star denotes first preference, never authorization.

## Context and Orientation

Work from the repository root on the execution revision. Read `AGENTS.md`, `README.md`, `scripts/README.md` and [testing guidance](../../../codebase/testing.md). The planning checkout was `main` at `b8343fd6cfe74d9a4188da3f50cee5924b30bc82`. Reconfirm the source files and any concurrent router work before editing. For the commands below use a macOS or Linux checkout with Python 3 (3.14.6 observed here), Git, Bash and ordinary Unix tools. Use Python 3.12+ for the repository's brain hooks, stable RTK 0.50.0+ for installation, jq and PowerShell 7+ for the full runner. Display these checks from the root.

```sh
git status --short --branch
python3 --version
git --version
bash --version
jq --version
pwsh --version
python3 scripts/test-all.py --list
python3 skills/default/subagent-model-router/scripts/route.py --help
python3 skills/default/subagent-model-router/scripts/route.py --validate-catalog
```

Install missing test prerequisites with the host package manager. Live skill trials need an authenticated Codex session with observable worker controls. Use a current browser with developer tools for UI checks. The editor and shipped router require only Python's standard library plus a browser for the editor. No Node toolchain, third-party packages, remote assets, telemetry, account tokens, always-on process or live provider calls to route. Only approved update checks contact GitHub Docs. No user-global installation is needed for development. Follow `verify-skills` for disposable install evidence.

The current router lives in `skills/default/subagent-model-router/` (called **R** below). `R/scripts/route.py` parses flags, JSON or stdin in `main`, validates the request, computes `_floor`, reads `R/reference/catalog.json` via `_load_catalog_facts`, filters policy, chooses one tier, then calls `_rank_candidates`. Six task lists, duplicated tier rows and a special planning pool can override one another. `_applicable_rate` and `_cost` price the result. `route(request)` exposes one fallback. `validate_catalog()` cross-checks these structures. The repository and installed skill copies are separate.

Two observed v1 results explain why a visual reorder alone cannot implement this request. Both returned success during planning, with an unverified live model.

```sh
python3 skills/default/subagent-model-router/scripts/route.py --work review --review security
python3 skills/default/subagent-model-router/scripts/route.py --work bounded --model claude-haiku-5.5 --model gpt-5.6-luna --effort medium --input-tokens 150000 --output-tokens 2000
```

The first selects Premium automatically. The second chooses GPT-5.6 Luna at $0.0324 ahead of Haiku despite the stored order. With the same frozen rates v2 must classify the first as Hard and prefer Haiku at $0.08 in the second. Preserve both price calculations.

## Architecture and Design Alternatives

| Rank | Design and strongest objection | Resolution |
| --- | --- | --- |
| 1 | **Shared Python module.** Importing today's `route()` would silently read the saved catalog for draft previews. A new sibling import can break copied scripts. | Give pure functions in `R/scripts/route.py` an explicit catalog and date. Use the same interface from the existing CLI and the repository-only HTTP adapter. Test with opposite saved and draft orders. |
| 2 | **Subprocess per preview.** Using the public CLI isolates imports, but every keystroke can start a process and the CLI must learn a second document and error protocol. | Stdin could carry a combined request without temp files. This remains viable if the process must be isolated. Today it adds machinery without a second policy. |
| 3 | **Browser rules and a compiler to the old schema.** The prototype can run independently, but independent orders and full eligibility cannot reliably round-trip through six defaults. | Keep its presentation. A second ranking implementation could pass a UI demo and disagree in real dispatch. |

The independent reviewer ranked the options in this order and favored a sibling Python module. Inspection of `scripts/tests/orchestration/run_native_gate.py` shows that it freezes only the script and catalog. `R/scripts/test_route.py` also exercises the script alone for help. Keep the pure core inside that one importable script, with no IO at import time. The reviewer also identified the conflict with earlier plans and the need to validate the exact bytes being saved.

## Decision Log

Decisions recorded 2026-12-16 by Codex from the maintainer interview, prototype review and repository checks. The implementation details below are defaults for execution. The user approved the behavior. The implementation owner may refine internal names while keeping this contract synchronized.

- DEC-01: Use the first-ranked design. The CLI and editor consume the same validation, pricing and selection module. Only repository tooling launches a server.
- DEC-02: Store one record per ID and four ordered lists. Derive Not assigned. Keep only current operational data and the minimal retirement record needed for restoration and rediscovery checks.
- DEC-03: The parent describes each assignment independently. Python applies four categorical observations with Hard triggers first, affirmative Simple evidence and Normal otherwise. Premium requires a deliberate user choice.
- DEC-04: Chip order decides priority. Respect exact pins, exclusions, capability, deployment constraints and effort. Return the full ordered chain. Distinguish unavailability, missing evidence, environment failures and reasoning failures.
- DEC-05: Migrate maintained callers together. Preserve temporary input aliases and useful output compatibility. The new policy takes precedence over earlier proposals for automatic Premium, evidence-based reordering and same-tier-only fallback.
- DEC-06: Edits and accepted suggestions change a draft. Review precedes a validated, conflict-checked atomic save to the one repository catalog. A browser reload cannot silently commit anything.
- DEC-07: Use the approved board, compact chips, responsive inspector, keyboard alternatives, undo and redo, validation, search and light/dark/system themes. Keep personal view settings outside the catalog.
- DEC-08: Show GitHub Copilot rates, estimated workload cost and relative cost. The simulation returns the production decision on the draft. Never infer total task cost from token rates alone.
- DEC-09: Check the three public GitHub sources asynchronously while the editor is running. Discovery makes proposals only. Preserve offline editing, dismissals and explicit review.
- DEC-10: Distinguish policy correctness from actual model quality. Require matched old/new skill trials, a permanent classification benchmark, measured end-to-end outcomes and a clean installation check.

### Relationship to existing work

[Phase 1](../../../plans/subagent-model-router-phase-1-exec-plan.md) proposes cross-tier competition and preserving automatic floors. [Phase 2](../../../plans/subagent-model-router-phase-2-exec-plan.md) depends on that proposal. Neither is evidence of delivered behavior. For this implementation retain the comparison methods, explicit-pair provenance and uncertainty rules. Use results to inform manual chip placement. Do not run E1-E8, change those plans' status or add an evidence override. Reconcile their selection assumptions against this plan before separately executing either. If work has already landed, preserve its evidence, inventory its callers and amend the changed task contract before replacing it.

## How to Carry Out the Plan

Use [plan.json](plan.json) for exact scopes, commands, task ordering and completion checks. Every local check runs from the repository root. A task stops at its own failure. Continue independent ready work. Keep active CLI paths intact through comparison. Use fresh disposable copies for mutation, live prompts and UI saves. Keep raw provider logs private and retain redacted, revision-bound evidence. Only execute or commit when authorized for that work.

**Keep the runner current at each step.** The registry test discovers every top-level tooling suite on disk. In `baseline`, `local-server`, `updates` and `benchmark`, add the new offline suite to `scripts/test-all.py` in the same task as the file. In `scripts/tests/runner/test_test_all.py` check its exact command as well as the existing independent discovery. Use the contract suite's no-argument mode to check the unchanged v1 contract initially and switch it to v2 during `promote`. Keep the red test separate. Run `registry` after each change. Avoid simultaneous edits to the shared runner.

### 1. Establish the behavioral baseline

**baseline** adds a fresh case in each of the five `evals/evals.json` files listed in the graph before any corresponding skill behavior changes. Preserve existing cases. Use `scripts/tests/tooling/model_routing/cases.json` for the common named inputs and expected facts. Freeze the v1 source and catalog hashes, CLI arguments and observations outside cleanup-prone iteration folders. Keep the actual failing examples visible.

| Skill under `skills/default/` | New observable result to require on the same prompt before and after |
| --- | --- |
| `subagent-model-router` | Security review without permission yields Hard, no Premium candidates, structured reasons and all alternatives. An allowlist with usage preserves the cheaper model's lower position. |
| `fan-out` | Two bounded lookups routed independently with exact Simple. No escalation on exhaustion. Distinguish an unlisted eligible worker from a known unavailable one. |
| `code-review` | Filter an exact hunk with a Simple minimum. Supply a consequential case that actually raises the floor to Hard. |
| `delegate-to-subagents` | Two rejected models lead to the third eligible entry, in order. Record the untouched JSON, actual model, effort and profile for each attempt. |
| `execplan-implement` | After its required range report, classify a bounded discovery child inside a difficult plan independently. Reuse only a worker with matching effort policy and profile. |

Create `scripts/tests/tooling/test_catalog_contract.py`. Its `--baseline` mode invokes v1 and passes only when it positively identifies the expected old decisions, ordinary controls still pass and the new behavior assertions fail for the named reasons. A crash, missing dependency or unrecognized flag alone cannot count. `--candidate DIR` runs the new requirements on the isolated bundle. `--compare DIR` checks both with an explicit difference list. The final no-argument suite checks only the published contract. Use real subprocesses from unrelated working directories. Exit 0 on the mode's expected outcome, 1 on mismatch, 2 for invalid invocation. See checks `red`, `route`, `catalog-evals` and `catalog`. Reproduce discrepancies before changing the policy.

For `old-skill-evidence` run the actual prompts on unchanged skills using Codex with Luna and the smallest discriminating trial per changed skill. Follow [evaluation guidance](../../../../skills/default/create-skill/references/validation.md) and [dispatch guidance](../../../codebase/subagent-dispatch.md). Use persistent synthetic sessions for native workers. Record prompt and fixture hashes, setup, model, parent trace, actual worker launch and failure evidence in the milestone receipt or its referenced artifact. Repair an inconclusive case and rerun it on old behavior before editing. Freeze the cases for `new-skill-evidence`. Use Copilot only for specifically required provider evidence. Check any additional changed skill the same way.

### 2. Isolate, migrate and compare

**candidate** builds the [routing and migration contract](tasks/candidate.md) under `scripts/tests/tooling/model_routing/candidate/`, mirroring the script and catalog layout. The public skill stays usable. **compare** runs `compare` against the original and candidate bundles with a fixed date and usage. Keep a small explicit `expected_deltas.json` of differences and reasons. Reconcile every model ID, ordered membership, effort, policy, restriction, price, source and retirement. Include the two commands above, blocked routes and the complete cases in the brief. Rerun conversion and compare bytes. Reject unexplained losses and unexpected old-file changes. A failed comparison only affects the isolated candidate.

### 3. Promote and migrate callers together

**promote** rechecks the pinned source hashes and `compare` first. Promote the reviewed script and JSON together in one isolated change with the following coordinated edits. Verify final bytes against the candidate. Remove the temporary converter, candidate copies and comparison-only scaffolding after recording evidence. Preserve durable behavioral cases, their independent expected values and the permanent no-argument contract suite. No intermediate mixed schema may be installed.

- Rewrite `R/SKILL.md` including current maintenance instructions, classification examples, exact selection, effort, copy-verbatim and failure handling. Replace automatic successor promotion with a reviewed suggestion. Preserve required runtime checks. Keep the same rubric available in the editor from the Python rules.
- Under `skills/default/` update `fan-out/SKILL.md` for exact Simple and local fallback, `code-review/SKILL.md` for minimum Simple, `delegate-to-subagents/SKILL.md` and `execplan-implement/references/assignment.md` for the four observations, full chain, restrictions and reuse. Preserve scheduling and the pre-dispatch range report. Update [the dispatch note](../../../codebase/subagent-dispatch.md).
- Update intentionally changed expectations in the five eval files, `R/scripts/test_route.py`, `R/evals/test_route.py`, `code-review/evals/README.md`, `grade_benchmark.py` and its test. For the filtering grader require the new minimum and keep evidence of actual filtering. Isolate fixed-order test samples from mutable catalog preferences. Preserve malformed input, negative controls, diagnostics and dispatch evidence. Account for every changed expectation by decision ID. Do not weaken failing tests or add tests solely for deletions.
- In `scripts/tests/orchestration/host_boundary.py` update `catalog_tier(model, floor=None) -> str | None` and `dispatch(case, args, started_ns, entered_ns) -> int` to interpret v2 memberships and validate each attempted pair against its returned entry. Use a separate reader for frozen v1 replays. Check `grade_events.py`, `test_w1.py`, `run_native_gate.py` and `test_native_gate.py` for old tier ranks, omitted effort and first-fallback assumptions. Keep frozen wording, hashes and actual historical runs intact. Add v2 controls for ordered later attempts, explicit versus omitted effort and rejected launches. Preserve the standalone copied pair and exact host profile checks.

Run `contract`, `catalog`, `route`, `catalog-evals`, `dispatch`, `execplan-caller` and `review-grader`. Replay the five frozen skill cases for `new-skill-evidence`, inspecting traces and outputs for the intended changes. The aggregate runner does not run live evaluations. If the switch fails, keep it private and correct it as a unit. Recover the old files together from the pinned revision in a separate clean checkout if needed. Never overwrite unrelated edits.

### 4. Build the maintainer experience

**local-server** implements the file and HTTP interface below, including a basic rendered catalog and disposable save tests. **board** implements the [visual and interaction brief](tasks/board.md). **simulate** finishes the pricing and simulation sections of that brief. Run `editor` and `contract` throughout. Check `help` without opening the browser. Verify `interaction` on saved and unsaved states. Keep UI verification independent of live prices.

### 5. Add source discovery

**updates** follows the [update brief](tasks/updates.md). Run `updates` and `editor` with fixtures, then `source-review` using real source reads. A source outage must leave the board usable. Record unavailable live evidence and retry it before claiming live compatibility.

### 6. Verify and hand off

**benchmark** creates the [permanent benchmark](tasks/benchmark.md). **integrate** confirms the four permanent offline suites each appear once in the registry. Document launch, offline operation, refresh, simulation, conflicts, test commands and reinstall implications in `scripts/README.md` and `brain/codebase/script-testing.md`. Verify `registry`, `suites`, `copy` and all four suites. In a clean checkout of the final revision run `aggregate` with prerequisites present, `catalog`, `contract` and the separately maintained `review-grader`. Record genuine failures and host-specific gaps separately.

For `final-evidence` use `verify-skills` in disposable homes. Verify an installed, offline route from an unrelated working directory, no editor dependencies or assets in the installed skill, and a repeat install with stable results. Repeat the board journey at desktop and phone widths, live and offline updates, save and reload, matched CLI results and benchmark controls on the final revision. If the target code changed after an earlier manual check, rerun that check. Include actual trial outcomes and costs or explicit measurement gaps. Missing controls or data preclude the corresponding performance claim.

All manual checks are executor-run observations, with no added owner approval or external scan. Each receipt links the exact tested commit, commands, host/browser versions, expected and observed outcomes, redacted evidence and dates. They expire with a change to the tested code tree. Use only the ExecPlan schema's receipt and closeout exclusions for equivalence. A later source refresh is a new observation. Leave a failed or unavailable check open and retain reproducible evidence for retry.

## Interfaces and Recovery

The [candidate brief](tasks/candidate.md) specifies the router. For `scripts/edit-model-catalog.py` implement `main(argv: list[str] | None = None) -> int`. Resolve repository files relative to the launcher. With no arguments bind an ephemeral port on `127.0.0.1` and open the default browser. `--no-open` prints the local URL for tests or manual launch. `--offline` disables remote checks. `-h/--help` does no normal work. Print diagnostics on stderr. Exit 0 on help or clean shutdown, 1 for operational failure, 2 for misuse, 130 on interruption. Close sockets and workers on exit. Never install anything on launch.

Use a fixed static allowlist under `scripts/model-catalog-editor/`. Keep browser requests same-origin. Validate Host and mutation Origin, require a per-launch random token on JSON POSTs, reject cross-origin access and oversized or malformed bodies, and render incoming strings as text. Never accept a path, shell argument or arbitrary fetch URL from the client. Do not expose repository listings or log tokens. The private editor endpoints return JSON.

| Method and path | Input and result |
| --- | --- |
| `GET /api/catalog` | Return the parsed catalog, SHA-256 of its original bytes as `revision`, validation issues and the classification rubric. |
| `POST /api/preview` | Accept `{draft, request?, usage?}`. Return validation issues by field, effective prices and optional exact router output. No side effects. |
| `POST /api/save` | Accept `{draft, revision}`. Revalidate, compare the saved revision and return the new catalog and revision on success. |
| `GET /api/preferences` and `POST /api/preferences` | Read or replace only the local theme, comparison mode and workload. Return the normalized preferences. |
| `GET /api/updates` and `POST /api/updates` | Read source status or request `{action: "refresh"}`, `{action: "compare", base, draft}` or `{action: "dismiss", fingerprints: [...]}`. Return source status and suggestions. Compare against cached facts locally. See the update brief. |

Use 400 for malformed requests, 403 for denied origins or tokens, 409 for stale content, 422 with field errors for invalid saves and 5xx for operational errors. Never clear the draft on failure. For invalid source files present a read-only diagnostic and reload after repair. Defer local preferences and cache state to a per-user application directory outside the repository, keyed by checkout. An ephemeral port may change between sessions. Never persist an access token or silently restore a draft over different source bytes.

Serialize saves across editor processes for this checkout with an OS-backed lock. Under the lock reread and compare the base hash, reject links or nonregular targets, serialize deterministic UTF-8 JSON with ordered arrays, validate those exact bytes, and use a flushed same-directory temporary file and atomic replacement preserving permissions. Recheck the target just before replacement. Skip identical writes. Clean up owned temporaries and release locks on errors. Report any uncertain post-replacement state by rereading the file. Uncoordinated external writers can still race a final rename. On a detected conflict show the diff and allow reload or explicit reconciliation against the new base. Test two tabs, two processes, outside edits, partial writes, identical retries and simulated interruption. Only this action writes the real catalog after migration.

## Outcomes and Durable Lessons

Planning and prototype review are complete. The current CLI passed catalog validation. The two sample v1 routes above were observed. The prototype passed exploratory browser checks from 320 to 1440 pixels, including copy, reorder, simulation and local save. These results cover demo interactions only. Implementation, matched live evaluations, final browser checks and installation evidence are pending. At closeout compare the saved route with the original user journey, list gaps, and link any enduring findings moved into maintained guidance before archiving.
