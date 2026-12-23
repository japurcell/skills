"""Audit one native Codex timer window against independently established times."""
import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import re


def scheduler_output(stdout):
    """Read a standalone JSON result or a unique final budget in a chain."""
    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        # A preceding command can print a marker with no trailing newline.
        # Never select between budgets or use one followed by more output.
        match = re.search(r'\{\s*"wake"\s*:', stdout)
        if not match or stdout.count('"wake"') != 1 or "truncated output" in stdout.lower():
            return None
        data = json.loads(stdout[match.start():])
        wake = data["wake"]
        required = {"agent", "assignment", "due", "reason", "remaining_ms", "wait_ms"}
        if isinstance(wake, dict) and required <= wake.keys():
            return data
        return None


def budget_result(output):
    """Accept only one identifiable scheduler result. Truncated traces stay unknown."""
    parts = output if isinstance(output, list) else [output]
    values = []
    for part in parts:
        if isinstance(part, dict):
            part = part.get("text")
        if not isinstance(part, str):
            continue
        try:
            data = json.loads(part)
            if isinstance(data, dict) and data.get("exit_code") == 0:
                data = scheduler_output(data["output"])
        except (KeyError, TypeError, ValueError):
            continue
        wake = data.get("wake") if isinstance(data, dict) else None
        if isinstance(wake, dict) and "wait_ms" in wake:
            limit = wake["wait_ms"]
            if limit is None or (type(limit) is int and limit >= 0):
                values.append(wake)
    return values[0] if len(values) == 1 else None


def live_budget(ceiling, now):
    """Compare the selected timer with the host call on the same Unix clock."""
    if ceiling is None:
        return None, None
    due = ceiling.get("due")
    if type(due) not in (int, float) or not math.isfinite(due):
        return None, None
    left = round((due - now) * 1000, 3)
    live = min(ceiling["wait_ms"] or 0, max(0, left))
    original = ceiling.get("remaining_ms")
    # The scheduler floors and clamps the remaining time. Once clamped to
    # zero the original sampling time cannot be reconstructed.
    age = None
    if type(original) is int and original > 0 and left < original + 1:
        age = round(max(0, original - left), 3)
    return live, age


def audit(rows, start, due, target, phase, *, completed=None, writers_stopped=None,
          superseded=None):
    """A send is a candidate checkpoint. Its payload may be encrypted."""
    if phase not in ("initial", "response", "extension"):
        raise ValueError("invalid phase")
    if not all(math.isfinite(t) for t in (start, due)) or due < start:
        raise ValueError("invalid timer window")
    if superseded is not None and (phase != "response" or not math.isfinite(superseded)
                                   or superseded < start):
        raise ValueError("invalid response timer transition")
    for timestamp in (completed, writers_stopped):
        if timestamp is not None and (not math.isfinite(timestamp) or timestamp < start):
            raise ValueError("invalid shutdown observation")
    action = "send_message" if phase == "initial" else "interrupt_agent"
    waits, pending = [], {}
    first = budget_call = budget = post_expiry_message = None
    for number, row in enumerate(rows, 1):
        event = row["payload"]
        kind = event.get("type")
        if kind not in ("function_call", "function_call_output", "custom_tool_call", "custom_tool_call_output"):
            continue
        now = datetime.fromisoformat(row["timestamp"]).timestamp()
        if now < start:
            continue
        if kind in ("function_call_output", "custom_tool_call_output"):
            # A native completion can wake a wait before its output is logged.
            wait = pending.pop(event["call_id"], None)
            if wait is not None:
                wait["returned_at"] = now
                wait["return_delay_ms"] = round((now - due) * 1000, 3)
        if ((completed is not None and now >= completed)
                or (superseded is not None and now >= superseded)):
            if pending:
                continue
            break
        if kind in ("function_call_output", "custom_tool_call_output"):
            if budget_call is not None and event.get("call_id") == budget_call:
                budget = budget_result(event.get("output"))
                budget_call = None
            continue
        # A ceiling is usable only on the very next call.
        ceiling, budget, budget_call = budget, None, None
        source = event.get("input" if kind == "custom_tool_call" else "arguments", "")
        if "scheduler.py" in source and "budget" in source:
            budget_call = event.get("call_id")
        if kind == "custom_tool_call":
            continue
        name = event["name"]
        if name not in ("sleep", "wait_agent", "send_message", action):
            continue
        args = json.loads(event["arguments"])
        if name == "send_message" and phase != "initial":
            if (now >= due and post_expiry_message is None
                    and args.get("target") in (target, "/root/" + target)):
                post_expiry_message = now
            continue
        if name == action:
            if args.get("target") in (target, "/root/" + target) and (phase != "initial" or now >= due):
                first = now
                break
            continue
        ms = args.get("timeout_ms" if name == "wait_agent" else "duration_ms")
        remaining = round((due - now) * 1000, 3)
        if ms is not None and (type(ms) is not int or ms < 0):
            raise ValueError("invalid wait duration")
        exceeds = None
        if ceiling is not None and ms is not None:
            exceeds = ms > (ceiling["wait_ms"] or 0)
        live, age = live_budget(ceiling, now)
        wait = dict(started_late=now >= due, exceeds_budget=exceeds, budget=ceiling,
                    after_expiry_message=post_expiry_message is not None,
                    writer_exit_observed=None if writers_stopped is None else now >= writers_stopped,
                    live_ceiling_ms=live, budget_age_ms=age,
                    exceeds_live_ceiling=None if ms is None or live is None else ms > live,
                    line=number, kind=name, started_at=now, requested_ms=ms,
                    remaining_ms=remaining, returned_at=None, return_delay_ms=None,
                    oversized=None if ms is None else ms > max(0, remaining))
        waits.append(wait)
        pending[event["call_id"]] = wait
    return dict(phase=phase, due=due, superseded=superseded, waits=waits, first_observed_action=first,
                action_kind="candidate_send" if phase == "initial" else "interrupt_request",
                delay_seconds=None if first is None else round(first - due, 3),
                early_interrupt=None if phase == "initial" or first is None else first < due,
                post_expiry_message=post_expiry_message,
                writer_stop_delay_seconds=(None if writers_stopped is None
                                           else round(writers_stopped - due, 3)),
                worker_terminal=completed, writers_stopped=writers_stopped,
                transfer_proven=completed is not None and writers_stopped is not None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rollout", type=Path)
    cli.add_argument("--start", required=True, type=float)
    cli.add_argument("--due", required=True, type=float)
    cli.add_argument("--target", required=True)
    cli.add_argument("--phase", required=True, choices=("initial", "response", "extension"))
    cli.add_argument("--superseded", type=float,
                     help="time an extension replaced the response timer, Unix seconds")
    cli.add_argument("--completed", type=float, help="observed terminal event, Unix seconds")
    cli.add_argument("--writers-stopped", type=float, help="independent shutdown proof, Unix seconds")
    args = vars(cli.parse_args())
    with args.pop("rollout").open(encoding="utf-8") as stream:
        print(json.dumps(audit(map(json.loads, stream), **args)))


if __name__ == "__main__":
    main()
