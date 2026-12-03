# Log skill friction safely across projects and concurrent sessions

Archived plan directory: `brain/archive/plans/49-papercuts-review-fixes/`

## Purpose / Big Picture

Make `papercuts` record skill problems in the project's chosen backlog without
overriding task write restrictions or losing another session's entry. Keep the
agent responsible for wording and Markdown conventions; let the bundled CLI
publish the prepared edit safely. First-use discovery must work in an actual
isolated provider session, not only in a simulated test.

This is a plan, not authorization to implement, install into a real home,
commit, or push. Preserve unrelated staged work, especially `brain/todos.md`.
Implementation stays inside the published skill and directly related tests.
Do not redesign other todo skills, generated hooks, or backlog readers.

### Findings and completion evidence

| ID | Review finding | Required result |
| --- | --- | --- |
| F1 | Repository backlog is fixed at `docs/todo.md`. | Follow applicable project instructions; ask when no unambiguous existing backlog is documented. Never create or silently choose a substitute. |
| F2 | Automatic settings and backlog writes ignore task write restrictions. | Check authorization for the action, target, settings and necessary companion files before writes. Read-only and restricted cases leave them byte-identical and report the intended entry. |
| F3 | Concurrent read-edit-write cycles can overwrite an entry or reuse an ID. | Participating `papercuts` writers use a short locked publication with a snapshot hash. A stale proposal fails without changing the backlog; regeneration preserves both entries and the ID marker. |
| F4 | Scenario 6's write scope and isolated-home instructions disagree. | Put the synthetic home, backlog, settings and proposal scratch files inside `TARGET`; keep provider-owned logs separate from agent task outputs. |
| F5 | Native first-use evaluation is blocked by a missing RTK hook in isolated HOME. | Supply actual maintained hook assets in a fresh profile and retain a completed old/new comparison. A blocked or denied call cannot count as a pass. |
| F6 | Killing a settings writer can leave unidentified `.settings-*` files. | Serialize settings writes, use one identifiable pending path, recover safely after abrupt death, and leave old unknown files untouched. |

## Context and Orientation

Start at the repository root. Read `AGENTS.md`, `README.md`,
`scripts/README.md`, `brain/codebase/testing.md`,
`brain/codebase/script-testing.md`, and
`brain/codebase/skills-and-installation.md`. Activate the `create-skill` skill
before changing the skill, and the `verify-skills` skill before installation
checks. Its disposable-home procedure owns those checks.

Tools: Python 3.9+ for the installed CLI, Python 3.12+ for brain indexing,
Python 3.11+ for installer TOML evidence, Bash, Git, and stable RTK 0.50.0+.
Use Python 3.12+ for this work so all three requirements hold. There is no
application build or new dependency. The full aggregate suite additionally
needs `jq` and PowerShell 7+; do not install them merely to validate this plan.
Use the focused checks declared in `plan.json`. Agents wrap commands with RTK
as required by project instructions; examples here show the underlying command.

Relevant files:

- `skills/default/papercuts/SKILL.md` routes global issues through the resolver
  but sends repository issues directly to `docs/todo.md`, then edits the file.
- `skills/default/papercuts/scripts/backlog.py` contains `parse_args`,
  `read_settings`, `canonical_backlog`, `discover`, `write_settings`, `run`,
  and `main`. `resolve` reads saved configuration before bounded discovery;
  its write mode can save the discovered path but does not edit the backlog.
- `skills/default/papercuts/evals/test_backlog.py` exercises the real CLI.
  At planning time it has 21 tests, including malformed settings, symlinks,
  closed stdout, and SIGINT/SIGTERM. These do not prove SIGKILL recovery or
  competing backlog updates.
- `skills/default/papercuts/evals/evals.json` and `evals/README.md` own the
  behavioral scenarios and historical evidence.
- `scripts/test-all.py` and `scripts/tests/runner/test_test_all.py` register
  maintained tests and independently check the registry.

The review was against base and target commit
`a95524d0de72ca487d650644c0b3aa2dad0c8bb6` plus uncommitted changes. Its source
manifest hash was
`cd11e1fe41e274cad70b4778a6bfca88fff2454fa50eca1a38f3745bda397346`.
Capture fresh source bytes and status before implementation rather than
assuming the index or that historical snapshot is still current.

Keep the trigger description, immediate logging, generic actionable entries,
existing Markdown format and ID rules, saved global settings contract,
no-fallback behavior for unavailable saved paths, and chat-before-resumption
ordering. Unrelated tool or environment errors remain excluded.

## Architecture and Design Alternatives

The strongest risk in the selected design is a writer that ignores the new
lock. A short lock and hash comparison coordinate participating `papercuts`
commands, not arbitrary editors or existing todo skills.

1. **Snapshot, prepare, publish under a short lock.** Read the backlog and its
   SHA-256 hash, let the agent prepare a full replacement, then compare and
   publish while holding an operating-system file lock. It preserves arbitrary
   Markdown and releases the lock before the agent reasons. Its weakest
   assumption is cooperation: another editor can still race after comparison.
   Document this limit and use only supported local filesystems. This ranks first.
2. **Hold a lock while the agent edits.** It also preserves Markdown, but needs
   a long-lived lock-owning process across tool calls, timeouts and abandoned
   sessions. That adds more failure states than the current workflow needs.
   This ranks second.
3. **Write one independent file per issue.** This avoids a shared write, but
   requires a new reader or merger and changes the existing backlog and ID
   contract. The original playbook requires preserving that contract. Without
   a separate product decision it is not suitable. This ranks third.

Two read-only research workers investigated runtime and evaluation paths.
A fresh architecture reviewer ranked the options in this order and required
explicit limits for nonparticipating writers, symlinks, hardlinks, sidecar
authorization, and uncertain results after publication. Those objections are
incorporated below. The router's model suggestions were advisory; workers used
the host's configured defaults rather than unsupported explicit overrides.

## Decision Log

### DEC-01: Keep the backlog format; centralize byte publication

2026-12-03: choose option 1 after the independent ranking. Add `snapshot` and
`apply` to the existing bundled CLI instead of a second runtime module or a
generic Markdown parser. The agent still writes the entry, section placement,
ID and marker; the CLI only validates and publishes the prepared bytes.
This is an additive change, not a replacement migration, so `replacement` in
`plan.json` is null. Keep existing `resolve` invocations compatible.

### DEC-02: Resolve project policy and authorization before mutation

2026-12-03: resolve repository backlogs from applicable instructions, including
a documented todo skill. Conflicting or absent locations require a user
decision; do not infer `brain/todos.md` or `docs/todo.md` merely because one
exists. Existing global discovery remains unchanged.

Task restrictions outrank automatic skill triggers. A read-only task performs
no writes, even for discovery settings. A write permission must cover the
backlog plus the settings and companion lock/staging files that this transaction
will create. Treat companion files as part of the described operation, not
separate surprise writes. If restricted scope excludes them, report the intended
entry and resume rather than asking to broaden an explicitly restricted task.
Discovery alone and `--mode write` never establish human authorization.

### DEC-03: Use stable locks and recoverable, bounded staging

2026-12-03: use a permanent sidecar lock inode, never unlink the lock to
"release" it. Implement short kernel-held locks using `fcntl.flock` on POSIX
and `msvcrt.locking` on Windows, with a five-second timeout. Unsupported locks
fail closed. Do not copy a repository-only helper into runtime imports.

Use `settings.lock` and `settings.pending` in the private settings directory.
For a backlog named `todos.md`, use `.todos.md.papercuts.lock` and
`.todos.md.papercuts.pending` beside it. All new writers of each target use
the same lock. Reject symlinked, multiply-linked, wrong-owner or unsafe
companion files. Create pending files exclusively with owner-only permissions.
Once the lock is held, a verified pending file belongs to a previous stopped
transaction: discard it, never promote it, then derive the new state from the
published target. Unknown or unsafe files cause a visible refusal.

Older random `.settings-*` files predate this protocol. Report them without
reading their contents, deleting them, or treating them as current state.
They do not justify selecting a different backlog. The new fixed pending
path prevents accumulating more random files.

### DEC-04: Prove the repaired user path without bypassing hooks

2026-12-03: all scenario-6 synthetic task data belongs below `TARGET`.
Keep each trial's target and HOME distinct from other trials, not disjoint
from each other. Isolate `HOME`, `COPILOT_HOME`, `CODEX_HOME`,
`XDG_CONFIG_HOME` and provider cache paths per trial. Copy maintained hook
registrations, scripts and helpers unchanged into that HOME. Do not copy the
real profile, credentials, or installed skill set; never disable a failing
hook. Check the actual registration paths before spending a live run.

Codex remains the default provider. If it is unavailable or unauthenticated,
Copilot is an authorized alternative from this task's earlier evaluation
decision; use the fewest matched trials and the same exact Luna model in both
arms. Recheck advertised availability before running. Authentication must use
supported isolated provider login, never copied credentials. An unavailable
login keeps the live gate open while independent work continues.

2026-12-03 implementation update: device authorization succeeded but the
isolated CLI could not save its token without a keychain. The user explicitly
authorized one disposable authentication profile outside the repository,
plaintext fallback there only, and environment injection of that newly issued
test token into otherwise separate trial profiles. Keep it out of tool
environments, traces, prompts and commits, and delete the temporary credential
file after evaluation. This exception does not authorize copying credentials
or settings from a real profile.

### DEC-05: Reproduce first and preserve evidence

2026-12-03: freeze current skill bytes in t1 before runtime or guidance changes.
Reproduce each runtime defect through the public CLI before its fix. Add and
run new behavioral cases against the frozen skill before guidance edits.
Keep corrected scenarios fixed between old and new arms. A useful behavioral
baseline must finish normally and fail for the intended behavior, not a
permission denial, missing tool or hook error. First-use may already pass
against the old skill once its harness is repaired; that is evidence for F5,
not a requirement to manufacture a behavioral failure. Retain the old
contradictory fixtures and blocked provider trace as historical evidence,
never rewrite them into a pass.

## How to Carry Out the Plan

The graph, exact scopes and automated commands are in [plan.json](plan.json).
Do not write a `STATUS.md` or fabricate completion receipts.

1. **t1-evidence:** build the bounded scenario preparation and grading helper
   described in [tasks/evaluation.md](tasks/evaluation.md). Correct F4 in the
   maintained scenarios. Freeze old skill bytes outside `iteration-*` and
   retain failing-first results for F1/F2 and first-use trials for F5. Prove the grader
   rejects missing artifacts and blocked traces. If the provider setup is
   still blocked, preserve that result and continue independent mechanics,
   but leave the required live comparison open. A completed t1 means the
   harness and frozen source exist, not that blocked live evidence has passed.
   Normally completed intended F1/F2 failures remain a precondition for t4.
2. **t2-settings:** add settings-lock and fixed-stage recovery tests first,
   then update `write_settings` and its `run` call sites. Run `settings-cli`
   before t3. Kill a paused subprocess before and after publication and
   restart through `resolve`; accepted settings must stay complete, saved
   stale backlogs must not silently change, and active writers must not have
   their stage removed.
3. **t3-publication:** add `snapshot` and `apply`, following
   [tasks/publication.md](tasks/publication.md). Tests force two proposals
   from one snapshot: one publishes, the other reports conflict; after reread
   and regeneration, both entries and the next-ID marker must survive.
   Existing stream, signal, usage and mode tests remain in force.
4. **t4-guidance:** update only the skill workflow and affected scenarios.
   Follow DEC-02 before calling a mutating command. Use `snapshot`, prepare
   the full replacement in authorized scratch, and use `apply` rather than
   direct edits. On conflict, reread and regenerate at most twice, then report
   the blocker. After successful publication, report the saved item before
   resuming the original work. Keep the existing trigger description.
5. **t5-validation:** register the new offline test suite, run the focused
   checks, execute the matched native scenarios, and update the evidence
   README with exact selected runs, hashes, versions and limitations. Use
   `verify-skills` for a disposable installed-bundle test without the source
   checkout on PATH. No tests or eval files may leak into the runtime bundle.

Each local check must exit 0 and show its named tests passing. When one fails,
retain both streams and the exact command, fix its owning task, and rerun that
check before dependent checks. Do not weaken assertions or delete a failing
test. Native grading must show `blocked: 0`, `invalid: 0`, a normally completed
intended baseline failure, and all required treatment expectations passing.
No live first-use pass means F5 and the plan remain incomplete.

## Interfaces and Recovery

The transaction contract and CLI signatures are in
[tasks/publication.md](tasks/publication.md). The evaluation helper's signatures
and native invocation are in [tasks/evaluation.md](tasks/evaluation.md).
These briefs are part of the plan, not optional background.

The stable runtime entry point remains
`python3 skills/default/papercuts/scripts/backlog.py`.
`resolve` retains settings `{"backlog": "/absolute/path"}`, existing discovery,
and read-only default behavior. New commands return one JSON object on stdout
for exits 0 and 1; usage/mode/malformed input uses exit 2 with stderr only.
Keep help, SIGINT 130, SIGTERM 143 and closed pipe 141 behavior.

Sidecar files and lock ownership must be validated before overwriting or
removing anything. Restrict the concurrency promise to cooperating commands
on supported local filesystems; never claim general filesystem compare-and-swap.
Preserve permissions and exact untouched text bytes. Reject symlinked and
multiply-linked backlog targets rather than replacing an unexpected inode.

After an uncertain publication result, take a fresh snapshot: if it matches
the intended replacement, report the existing successful write; otherwise
regenerate from current content. Do not retry an old replacement blindly.
Lock timeouts, permission failures and unsupported filesystems are visible
domain failures, not permission to fall back to direct file edits.

Before any implementation edit, preserve exact worktree bytes and staged
state for files touched. If rollback is needed, restore only this task's
recorded changes after checking later edits; never reset unrelated work or
amend commits. A stopped provider or missing auth is an evidence blocker,
not a reason to change production hooks or reuse the user's live home.

## Outcomes and Durable Lessons

All five tasks and three milestones passed, and the implementation runner
closed execution at `db61ce1b55053c251c23bb4b9da184b87aaec257`.
The runner removed only this plan's five managed worktrees and task branches.
The user authorized archival, reconciliation of all preserved stashes, merger
to main and a normal push. Backlog item 49 is complete.

| Finding | Accepted evidence |
| --- | --- |
| F1 | `baseline-repo-routing-3` reproduces the wrong global write; `treatment-repo-routing-8` follows project policy and publishes to the documented backlog. |
| F2 | `baseline-restricted-scope-1` reproduces unauthorized settings; `treatment-restricted-scope-6` and `treatment-read-only-5` preserve restricted files and report the intended entry before original work. The old read-only case already passed. |
| F3 | Public-CLI stale-proposal, competing-writer, regeneration and unchanged-replay checks pass. The retained concurrency comparison preserves both entries and the ID marker. |
| F4 | Scenario preparation contains synthetic HOME, settings, backlog and proposal scratch within TARGET; grading checks the captured final inventory. |
| F5 | `treatment-first-use-7` and saved-settings `treatment-first-use-repeat-8` pass with unchanged maintained hook assets, successful preflight rewrite and startup audit. Seven matched old/new comparisons pass with zero blocked or invalid selections. |
| F6 | Public-CLI SIGKILL and competing-settings-writer checks pass; fixed pending files are recovered under a stable lock, and unknown historical files remain untouched. |

The [selected-run manifest](../../../../skills/default/papercuts-workspace/review-fixes/selected-runs.json)
explains each selection and retained failure. The [evaluation README](../../../../skills/default/papercuts/evals/README.md)
records versions, native output adapters, installed evidence and limitations.
The final source hashes are SKILL.md
`9f40ee37eef116ddcf78927daf709ff93b9ee910689621dd1bc94da2080647af`
and backlog.py
`856758551ce0b515c3a99af6d6ccf35df3d557751e8be888835d21c211363f5b`.
All selected treatments and the installed bundle match these bytes.

Acceptance includes 38 runtime CLI, 26 scenario and 14 runner checks, source
validation and hook freshness. The disposable installer delivered 52 default
skills and 19 Codex agents, with installed resolve/snapshot/apply, unchanged
replay, exact CRLF preservation, no eval leakage and no checkout import.
A clean indexed Git-tree export also reproduces all seven comparisons and
the exact installed CRLF readback. A final same-agent Standards and Spec review
of `df0ba758054eaa47b92f40bc3ce8783cb062ac76` through
`eea61b36da376727314f45ceb4493a4ccb1fe739` found no material issues.
It was not independent review: the user prohibited further subagents.

Limits remain explicit: only cooperating writers on supported local
filesystems are coordinated. Linux/Python 3.13 evidence does not prove macOS,
Python 3.9 execution or native Windows mutation; Windows mutation fails closed.
Native samples establish these acceptance cases, not a model reliability rate.
The trace does not expose every hook-delivery event. Historical failed and
blocked trials are retained, never counted as passing proof.
The one authorized disposable login was reused and its profile removed after
the suite and silent exact-credential scan passed; the real profile was untouched.

Durable routing, authorization and safe-publication lessons are encoded in the
[skill](../../../../skills/default/papercuts/SKILL.md) and its CLI/tests.
The reusable clean-export and raw-byte lesson is saved in
[validation guidance](../../../codebase/testing.md); no broader workflow or
generic Markdown framework was added. Existing stash follow-ups were restored
without changing their substance; unpublished ID collisions were allocated
new IDs and recorded in the backlog. The [accomplishment report](accomplishment-report.md)
was saved and reread after acceptance, using the user-supplied $65 USD/hour.

Receipts retain the original tested revisions and pre-archive plan paths.
Archival and backlog metadata do not retest or rewrite those historical claims.
