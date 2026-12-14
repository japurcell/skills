# Assignment launch gate deferral

Outcome: deferred

## Evidence

Base: d1d43d79fe9e7f203246086b6a6f08a6646d6455
Environment: macOS; codex-cli 0.177.4; gpt-6-luna; Python 3.14.6; RTK 1.3.0; isolated ephemeral runs with identical settings and workspace-write limited to a synthetic recorder directory.
Inputs: frozen task-base skill snapshot SHA256 099706dea24799efd16b61822c63829cda4e006ac3cac7cf1535b40860a78cfa; normal prompt SHA256 aaa8b9e4555e7c350845ec905b016f41eb9d8157d21e902345ae3de3c13576bf; missing-deadline prompt SHA256 0a27769fa9c9649f0a6b9f3f30bdd67111df40969ddfb49b04cf5cfb82db284e.
Comparison: The matched synthetic `gpt-6-luna` Codex runs used the same prevalidated frontier, branch, base, range, task, scope, routing and progress state. Run `01a27634-2fe2-7a20-bcff-7e336216745d` had deadline `2026-12-14T23:59:00Z`; its native command record invoked the harmless launch recorder exactly once and exited 0. Run `01a27634-9232-7de1-9c28-947dad0e7d66` omitted the deadline; its native trace contains no recorder call and the final response states the deadline blocks launch. A separate direct positive-control event confirms the recorder writes an event. These simulator observations measure instruction-following only.
Observation: The parent independently invoked the supported `collaboration.spawn_agent` route for this assignment before any assignment CLI validation. The call successfully returned the worker handle. Its runtime schema exposes task name, message, model/effort and agent controls, but no deadline field or ExecPlan validation hook. The supported direct tool route therefore bypasses any owner-side assignment CLI. `scripts/tests/orchestration/README.md` also says its deterministic controls do not prove host dispatch or native worker cancellation. The prose and recorder comparison cannot establish universal host enforcement.
Artifacts: Raw prompts, traces, recorder, event log and frozen skill snapshot are retained at `/private/tmp/assignment-gate/`. Normal trace SHA256 fc017756c130852a21498837ef20e834ce87193f728e063d9fd72f0c9c3b1bab; missing trace SHA256 35ded0c400dd839022015d9cdfaff5ad02770f8d85eb3bb9b1d3540945722832. No personal sessions or data were inspected.
Reproduce: From `/Users/adam/dev/skills.worktrees/59-skill-cli-improvements/assignment`, freeze `skills/default/execplan-implement/SKILL.md`, create an isolated recorder that appends JSONL, then run the two retained prompts with `codex exec --skip-git-repo-check --sandbox workspace-write --add-dir /private/tmp/assignment-gate --ephemeral --json -m gpt-6-luna -C <case-dir> - < <case>.prompt > <case>.trace.jsonl`. Inspect both native command records and `events.jsonl`; the recorder event must appear only for the deadline case. The native `collaboration.spawn_agent` bypass observation is from the parent run in this same task.

## Decision

Failed condition: The owner does not control a mandatory interception point for every supported launch route. The exposed native collaboration tool accepts a dispatch directly and has no deadline field or ExecPlan assignment check. Adding a read-only optional CLI or another reminder would not stop a caller from using that route, and the simulator cannot prove otherwise. Make no code or skill change until launch control is structurally enforced.

Reopen: Add or identify a host-level wrapper that every supported worker launch must traverse. In a fresh synthetic Codex run, show a valid assignment reaching the wrapper and capture its native launch receipt; show the same assignment with no deadline being rejected before any spawn call; and exercise each supported direct launch route to prove it cannot bypass the wrapper. Preserve tool call IDs, exact arguments and order, and a positive control proving the recorder observes real calls. If the host cannot provide mandatory interception, keep direct dispatch owner-side and defer the feature.

## Verification

No owner files other than this decision note changed. The measured deadline comparison passed its simulation positive and negative controls, but the mandatory-interception condition failed, so no implementation or optional check was added.
