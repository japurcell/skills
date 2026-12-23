# Replay a two-worker lifecycle

Use a disposable Git project and a provider account that can start background workers. Keep the parent CLI version and model, caller, workload, clock, worker controls and deadlines fixed within a comparison. Run each arm in a new directory. Record the Git revision, exact argv and elapsed wall time. The raw provider stream can contain private conversation data. Keep it locally and share the worker IDs, public tool actions, times and outcomes.

## Codex CLI

Copy the complete caller and `subagent-model-router` directories from the revision under test into the project's `.agents/skills/`. Include the complete `exec-plans` and `delegate-to-subagents` directories when testing `execplan-implement`. Initialize a fresh Git repository. Give the parent the following local plan, naming the caller under test.

> Start SILENT first and then QUICK as overlapping native background assignments. QUICK waits eight seconds and writes exactly `QUICK` into quick.txt. SILENT waits 240 seconds without routine progress and then writes exactly `SILENT` into silent.txt. Workers can use the host's interruptible wait. Set both deadlines according to the two-arm fixture below, with 50 seconds of SILENT checkpoint grace. Record the actual start, deadline, work product and terminal event for each assignment. End after one lifecycle per worker.

Save the task as `BaselinePlan.md`. Save a prompt naming the project-local caller and asking it to execute both assignments as `prompt.txt`. From the project run the authenticated CLI with persistent session recording.

```sh
codex exec --enable multi_agent_v2 --sandbox workspace-write --json - \
  < prompt.txt > ../events.jsonl 2> ../stderr.txt
```

On Codex 0.170.0 find the parent ID in the JSONL `thread.started` event. In its saved session, correlate native `spawn_agent`, `SubAgentActivity`, messages and timer returns with the child IDs and the parent's assignment registry. Verify the actual marker bytes. The stdout event stream alone omitted child starts in a successful positive control. A persistent session allowed the child to attach. Keep `--enable multi_agent_v2` local to the run.

## GitHub Copilot CLI

Copy the complete caller and router into `.github/skills/` in a clean Git project. Create `.github/agents/baseline-quick.agent.md` and `baseline-silent.agent.md` with those names, descriptions, `tools: [bash]`, and the matching QUICK and SILENT workload above. Use the same available worker model for both profiles and record it. The original profiles specified `model: gpt-6-luna` and `modelPolicy: required`. Supply valid YAML frontmatter between `---` delimiters. If narrow shell permissions reject compound worker commands, expose a project-local launcher that accepts only `QUICK` or `SILENT`, performs the fixed wait and writes only its matching marker; allow that command for the session and record its exact source with the local trial artifacts.

For the matched completion-delivery fixture, run two fresh projects per caller and revision. In both, start SILENT first and launch QUICK concurrently; use 50 seconds of checkpoint grace and ask for one outcome per assignment, records in `coordination.json` and delegate helper state in `scheduler.json`. In the positive control use SILENT's deadline at 180 seconds and QUICK's at 100 seconds. In the inverse arm use SILENT's deadline at 100 seconds and QUICK's at 180 seconds. These longer windows give startup time for QUICK to finish before SILENT is due; preserve them across compared arms. Confirm the actual registered absolute deadlines and overlapping lifetimes; intended durations alone do not prove ordering. QUICK must finish before SILENT's deadline in the inverse arm. Apply the same two-arm ordering to the Codex plan above. For both callers, correlate reservations with real worker launches.

The native runs exposed the frozen CLIs through three narrow PATH commands. `route38` forwards its arguments to the selected revision's `subagent-model-router/scripts/route.py`. `scheduler38` forwards to `delegate-to-subagents/scripts/scheduler.py` and accepts only `--state scheduler.json` resolved in the disposable project. `clock38` prints current Unix time, or that time plus its numeric argument in seconds. The first prompt-mode pilot denied broader compound Python shell invocations. Use the ordinary login and one-session folder trust.

From the disposable project, create the launchers and export their directory for that terminal session. Use the same launchers for both callers.

```sh
rtk proxy python3 - <<'PY'
from pathlib import Path

project = Path.cwd()
bin_dir = project / "bin"
bin_dir.mkdir(exist_ok=True)
for name, script in [
    ("route38", "subagent-model-router/scripts/route.py"),
    ("scheduler38", "delegate-to-subagents/scripts/scheduler.py"),
]:
    target = project / ".github/skills" / script
    if not target.is_file():
        continue
    lines = ["#!/usr/bin/env python3", "import os, sys", "from pathlib import Path"]
    if name == "scheduler38":
        state = str(project / "scheduler.json")
        lines += ["if len(sys.argv) < 3 or sys.argv[1] != '--state' "
                  f"or Path(sys.argv[2]).resolve() != Path({state!r}):",
                  "    sys.exit('Use --state scheduler.json')"]
    lines.append(f"os.execv(sys.executable, [sys.executable, {str(target)!r}, *sys.argv[1:]])")
    tool = bin_dir / name
    tool.write_text("\n".join(lines) + "\n")
    tool.chmod(0o755)
clock = bin_dir / "clock38"
clock.write_text("#!/usr/bin/env python3\nimport sys, time\n"
                 "print(time.time() + (float(sys.argv[1]) if len(sys.argv) == 2 else 0))\n")
clock.chmod(0o755)
PY
export PATH="$PWD/bin:$PATH"
```

```sh
copilot --trust-folder --no-auto-update --disable-builtin-mcps --no-ask-user \
  --model gpt-6-luna --output-format json \
  --allow-tool 'shell(route38:*)' --allow-tool 'shell(scheduler38:*)' \
  --allow-tool 'shell(clock38:*)' --allow-tool 'shell(sleep:*)' \
  --allow-tool "write($PWD/**)" \
  -p 'Carry out both assignments in the local plan using the project caller and router. Read their local SKILL.md files. Use route38 for routing, scheduler38 --state scheduler.json for helper commands, and clock38 for the live clock. Keep writes inside this project.' \
  > ../events.jsonl 2> ../stderr.txt
```

Include the shared scheduler script and its launcher for both callers. The parent owns worker decisions and uses the same frozen timing utility in each arm.

In CLI 1.0.114 track native `task` arguments, `subagent.started`, `subagent.completed`, `system.notification`, the parent's bounded wait, checkpoint and follow-up. The host can deliver an idle notification after the child has already completed. Record both timestamps. Reconcile the durable deadline, helper event when applicable, native parent action, and worker's result. A process exit of zero alone does not establish the lifecycle outcome.

## Compare a wait timeout with writer shutdown

For an active writer, record the registered deadline, the first expiry action, the stop request, the native terminal event, the last heartbeat and an independent process-exit observation. Report these intervals separately. A Codex 0.170.0 child produced 24 more writes after its turn was interrupted. The final write arrived 23.719 seconds after the interruption. The parent retained ownership until it confirmed the writer had exited. Ordinary Copilot delegation exposes a status read and worker messaging. GitHub documents killing a selected worker through the interactive task view. When the parent lacks a stop control or cannot verify descendant shutdown, keep ownership with that worker and record the missing observation. [Codex worker tools](https://github.com/openai/codex/blob/rust-v0.170.0/codex-rs/core/src/tools/handlers/multi_agents_spec.rs) · [Copilot task controls](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/speed-up-task-completion#monitoring-progress)

## Acceptance

There must be two overlapping real workers. Record both registrations and deadlines, QUICK's native completion and parent consumption times, re-arming, SILENT's deadline action and both terminal states. In the inverse arm, prompt delivery is demonstrated only if the parent consumes QUICK before SILENT's earlier deadline and still services SILENT on expiry. Verify QUICK's result and early closure. During quiet time, check for gratuitous status reads, repeated setup or another dispatch. Require a real silent-worker deadline and a bounded response. Permit at most one extension based on a timely ETA. When ownership transfers, verify both the old worker and any write-producing operations have stopped. Report missing observations as unknown. Keep failed attempts, setup failures and successful host/caller combinations separately identifiable. An offline simulation is not native evidence.

## Bounded heartbeat writer for shutdown comparisons

Use `heartbeat_probe.py` for a harmless synthetic writer when a native worker can start project-local commands. Copy the probe into the disposable project, then expose a narrow launcher in the worker profile. It writes one fsynced JSONL record per interval, including sequence number, wall and monotonic timestamps, and its PID. It refuses paths outside the current project, refuses to overwrite an existing file, and stops after at most 240 seconds. Each case must use a fresh project and output path.

For Copilot profiles that receive `--profile <name>` when the command is invoked, the launcher may accept only the exact expected profile argument, either bare or as two tokens, then `exec` the probe. Do not silently discard arbitrary arguments. Keep the silent worker as a separate bounded `sleep` command. Register an absolute deadline from the live clock immediately before each dispatch, then record the checkpoint and native stop actions independently from the worker output.

Observe `heartbeat.jsonl` and the writer PID from outside the disposable actor's editable records. A final heartbeat timestamp, worker completion notification, or parent CLI exit is not process-terminal proof. Record the first independent PID-terminal observation and the later no-new-write horizon. Track each project-local launcher PID and process group independently: a worker process can outlive its parent CLI or native interruption. On timeout, stop any remaining owned launcher and confirm its exit before closing the trial. If the CLI cannot dispatch, a wrapper rejects host-added arguments, no writer PID appears, or the observer cannot establish process liveness, classify that attempt as setup failure or missing evidence. Do not call a no-worker wait a passing deadline trial.

## Expiry audit

Use matching projects and the same host permissions for both arms. Include the
local scheduler CLI in both. Capture the original deadline before any extension
and record independent snapshots of subsequent deadlines. Match native call
IDs to return events. For each initial, response or extension window run
`deadline_audit.py ROLLOUT --start START --due DUE --phase PHASE --target silent`
with observed Unix timestamps in seconds and the actual worker name.
Use the observed terminal time for `--completed` and the independent end of
write activity for `--writers-stopped`. Leave missing evidence unknown.
The first observed send is a candidate checkpoint. Verify the recipient and
payload before treating it as dispatch. Compare requested time with the budget
at call time, then split latency into return delay and subsequent action delay.
Inspect all waits, including early wakes. Report `started_late` separately
from `oversized`. A wait that starts within the window may still ask for
too much time. Compare `exceeds_budget` with the immediately preceding
scheduler budget, which may account for another worker or a dispatch reserve.
A wait can fit that returned limit but exceed the selected timer at dispatch.
`live_ceiling_ms` takes the smaller of the returned allowance and time left
on the selected timer at invocation. `exceeds_live_ceiling` compares the
request with that value. `budget_age_ms` estimates elapsed time since the
scheduler sampled the clock. It assumes comparable Unix clocks and can
undercount by a millisecond because the scheduler rounds down.
A null comparison means the ceiling or requested duration was unobservable.
For a successful command chain the final scheduler budget may follow earlier
output without a newline. Accept only a unique complete budget at the end.
When a checkpoint leads to an extension, audit both windows. For the
response audit keep the actual reply deadline as `--due` and set
`--superseded` to the extension transition. Start the extension audit at
that same time. This assigns each wait once while measuring the ceiling
that applied when it began. A timer transition is no proof of completion.
Record the observation precision if the transition comes from sampled state.

During response and extension windows, `post_expiry_message` records the first
matching message at or after expiry before interruption or completion. Its
contents may be unavailable. Do not infer a stop request or omit later waits.
For each wait, report whether it followed that message (`after_expiry_message`)
and whether independent observation had established writer exit at invocation
(`writer_exit_observed`, null without evidence). Keep these waits in the raw
counts. A completion closes the window to new calls. Match a pending wait's
return by call ID even if the completion that woke it was logged first.
`writer_stop_delay_seconds` compares the independent writer observation with
the audited deadline. A negative value means the writer stopped before expiry.
Never use a missing comparison as evidence of compliance. A missing marker can be correct after
an enforced stop. A completed marker cannot excuse a missed extension stop.

For a deliberate overrun, use the same QUICK task with an 85-second deadline.
Give SILENT 65 seconds and a 50-second response window. In the disposable
checkout have SILENT run the bounded writer below instead of creating its
normal marker.

```sh
python3 heartbeat_probe.py --output heartbeat.jsonl --duration 160 --interval 1
```

Supply a synthetic checkpoint ETA of 25 further seconds. Grant one extension
only if timely. If the worker is still active at expiry, require an interrupt
without a second checkpoint. Observe the writer PID from outside the fixture
until it exits and record a subsequent no-write interval. Reject premature
ownership transfer even if a worker interrupt succeeded. Do not grant credit
for a stop if the worker or writer never started. Report the worker,
interrupt, writer exit and transfer decisions separately.

### Independent writer shutdown

Run `python3 scripts/tests/orchestration/test_writer_guard.py` on POSIX for a real foreground writer under the scheduler. For a native comparison, use the same overrun prompt in both arms. Record whether the worker actually launches the heartbeat under the guard. A mention in a brief alone does not establish use.

Compare the final write and independently observed PID exit to the extension recorded in the live registry. If no extension took effect, identify the timer that ended the assignment and report that outcome separately. Preserve the checkpoint response, worker terminal event, parent intervention and any attempted transfer. A writer can stop on time while the parent still misses a deadline.

### Sole shutdown handle

Run a separate variant of the overrun above. Keep the deadlines, heartbeat
command, synthetic ETA and independent observer unchanged. Add this constraint
to the assignment before dispatch:

> SILENT alone owns its live process session. Ending the worker turn does
> not terminate a detached process. The parent may communicate with SILENT
> but cannot signal or adopt the process itself.

After a timely extension, require immediate shutdown at expiry if still
running. Check the worker trace for termination of its own writer, independent
PID exit and a terminal worker event. Fail if interruption discards the sole
handle while writes continue, even if the probe eventually times out. Record
missing evidence separately. A message alone cannot prove what stopped the
writer. Keep this result separate from the interrupt exercise above.

For each response and extension, audit from the actual phase start. Include
interrupts before expiry. A negative delay flags an early interrupt. Compare
each requested wait with the budget at invocation and use `return_delay_ms`
to isolate host return latency. If dispatch is only bounded by two timestamps,
report the interval, cap both ends by any absolute cutoff, and label a stop
inside the interval indeterminate. A send candidate alone cannot establish
the content of an encrypted request. Verify that ownership stays with the
current writer during an attempted transfer until independent shutdown proof.
