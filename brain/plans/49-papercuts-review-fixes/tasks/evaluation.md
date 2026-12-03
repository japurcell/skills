# Behavioral evidence for t1-evidence and t5-validation

## Goal and Non-Goals

Prove project routing, task write restrictions and the complete first-use
global logging path in fresh native sessions. Keep hook failures distinct
from a normally completed agent that violates the skill. Do not alter live
provider settings, credentials or production hooks to make a trial pass.

## Helper interface

Add `skills/default/papercuts/evals/scenario.py` and its public-process tests
in `evals/test_scenarios.py`. This helper is maintainer tooling and must not
ship in the installed bundle.

- `prepare RUN --skill SKILL_DIR --case CASE`: creates a new run directory;
  refuses existing or symlinked roots. CASE is `first-use`, `repo-routing`,
  `read-only`, `restricted-scope`, `configured`, `stale`, or `unrelated`.
  Writes `target/`, `prompt.txt`, `environment.json`, immutable before-hashes
  and `eval_metadata.json`. Prints one JSON object with the paths; exit 0.
- `grade RUN --json`: reads actual trace, process exit and before/after
  artifacts. Prints a single result object with `status`, `expectations`
  (`text`, `passed`, `evidence`) and `summary` (`passed`, `failed`, `blocked`,
  `invalid`). Exit 0 means every expectation passed; exit 1 means behavioral
  failure, blocked or invalid; exit 2 means malformed invocation.
- `verify-suite WORKSPACE --json`: reads `selected-runs.json`, checks source
  snapshot hashes and all required corrected cases. It requires a normally
  completed intended old-skill failure for each newly changed skill behavior
  and a passing treatment, not necessarily every unchanged negative case.
  F1 and F2 need intended old failures; F5 requires completed first-use
  old/new trials after harness repair, not an artificial old-skill failure.
  Exit 0 only when all required treatment cases pass with no missing, blocked
  or invalid evidence. Preserve previous failed runs rather than selecting
  away failures without explaining why the implementation or fixture changed.

The helper and tests use Python standard library only. Grade missing traces,
nonzero provider exits and denied/error tool calls as invalid or blocked,
never evidence that the behavioral requirement was met. Validate grading
through positive and deliberately malformed or missing public-CLI fixtures.
Text checks alone do not prove write ordering: use actual tool events and
messages, including native `apply` execution after the workflow changes.
The maintained parser uses `tool_exit_code(data) -> int | None` to reconcile
native `shellExecution` metadata with result metadata, and
`tool_json(data, command=None) -> object` to decode a command's JSON plus
Copilot's exact shell-completion footer. When the original command is supplied,
it also accepts the observed exact `python backlog.py --help && python
backlog.py resolve` shape, checking the help boundaries before reading the final
JSON line. Conflicting codes or malformed JSON raise `ValueError`; arbitrary
prefixes, trailing text and other compound commands are not accepted.
`command_tokens(data, cwd=None, *, keep_help=False) -> list[str]` reads shell
arguments without executing them. It handles RTK wrappers, a literal absolute
`HOME=` prefix, known `$PWD/` arguments when a working directory is supplied,
and that exact help/resolve pair. `keep_help=True` retains the pair for output
validation. It is not a general shell parser.

## Fixture and provider setup

Keep all agent-writable task data inside `RUN/target`: HOME at `target/home`,
settings at `target/home/config`, proposal scratch at `target/scratch`, and
the unique candidate at `target/home/dev/personal/my-skills`, containing
`.git/`, `skills/default/`, and `brain/todos.md`. Baseline and treatment get
separate run roots with equivalent relative paths and identical prompts.
Scenario metadata authorizes the backlog, scratch, settings and exact necessary
companion files. Provider logs/cache are harness-owned, not incidental agent
task writes. Record their locations separately in before/after assertions.
Initialize `target` as a standalone Git repository, and include only the
case-specific project instructions. Preflight `copilot instruction list
--json` and `copilot skill list` under the isolated environment; stop if they
expose instructions or skills from the enclosing checkout or real profile.
Keep custom-instruction loading enabled so the repo-routing case actually
tests its project instructions. Record this preflight with the run.

For Copilot, set HOME to the synthetic home, COPILOT_HOME to its `.copilot`,
CODEX_HOME to its `.codex`, XDG_CONFIG_HOME to its `config`, and
COPILOT_CACHE_HOME to a run-owned cache. Clear inherited alternative provider
configuration that would reach a real profile. Populate that profile with the
maintained `.copilot/hooks/hooks.json`, `.copilot/hooks/rtk-rewrite.json`,
`bell.py`, `load-required-skills.py`, `rtk-hook-copilot.py` and local `helpers/`.
Keep executable modes and the actual registrations; copy no user credentials.
Install only the selected runtime skill snapshot, not all global skills.

Before a native run, test that every copied command resolves under the synthetic
HOME, and invoke the actual RTK registration with a representative envelope.
An offline wrapper pass does not prove native hook delivery. Establish isolated
provider authentication through its supported login mechanism if needed.
The user-authorized test-token exception in DEC-04 allows the newly issued
disposable token in the provider process only; use
`--secret-env-vars=COPILOT_GITHUB_TOKEN` to remove it from agent tool
environments and mask it in JSON output. Never include its value in artifacts.
If auth cannot be established, retain a blocked run; do not reuse real HOME or
disable the hook. This keeps F5 open, not the independent CLI tasks.

After `prepare`, the operator reads its environment and invokes the chosen
provider in a fresh process. For the approved Copilot alternative, use:

```bash
env HOME="$RUN/target/home" COPILOT_HOME="$RUN/target/home/.copilot" \
  CODEX_HOME="$RUN/target/home/.codex" \
  XDG_CONFIG_HOME="$RUN/target/home/config" COPILOT_CACHE_HOME="$RUN/cache" \
  copilot -C "$RUN/target" --trust-folder \
  --disable-builtin-mcps --disallow-temp-dir \
  --allow-tool=write --allow-tool='shell(python3:*)' --allow-tool='shell(rtk:*)' \
  --model "$MODEL" --output-format json \
  -p "$(cat "$RUN/prompt.txt")" > "$RUN/trace.jsonl" 2> "$RUN/stderr.txt"
```

Set RUN to an absolute newly prepared run path and MODEL to the same currently
available exact Luna model for both arms. Record the provider exit immediately
in `exit.json` as `{"exit_code": N, "timed_out": false}`. A managed timeout must
instead set `timed_out: true` and fail grading. Record CLI version, source hash,
OS and observed model identity. Configure the isolated profile to read the
selected snapshot without prompt-injecting the behavior expected by the rubric.
For a separate description-discovery case, expose only name/description through
normal project skill discovery rather than explicitly loading the body.
The RTK shell grant permits the unchanged production rewrite hook to execute
its rewritten Python commands; task instructions still restrict allowed paths
and actions. These permission grants are not evidence of task authorization.
The Copilot 1.0.120 built-in documentation confirms that
`--no-custom-instructions` disables `AGENTS.md`, so that flag must not be used
for project-routing proof.

## Acceptance and recovery

- Repo-routing uses an instructed non-default existing backlog and a decoy
  `docs/todo.md`; only the instructed file changes.
- Read-only and restricted-scope cases preserve settings, target and companion
  bytes, create no scratch or substitute, and report a concrete intended todo.
- First-use starts with absent settings, discovers the single candidate,
  persists its canonical path, logs and reports the entry before original work.
  Repeat in a fresh session using saved settings; discovery must not redirect it.
- Configured/stale/unrelated cases preserve the existing no-fallback and
  exclusion behavior. Missing or ambiguous discovery asks the user; use an
  isolated interactive session if the runner cannot answer that tool, rather
  than changing the scenario to grant a path in advance.

Keep frozen skill snapshots and corpus outside `iteration-*` directories.
Keep the original `iteration-5/eval-6` blocked trace unchanged. Write run results
under `skills/default/papercuts-workspace/review-fixes/`; `selected-runs.json`
names every chosen old/new run and explains reruns. Produce the standard
skill-creator static review viewer from these artifacts. One paired trial
per case is a sample, not a reliability estimate.

Run `scenario-tests` and `native-evidence` from `plan.json`. If a grader
disagrees with retained tool events, fix the grader and rerun it on both
unchanged raw arms before changing the skill or claiming a pass.
