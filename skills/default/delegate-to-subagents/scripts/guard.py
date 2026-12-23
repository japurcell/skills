#!/usr/bin/env python3
"""Run one stoppable foreground command under a registered assignment on POSIX."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True
from scheduler import add_time, load, phase_deadline, WAIT_POLL_INTERVAL


def limit(state, key, *, launching=False):
    # The scheduler replaces the registry atomically. A writer must never
    # block on its lock, modify the registry, or grant itself an extension.
    task = load(state)['assignments'].get(key)
    if task is None:
        raise ValueError(f'missing assignment {key}')
    if task['status'] != 'active' or task['phase'] == 'stop':
        return None
    if launching and task['phase'] not in ('running', 'extended'):
        return None
    if task['phase'] == 'running' and not launching:
        # Allow the initial checkpoint. Bound the writer even if the host
        # disappears without recording dispatch or advancing the timer.
        return add_time(task['deadline'], task['checkpoint_grace'])
    return phase_deadline(task)


def stop_group(process):
    # Signal only the new group we created while its leader is unreaped.
    try:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=0.2)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    finally:
        process.wait(timeout=2)


def run(state, key, command):
    interrupted = None

    def request_stop(signum, frame):
        nonlocal interrupted
        interrupted = signum

    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, request_stop)
    due = limit(state, key, launching=True)
    if due is None or time.time() >= due:
        return 124
    if interrupted:
        return 128 + interrupted
    process = subprocess.Popen(command, start_new_session=True)
    try:
        while not interrupted:
            due = limit(state, key)
            remaining = due - time.time() if due is not None else 0
            if remaining <= 0:
                print(f'{key}: writer deadline or stop reached', file=sys.stderr)
                return 124
            try:
                code = process.wait(timeout=min(remaining, WAIT_POLL_INTERVAL))
                return code if code >= 0 else 128 - code
            except subprocess.TimeoutExpired:
                continue
        return 128 + interrupted
    finally:
        if process.returncode is None:
            stop_group(process)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('id')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if os.name != 'posix' or not args.command:
        parser.error('requires POSIX and a foreground command')
    try:
        return run(args.state, args.id, args.command)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f'writer guard: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
