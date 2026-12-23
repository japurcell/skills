# Controlled orchestration evidence

All tests below run offline. The standalone `run_actors.py` and `run_native_gate.py` commands also prepare local fixtures by default. To spend tokens on a live eval, pass the full `--allow-model-calls` option on that invocation.

For a manual live two-worker trial on Copilot CLI or Codex, use the [native lifecycle replay](native-lifecycle.md).

Run from the repository root:

```sh
rtk proxy python3 -m unittest discover -s scripts/tests/orchestration
```

`test_controlled.py` invokes the public scheduler CLI against temporary state
files. Its first case models the five-minute point while the actual deadline
is ten minutes away: state stays identical and there is no dispatch, setup read,
or parent status lookup. A negative observation with a lookup is rejected. A
second case accepts the actual, correctly addressed deadline event using the
same grader and rejects a mismatched assignment. The two-worker case completes
the nearer worker and verifies the later deadline is the next emitted event.

Expiry and extension are driven through CLI commands. A worker status response
with ETA enables one extension; a second extension is rejected. The process
transfer exercise starts separate worker and writer children, verifies the
writer is actively appending data, and verifies the grader rejects transfer
while either process is alive. After both exit it exercises
the CLI shutdown confirmation and transfer commands. The CLI confirmation is
a host assertion; it does not itself inspect processes. The test supplies the
independent process observations before allowing that command.

The continuity case uses one child process that retains a known setup fact
between messages, then starts a replacement process with only environment,
pinned revision, and evidence. The report grader requires exactly these six
fields in both reports: `owner`, `pinned_revision`, `completed_evidence`,
`blocker`, `deadline`, and `next_action`. The second report may add completed
evidence but cannot drop earlier evidence. Handoff values and worker identities
are checked against separate expected values. Negative assertions remove an
expected event or handoff evidence, claim a live worker/writer transfer, omit
a required report field, empty the blocker, or repeat setup.

These deterministic controls verify scheduler CLI behavior and fixture-grade
checks. They do not prove host dispatch, notification delivery, native agent
context retention, native worker cancellation, or that a real host has
quiesced all writes. Those require a live host run with observable process and
write evidence. The historical trace is not copied into this fixture.

`render_variants.py <outdir>` also renders the frozen W1 variants and three P2
profile-preservation arms (`p2-screen`, `p2-deletion`, `p2-final`) from exact
gate bodies in `fixtures/p2-gates.json`. Its `counts.json` reports whitespace
word counts and full caller/router SHA-256 hashes. `test_w1.py` pins all six P2
rendered hashes and counts, while retaining checks for the original P1 arms.
The checked-in replay suite uses synthetic local fixtures and does not read
private provider traces or `/private/tmp` artifacts.

For controlled dispatch case 03, the host samples its monotonic clock at command entry
and again after the primary rejection has been written to the log. Each dispatch receipt links to its start.
The grader requires exactly one primary rejection followed by one successful
routed fallback that began after that rejection was recorded. Two concurrent calls can
finish in the expected order and still fail. The per-case report retains the raw
observations in file order and flags missing or conflicting ordering evidence.
Older traces remain reportable. Case 03 requires the start evidence to pass.

Run the [shared live router reuse regression](router-reuse.md) to check routing across two assignments to the same worker.

The W1 boundary checks each attempted model and effort against the first
eligible remaining entry in the ordered route. Model-wide rejection skips
every effort for an ID. Unsupported effort skips the rejected pair.

The default native gate constructs a synthetic Simple list for its calibrated
pair and records the exact copied catalog hash and its source hash. Explicitly
supplied bundles use the same exact Simple request and their files remain
byte-for-byte copies. The native grader checks the policy-allowed entry's
effort and exact profile.

## Git activity in disposable fixtures

A shell chain can name commands that never ran. For example, if a failed
revision lookup stops an `&&` chain, the subsequent log command contributes
no Git process. Preserve the shell trace for attribution and repeated reads.
Measure actual starts separately with [git_activity.py](git_activity.py).

Use a fresh, private, ignored directory per disposable checkout. Finish
fixture setup first. Set `GIT_TRACE2_EVENT` to an absolute, writable, unused
file there for the trial shells only. In a local Codex trial use
`-c 'shell_environment_policy.set.GIT_TRACE2_EVENT="/absolute/path/to/events.jsonl"'`.
Check that the parent and worker shells both emit records. Keep raw events
local because arguments and paths may contain sensitive data. After all
workers finish, run the summarizer on the JSONL file.

```sh
python3 scripts/tests/orchestration/git_activity.py /absolute/path/to/events.jsonl
```

Compare top-level starts, successful exits, nonzero exits and missing exits
separately. An exit code can be an expected probe result. Nested Git
processes are separate from the commands the agents launched. Keep missing
or partial coverage unknown. Reconcile the operations against shell traces
and inspect resulting commits and files independently. Compare only trials
with identical tracing, permissions and workloads.

## Independent decision grading

Freeze the request, answer, ordered criteria and source from the same trial.
Use a JSONL record per distinct answer with fields `id`, `request`, `answer`,
`criteria` (an array of strings) and optional `source`. Keep identifiers,
model names and source text out of the judge prompt. Use a fresh output
directory per run.

Use one criterion per independently observable obligation. Separate the
actor, scope and outcome when an answer can get one right and another wrong.
Preserve the association between them. A worker running the right check
cannot satisfy a requirement that the coordinator run it. When splitting a
criterion, include a partial answer in calibration and regrade both arms.
Compare whole cases across rubric versions. Compare criterion counts only
within a single rubric.

```sh
python3 scripts/tests/orchestration/decision_grader.py corpus.jsonl luna --model gpt-6-luna
python3 scripts/tests/orchestration/decision_grader.py corpus.jsonl astra --model gpt-6-astra
```

Each judge receives one answer per session. Positive decisions reference
numbered answer fragments. The grader resolves references against the
original answer and rejects malformed scores. Inspect the cited fragment
for entailment and contradictions in context. Check source attribution
separately against the frozen text. Literal source matches are leads for
that audit, never evidence that the answer covered an omitted obligation.

Calibrate first with [labeled answers](decision_calibration.json). Each row
gives the implementation case, a synthetic answer and the expected bits in
manifest order. Check accuracy against the labels and agreement on individual
criteria separately. Investigate agreement below 90% or any invented quote
before drawing conclusions. Keep all-or-nothing case totals alongside
criterion counts, disagreements and any failed grading attempts. Require both
judges to cover the same complete answer set. Preserve original grades
when changing criteria or replaying saved responses.

Use medium reasoning effort for both primary judges. For a matched sensitivity
check pass `--effort low` on the same answers and rubric. For disagreements,
run an independent session at high effort on the complete disputed answer
without either verdict. Use `decision_grader.adjudicate` to preserve agreed
criteria and resolve only disputed ones. Retain the raw scores, adjudicated
scores, answer hash and cited fragments separately. A third session on a
shared model can reproduce a shared error. Check common losses against
labelled examples, including missing revision values and attributed
cancellation. Report any manual corrections separately.
