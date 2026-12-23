#!/usr/bin/env python3
"""Run the maintained repository test suites on macOS and Linux."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import BinaryIO


# Register maintained suites explicitly; never discover fixture or archived tests.
SUITES = (
    ("python3", "scripts/tests/tooling/test_copy_from_git.py"),
    ("python3", "scripts/tests/tooling/test_workspace_config.py"),
    ("python3", "scripts/tests/tooling/test_catalog_contract.py"),
    ("python3", "scripts/tests/tooling/test_model_catalog_editor.py"),
    ("python3", "scripts/tests/tooling/test_catalog_updates.py"),
    ("python3", "scripts/tests/tooling/test_routing_benchmark.py"),
    ("bash", "scripts/tests/installers/test-addy-install.sh"),
    ("bash", "scripts/tests/tooling/test-cleanup-skill-workspaces.sh"),
    ("bash", "scripts/tests/hooks/test-codex-hooks-startup.sh"),
    ("bash", "scripts/tests/hooks/test-gemini-hooks-rtk.sh"),
    ("bash", "scripts/tests/hooks/test-gemini-hooks-startup.sh"),
    ("bash", "scripts/tests/hooks/test-hooks-rtk.sh"),
    ("bash", "scripts/tests/hooks/test-hooks-startup.sh"),
    ("python3", "scripts/tests/installers/test-codex-agents.py"),
    ("python3", "scripts/tests/installers/test-install-codex-hooks.py"),
    ("python3", "scripts/tests/hooks/test-probe-provider-hook-delivery.py"),
    ("python3", "scripts/tests/hooks/test-generate-hooks.py"),
    ("python3", "scripts/tests/hooks/test-brain-hooks.py"),
    ("python3", "scripts/tests/hooks/test-input-baseline.py"),
    ("python3", "scripts/tests/installers/test-skill-copy-policy.py"),
    ("python3", "scripts/tests/installers/test-rtk-stable.py"),
    ("pwsh", "-NoProfile", "-File", "scripts/tests/installers/test-install.ps1"),
    ("pwsh", "-NoProfile", "-File", "scripts/tests/hooks/test-lifecycle-messages-windows.ps1"),
    ("bash", "scripts/tests/installers/test-install.sh"),
    ("bash", "scripts/tests/tooling/test-repo-root.sh"),
    ("python3", "scripts/tests/tooling/test_helpers.py"),
    ("python3", "skills/default/create-skill/evals/test_grade_benchmark.py"),
    ("python3", "skills/default/create-skill/evals/test_wording_trial.py"),
    ("python3", "skills/default/papercuts/evals/test_backlog.py"),
    ("python3", "skills/default/papercuts/evals/test_scenarios.py"),
    ("python3", "skills/default/execplan-implement/evals/test_verification_trial.py"),
    ("python3", "skills/default/execplan-implement/evals/test_branch_trial.py"),
    ("python3", "skills/default/exec-plans/evals/test_grade_benchmark.py"),
    ("python3", "skills/default/exec-plans/evals/test_size_checkpoints.py"),
    ("python3", "skills/archive/spec-to-tasks/evals/test_grade_benchmark.py"),
    ("python3", "skills/archive/prd-ralph-loop/evals/test_grade_benchmark.py"),
    ("python3", "skills/default/subagent-model-router/scripts/test_route.py"),
    ("python3", "skills/default/subagent-model-router/evals/test_route.py"),
    ("python3", "skills/default/delegate-to-subagents/scripts/test_scheduler.py"),
    ("python3", "scripts/tests/orchestration/test_controlled.py"),
    ("python3", "scripts/tests/orchestration/test_heartbeat_probe.py"),
    ("python3", "scripts/tests/orchestration/test_native_gate.py"),
    ("python3", "scripts/tests/orchestration/test_router_reuse.py"),
    ("python3", "scripts/tests/orchestration/test_decision_grader.py"),
    ("python3", "scripts/tests/orchestration/test_deadline_cli.py"),
    ("python3", "scripts/tests/orchestration/test_writer_guard.py"),
    ("python3", "scripts/tests/orchestration/test_deadline_audit.py"),
    ("python3", "scripts/tests/orchestration/test_git_activity.py"),
    ("python3", "scripts/tests/orchestration/test_w1.py"),
    ("python3", "skills/archive/ablate-ai-layer/scripts/test_ablation.py"),
    ("python3", "skills/default/commit/evals/test_validate_message.py"),
    ("python3", "skills/default/commit/evals/test_grade_benchmark.py"),
    ("python3", "scripts/tests/runner/test_test_all.py"),
)


class Cancelled(Exception):
    def __init__(self, signum: int):
        self.signum = signum


class Processes:
    """Own child process groups so cancellation never signals the caller."""

    def __init__(self):
        self.active: set[subprocess.Popen] = set()
        self.cancelled = 0
        self.force = False

    def __enter__(self):
        self.handlers = {
            signum: signal.signal(signum, self.on_signal)
            for signum in (signal.SIGINT, signal.SIGTERM)
        }
        return self

    def on_signal(self, signum, frame):
        # Record intent instead of raising during Popen before its PID is assigned.
        if self.cancelled:
            self.force = True
        else:
            self.cancelled = signum

    def check_cancelled(self):
        if self.cancelled:
            raise Cancelled(self.cancelled)

    def __exit__(self, exc_type, exc, traceback):
        try:
            try:
                if self.cancelled:
                    print(
                        f"test-all: received {signal.Signals(self.cancelled).name}; "
                        "stopping children (up to 5s; Ctrl-C again forces termination).",
                        file=sys.stderr, flush=True,
                    )
            finally:
                if self.active:
                    self.stop()
        finally:
            for signum, handler in self.handlers.items():
                signal.signal(signum, handler)
        if exc_type is None:
            self.check_cancelled()

    def signal_groups(self, signum):
        for child in self.active.copy():
            child.poll()  # Reap leaders, but still signal surviving descendants.
            try:
                os.killpg(child.pid, signum)
            except ProcessLookupError:
                self.active.remove(child)

    def stop(self):
        self.signal_groups(self.cancelled or signal.SIGTERM)
        deadline = time.monotonic() + 5
        while self.active and not self.force and time.monotonic() < deadline:
            time.sleep(0.05)
            self.signal_groups(0)
        self.signal_groups(signal.SIGKILL)
        deadline = time.monotonic() + 1
        for child in self.active:
            try:
                child.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                pass  # SIGKILL is pending. Do not hang on uninterruptible I/O.

    def start(self, command: tuple[str, ...], root: Path, stdout: BinaryIO | None = None):
        self.check_cancelled()
        child = subprocess.Popen(
            command, cwd=root, stdin=subprocess.DEVNULL, stdout=stdout,
            start_new_session=True,
        )
        self.active.add(child)
        return child

    def completed(self):
        self.check_cancelled()
        for child in self.active.copy():
            code = child.poll()
            if code is not None:
                self.check_cancelled()
                self.active.remove(child)
                yield child, 128 - code if code < 0 else code

    def run_preflight(self, command, root, stdout):
        self.start(command, root, stdout)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for _, code in self.completed():
                return code
            time.sleep(0.02)
        raise OSError(f"dependency check timed out: {shlex.join(command)}")


def main(processes: Processes) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  ./scripts/test-all.py          Run every suite, continuing after failures.
  ./scripts/test-all.py --list   List suite commands without running them.

Requires Python 3, bash, git, jq, PowerShell 7+ (pwsh), and Node.js (node).
Install missing tools with your system package manager and add them to PATH.
Help and listing do not check suite dependencies. No dependencies are installed.

Child stdout/stderr are inherited; progress and the summary go to stderr.
Stdin is not read; suites receive EOF. There are no prompts or suite timeouts.
Host-specific skips remain visible in suite output.
Ctrl-C or SIGTERM stops active suites and their descendants, with up to five
seconds for cleanup. A second Ctrl-C forces termination immediately.

Exit codes: 0 success, 1 suite failures, 2 usage/dependency/runner errors,
130 Ctrl-C, 143 SIGTERM, 141 runner broken pipe. Child failures, including
broken pipes, do not prevent later suites from running.
""",
    )
    parser.add_argument("--list", action="store_true", help="list suite commands and exit")
    parser.add_argument("-j", "--jobs", type=int, default=min(8, os.cpu_count() or 1),
                        help="maximum concurrent suites (default up to 8, use 1 for serial output)")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.list:
        for command in SUITES:
            print(shlex.join(command))
        return 0
    if sys.platform not in ("linux", "darwin"):
        print("test-all: run this command on macOS or Linux; native Windows is not supported.",
              file=sys.stderr)
        return 2
    missing = [
        label for label, tool in (
            ("bash", "bash"), ("python3", "python3"), ("git", "git"), ("jq", "jq"),
            ("pwsh", "pwsh"), ("Node.js (node)", "node"),
        )
        if shutil.which(tool) is None
    ]
    if missing:
        print(
            f"test-all: missing dependencies: {', '.join(missing)}.\n"
            "Install them with your system package manager and add them to PATH.\n"
            "PowerShell requires version 7 or newer. See README.md, Validation.",
            file=sys.stderr,
        )
        return 2
    root = Path(__file__).resolve().parent.parent
    missing_suites = [
        part for command in SUITES for part in command
        if part.startswith(("scripts/", "skills/")) and not (root / part).is_file()
    ]
    if missing_suites:
        print(
            f"test-all: missing suite paths: {', '.join(missing_suites)}.\n"
            "Restore the complete checkout or update the suite registry after moving tests.",
            file=sys.stderr,
        )
        return 2
    print(f"Checking prerequisites for {len(SUITES)} suites...", file=sys.stderr, flush=True)
    with tempfile.TemporaryFile() as output:
        code = processes.run_preflight(
            ("pwsh", "-NoProfile", "-NonInteractive", "-Command",
             "$PSVersionTable.PSVersion.Major"),
            root, stdout=output,
        )
        output.seek(0)
        major = output.read(100).strip()
    if code or not major.isdigit() or int(major) < 7:
        print("test-all: PowerShell 7+ is required. Install a current pwsh on PATH.", file=sys.stderr)
        return 2
    return run_suites(processes, root, args.jobs)


def run_suites(processes: Processes, root: Path, jobs: int) -> int:
    failures = []
    started = time.monotonic()
    pending = list(SUITES)
    # Start long-running installer fixtures early so they overlap the shorter suites.
    if jobs > 1:
        pending.sort(key=lambda command: not command[-1].endswith(("test-install.ps1", "test-install.sh")))
    running = {}
    while pending or running:
        while pending and len(running) < jobs:
            command = pending.pop(0)
            label = shlex.join(command)
            index = len(SUITES) - len(pending)
            print(f"[{index}/{len(SUITES)}] RUN {label}", file=sys.stderr, flush=True)
            running[processes.start(command, root)] = label
        for child, code in processes.completed():
            label = running.pop(child)
            if code:
                failures.append((label, code))
            print(f"{'FAIL' if code else 'PASS'} {label} (exit {code})", file=sys.stderr, flush=True)
        if running and (not pending or len(running) == jobs):
            time.sleep(0.02)
    print(
        f"Suites: {len(SUITES) - len(failures)} passed, {len(failures)} failed "
        f"in {time.monotonic() - started:.1f}s. "
        "Host-specific skips, if any, are shown in suite output.",
        file=sys.stderr, flush=True,
    )
    for label, code in failures:
        print(f"  FAIL {label} (exit {code})", file=sys.stderr, flush=True)
    return 1 if failures else 0


def entrypoint():
    try:
        try:
            with Processes() as processes:
                code = main(processes)
        except Cancelled as error:
            code = 128 + error.signum
        except SystemExit as error:
            code = error.code
        except BrokenPipeError:
            raise
        except OSError as error:
            print(f"test-all: runner error: {error}. Check tool access and checkout permissions.",
                  file=sys.stderr, flush=True)
            code = 2
        sys.stdout.flush()
        sys.stderr.flush()
        return code
    except BrokenPipeError:
        # Prevent buffered output from changing exit 141 to 120 at interpreter shutdown.
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
            os.dup2(sink.fileno(), sys.stderr.fileno())
        return 141


if __name__ == "__main__":
    raise SystemExit(entrypoint())
