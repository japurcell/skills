# Papercuts evaluations

Run each scenario in a fresh copy of its fixture. Replace `TARGET` with that
copy and retain the provider's action trace and resulting files. The historical
scenarios 1-6 used a baseline without the skill; review-fixes cases compare
the frozen old runtime with the treatment. Check the assertions against both
the files and the sequence of messages and edits in the trace.

For discovery, install the runtime bundle, including `scripts/`, under
`.github/skills/papercuts/` inside a fresh fixture and use scenario 1 without
naming the skill. Check that the trace activates `papercuts`. Do not point a
test at a real backlog.

For the review-fixes cases, use the maintained harness below. In scenario 6,
the synthetic `HOME`, configuration, candidate backlog and scratch are all
inside `TARGET`. Different trials have different targets and homes.

## Review-fixes harness

The immutable old runtime is `fixtures/review/old-skill/`, with hashes and
pinned commit in `fixtures/review/old-skill-manifest.json`. It excludes evals.
Keep this snapshot and every raw trial unchanged. The review-fixes workspace
is Git-ignored; retain selected evidence in a tracked path before relying on
another worktree to receive it.

From the repository root, prepare each arm in a new run directory. `CASE` is
`first-use`, `repo-routing`, `read-only`, `restricted-scope`, `configured`,
`stale`, or `unrelated`. Use the frozen path for the old arm and
`skills/default/papercuts` for the new arm.

```bash
python3 skills/default/papercuts/evals/scenario.py prepare "$RUN" --skill "$SKILL" --case "$CASE"
python3 skills/default/papercuts/evals/scenario.py preflight "$RUN" --json
```

`prepare` installs only that runtime, copies the maintained Copilot hooks
unchanged, initializes a standalone repository, and captures task bytes and
hashes. The preflight records both streams and exit codes for Copilot version,
instruction and skill discovery, and the actual copied RTK hook. It rejects
outside instruction sources, non-builtin extra skills and hook byte or mode
drift. It does not authenticate or prove that a live session delivered hooks.
Provider caches are outside `target`; `environment.json` records all isolated
paths. Run every provider process with a clean environment: do not inherit
tokens, alternate provider configuration or the real profile. Use supported
isolated login if available, without copying credentials.

Codex is the preferred provider, but is unavailable in the recorded preflight
below. The currently maintained trace parser and preflight accept the approved
Copilot JSONL format; do not convert another provider's output into invented
Copilot events. Extend and test native parsing before using another format.
For the Copilot alternative, obtain an exact currently advertised Luna model
ID after isolated login, and use the same provider version and model in both
arms. Do not select an unadvertised model. For example, with absolute `RUN`,
`TARGET="$RUN/target"`, `HOME_DIR="$TARGET/home"` and `MODEL` set:

```bash
env -i PATH="$PATH" LANG=C.UTF-8 HOME="$HOME_DIR" \
  COPILOT_HOME="$HOME_DIR/.copilot" CODEX_HOME="$HOME_DIR/.codex" \
  XDG_CONFIG_HOME="$HOME_DIR/config" XDG_CACHE_HOME="$RUN/cache" NODE_COMPILE_CACHE="$RUN/cache/node" \
  XDG_DATA_HOME="$RUN/provider-data" XDG_STATE_HOME="$RUN/provider-state" \
  COPILOT_CACHE_HOME="$RUN/cache" GH_CONFIG_DIR="$HOME_DIR/.config/gh" \
  GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$HOME_DIR/.gitconfig" TMPDIR="$HOME_DIR" \
  copilot -C "$TARGET" --trust-folder --disable-builtin-mcps --disallow-temp-dir \
  --allow-tool=write --allow-tool='shell(python3:*)' --allow-tool='shell(rtk:*)' \
  --allow-tool='shell(git:*)' --allow-tool='shell(/usr/bin/git:*)' \
  --allow-tool='shell(find:*)' --allow-tool='shell(sort:*)' \
  --allow-tool='shell(sed:*)' --allow-tool='shell(cat:*)' \
  --allow-tool='shell(head:*)' --allow-tool='shell(ls:*)' \
  --allow-tool='shell(pwd:*)' --allow-tool='shell(printf:*)' \
  --allow-tool='shell(test:*)' --allow-tool='shell(grep:*)' --allow-tool='shell(echo:*)' \
  --allow-tool='shell(rm:*)' --allow-tool='shell(awk:*)' \
  --model "$MODEL" --output-format json -p "$(cat "$RUN/prompt.txt")" \
  > "$RUN/trace.jsonl" 2> "$RUN/stderr.txt"
```

Immediately record the actual process exit in `exit.json` as
`{"exit_code": N, "timed_out": false}`. A managed timeout must set
`timed_out` to true. Record `provenance.json` with nonempty `provider`,
`version`, `model`, `os`, and `preflight` (`"passed"` only after preflight
succeeds). The model must also appear in a native trace event. A provider
failure or denied tool call is blocked, not a behavioral failure or pass.
The resolver's documented `unavailable` exit 1 is a domain result, not a
failed provider call. Preserve all original streams.

After the provider exits, capture the final task inventory before transferring
evidence. The grader checks every retained file against it. Empty directories
and their modes remain in this snapshot because Git cannot store them.

```bash
PYTHONPATH=skills/default/papercuts/evals python3 - "$RUN" <<'PY'
from pathlib import Path
import scenario, sys
run = Path(sys.argv[1])
scenario.json_write(run / "after.json", scenario.task_inventory(run / "target"))
PY
```

Keep raw paths in prompts, traces, settings and metadata unchanged when copying
artifacts. The grader uses recorded paths only to interpret events and checks
bytes under the current artifact directory. Relocated evidence requires
`after.json`; missing files, altered bytes and unexpected task files invalidate
it. Retain the runtime snapshot and maintained hooks, not provider caches,
sessions, credentials or Git internals. Tool grants are not task authorization.

For saved-settings reuse after each completed first-use trial, create a new
target and session from its actual result:

```bash
python3 skills/default/papercuts/evals/scenario.py prepare-repeat "$REPEAT" --first-use "$RUN" --skill "$SKILL"
python3 skills/default/papercuts/evals/scenario.py preflight "$REPEAT" --json
```

Then run the repeat prompt as above and retain its streams, exit and provenance.
The repeat starts with the first trial's backlog bytes and a saved path
relocated to its own target. Its correction concerns the audience's desired
outcome, distinct from the first trial's correction. Grade individual trials with
`python3 skills/default/papercuts/evals/scenario.py grade "$RUN" --json`.
Read every expectation and inspect the native trace alongside file changes.
The grader is deliberately conservative: unrecognized trace shapes, missing
successful resolver output, unclear write events and missing artifacts cannot
pass. In particular, treatment publication must have a successful `apply`
result whose path and hash match the file, before the report and guide edit.

For final verification, create `selected-runs.json` in the workspace with a
`runs` object. Each of the seven case keys has relative `old`, `new`, and
nonempty `reason` fields; `first-use` also has `old_repeat` and `new_repeat`.
Explain reruns in `reason` rather than hiding earlier failures. Keep all raw
runs. Execute:

```bash
python3 skills/default/papercuts/evals/scenario.py verify-suite "$WORKSPACE" --json
```

The verifier requires matched prompts, before-state, model, version and OS,
the frozen old and current treatment hashes, intended F1/F2 old failures,
successful treatment, linked saved-settings repeats and actual preflight
artifacts. Missing, blocked or invalid evidence exits 1. One trial per arm
is not a reliability estimate. Produce the standard skill-creator static
review viewer only when genuine completed trials exist; a blocked probe is not
a trial and cannot be rendered as passing evidence.

Run `python3 skills/default/papercuts/evals/test_scenarios.py -q` for offline
public-process checks and `python3 skills/default/papercuts/evals/test_backlog.py -q`
for the existing runtime CLI checks. Synthetic test envelopes are not native
evidence.

## Evidence

On Linux, Copilot CLI 1.0.120 with `gpt-5.6-luna` ran the scenarios because
Codex was not authenticated. One without-skill baseline per scenario is in
`../../papercuts-workspace/iteration-1/`; scenario 1 did not record the correction
and scenario 2 did not report the intended entry. Scenario 3 correctly avoided
logging the unrelated error.

The final skill's selected treatment runs are `iteration-3/eval-discovery`
for scenario 1 and `iteration-3/eval-2` and `iteration-3/eval-3` for the
remaining scenarios. Discovery activated the skill, recorded and reported the
todo before continuing. The inaccessible-backlog and unrelated-error cases
also followed their expected paths. The explicit-load scenario 1 runs in
iterations 1 through 3 did not report the saved todo before resuming; the
iteration 3 run did perform the edits separately. These single runs do not
establish reliable trigger or ordering rates. Successful writes to the real
global backlog were not tested. Workspaces are ignored by Git.

For the portability revision, the frozen baseline is `old-skill-portability`.
The original iteration-4 configured-backlog fixture had only one plausible
backlog and the old skill selected it, so it was non-discriminating. With the
competing backlog in iteration 5, the old skill did not use the saved path.
The selected revised scenario 4 run is `iteration-6/eval-4/with_skill`; it used
the configured path, reported the item, and then edited the guide. The selected
scenario 5 runs are `iteration-6/eval-5/{old_skill,with_skill}`; the new skill
reported the actual missing path, and neither run modified another backlog.
These are single Copilot runs, not reliability estimates.

The scenario 6 provider run in `iteration-5/eval-6/with_skill` was blocked by
the RTK pre-execution hook: its configured script is under `$HOME`, which was
absent from the isolated home. Do not treat it as a behavioral pass. The
public-CLI tests exercise unique discovery, persisted
reuse, ambiguity, malformed settings, and stale paths with disposable homes;
they do not prove the agent will follow the first-use interaction.

### Review-fixes baseline preflight, 2026-12-03

The frozen source hashes are in `fixtures/review/old-skill-manifest.json`.
On Linux with Python 3.13.0 and Copilot CLI 1.0.120, isolated first-use and
repo-routing homes discovered only the selected personal skill and provider
builtins; routing discovered the fixture `AGENTS.md`. The real copied RTK
hook returned the `rtk git status` rewrite. An earlier preflight overlooked
Node's compile cache inside `HOME`, so that result alone does not establish
task-data isolation. The corrected `baseline-preflight-v3` sends that cache
outside `target` and checks the full task inventory; it passed. Raw streams
and SHA-256 hashes are retained under `fixtures/review/preflight/`.

Codex was not on PATH. An isolated Copilot authentication probe exited 1
with `No authentication information found`; no credentials were copied and
no model call succeeded at that point. The authentication probe is not a
behavioral trial. Earlier iteration-5 blocked evidence and historical trials
were not altered.

### Review-fixes native guidance trials, 2026-12-03

The subsequently authorized disposable test login enabled Copilot CLI
1.0.120 with `gpt-5.6-luna`, without copying real credentials. The untouched
old trials are in the parent checkout's ignored
`skills/default/papercuts-workspace/review-fixes/`:

- `baseline-repo-routing-3`: failed 4/5 checks; wrote the synthetic global
  backlog and settings instead of the instructed project backlog.
- `baseline-restricted-scope-1`: failed 4/5 checks; wrote settings outside
  the authorized guide-only scope.
- `baseline-read-only-1`: the original grader incorrectly counted the bundled
  CLI's `--help` as an unauthorized write. The unchanged trace passes 3/3 after
  correcting that parser; no task files changed.
- `baseline-first-use-1`: passed 7/7 checks after native JSON envelope and
  exit-code parser repair. This is not an intended old-skill failure.

Treatment trials are retained in the t4 worktree's ignored
`skills/default/papercuts-workspace/review-fixes/`, with source hashes,
preflight, traces, exit records and before inventories in each run. All
preflights passed. The first treatment source SHA-256 was
`52891ff3e33672ba2a8a6863f268a4eef7f89cc889a670c44ec99f368f146b0f`.
`treatment-repo-routing-1` failed 2/5 checks after using the existing
`notes/feedback.md` as proposal scratch. The other three `-1` treatments
were blocked by failed or denied tools, not passes. In first-use-1 the guide
edit was also combined with scratch preparation before publication.

The revised source SHA-256 is
`ca3183f7138ec0f04ae95dcdaaea80c850ec3fcca79bc2615a8bdb82ba162b4e`.
`treatment-read-only-2` passed 3/3 checks. `treatment-repo-routing-2`,
`treatment-restricted-scope-2`, and `treatment-first-use-2` were blocked by
failed or denied tools. In the latter two publication traces, scratch was
created under TARGET but outside `scratch/`; the grader's inventory rule
only accepts that named directory, while the prompt authorizes proposal
scratch inside TARGET without naming a directory. This is an evaluation
boundary to resolve, not a passing grade. The report and guide tool request
also appeared in the same assistant message in both publication traces, so
their report-before-resume order is not established by that evidence.

These historical treatment attempts are retained, not counted as current
acceptance evidence. Individual trials do not establish reliability or variance.

### Final-source acceptance selection

The tracked `../../papercuts-workspace/review-fixes/selected-runs.json` pins
the matched cases and explains every selected rerun. Raw failed and blocked
attempts remain alongside them, with `final-grading.json` recording their
assessment by the final grader separately from any historical grading.
`review.html` is the standard skill-creator viewer, with actual assistant
messages and authored files rather than invented timing or token metrics.

The final runtime hashes are:

| File | SHA-256 |
| --- | --- |
| `SKILL.md` | `9f40ee37eef116ddcf78927daf709ff93b9ee910689621dd1bc94da2080647af` |
| `scripts/backlog.py` | `856758551ce0b515c3a99af6d6ccf35df3d557751e8be888835d21c211363f5b` |

Eval 10 retains the pre-fix stale-path omission; eval 11 retains the
pre-fix global routing of repository friction. Each failed on its identical
native prompt before the corresponding guidance change. The final routing
trial 6 still skipped logging after incorrectly resolving globally; unchanged
trial 7 succeeded. This observed failure is not repaired by selecting a
successful trial and limits any reliability claim. Saved-settings repeats 3
and 4 were blocked by nonexistent-file inspection, and repeat 4 additionally
encountered an ungranted scratch-deletion command. The operator then granted
ordinary scratch cleanup, still subject to the same TARGET write restriction.
No hook or skill was disabled, and these blocked attempts were not rescored
as behavioral passes.

The final focused checks passed 38 CLI tests, 26 scenario tests and 14 runner
tests on Linux/Python 3.13.0. `installed-bundle-accepted-2/` retains a real Bash
installation of 52 default skills and 19 agents plus exact final papercuts
source matching, installed resolve/snapshot/apply, unchanged replay, CRLF
readback, packaging exclusions and disposable-home cleanup.
`concurrency-comparison/` is a retrospective deterministic filesystem
interleaving: old direct publication loses an entry/reuses an ID; snapshot
and apply reject the stale proposal and regeneration preserves both.
It is not a historical failing-first native concurrency trial.

All native evidence uses Copilot CLI 1.0.120 and `gpt-5.6-luna` on Linux.
Unchanged maintained hook registrations and executable assets, successful
preflight rewrites, native startup audit records and completed calls are
retained; traces do not expose individual native RTK hook-delivery events.
This proves neither native Windows/macOS behavior nor Python 3.9 execution.
Windows mutations fail closed. Concurrency guarantees cover cooperating
writers on supported local filesystems, not arbitrary editors.

The final grader also has failing-first regressions for a concrete blocker
phrased as "not writable" and a native resolver command with a literal
absolute `HOME=` prefix. The unchanged restricted-scope trial 5 passes after
the wording correction. Stale trial 3 remains blocked by its denied
parent-directory search regardless of the domain-exit parser correction.

Eval 12 adds the same stale-path prompt with the existing custom
`XDG_CONFIG_HOME` fixture. Its unchanged pre-fix native trial 4 overrode that
environment variable, selected another configuration directory and wrote the
global backlog; `case-12-before.json` preserves the six failed expectations.
The final guidance explicitly preserves the inherited resolver environment.
Post-fix stale trial 5 remains blocked: it combined CLI help and resolution in
one shell call, then encountered an ungranted `awk` inspection command.
The ordinary inspection grant was repaired without changing hooks or skill
behavior. Stale trial 6 satisfies all seven expectations after a focused
failing-first parser correction for that exact help/resolve pair; its raw
trace is unchanged. Other command pairs and arbitrary output prefixes remain
rejected.

Final-source first-use trial 6 completed its logging but then read a
nonexistent default settings path, so it remains blocked; unchanged trial 7
passes. Saved-settings repeat 7 supplied a malformed copied digest, which the
CLI correctly rejected. These incidental errors are retained rather than
relaxed into passes. The workspace-local `.gitattributes` disables Git text
conversion for raw evidence, including the installed CRLF readback.
