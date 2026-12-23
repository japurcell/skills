#!/usr/bin/env python3
"""Persistent assignment scheduler. Emits host actions; controls no workers."""
import argparse
import contextlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time

VERSION = 3
LEGACY_VERSION = 2
WAIT_POLL_INTERVAL = 0.1


@contextlib.contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path) + '.lock', 'a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            if not lock.read(1):
                lock.write(b'0')
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == 'nt':
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load(path):
    if not path.exists():
        return {'version': VERSION, 'assignments': {}}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or data.get('version') not in (LEGACY_VERSION, VERSION) or not isinstance(data.get('assignments'), dict):
            raise ValueError('unsupported schema')
        source_version = data['version']
        for key, a in data['assignments'].items():
            if not isinstance(a, dict) or not isinstance(key, str) or not key or a.get('id') != key:
                raise ValueError('invalid assignment identity')
            if any(not isinstance(a.get(k), str) for k in ('agent', 'task', 'route')):
                raise ValueError('invalid assignment metadata')
            if 'worker_config' in a:
                config = a['worker_config']
                if (not isinstance(config, dict) or set(config) != {'model', 'profile', 'effort'}
                        or not all(isinstance(config[k], str) and config[k] for k in ('model', 'profile'))
                        or (config['effort'] is not None and not isinstance(config['effort'], str))):
                    raise ValueError('invalid worker configuration')
            if a.get('status') not in ('active', 'completed', 'cancelled') or a.get('phase') not in ('running', 'checkpoint', 'decision', 'extended', 'stop'):
                raise ValueError('invalid assignment status or phase')
            if any(not finite(a.get(k)) for k in ('deadline', 'checkpoint_grace')) or a['checkpoint_grace'] < 0:
                raise ValueError('invalid assignment timing')
            has_interval = 'checkpoint_interval' in a
            has_next_checkpoint = 'next_checkpoint' in a
            if has_interval != has_next_checkpoint or (source_version == LEGACY_VERSION and not has_interval):
                raise ValueError('invalid checkpoint timing')
            if has_interval and (not finite(a['checkpoint_interval']) or a['checkpoint_interval'] <= 0 or not finite(a['next_checkpoint'])):
                raise ValueError('invalid checkpoint timing')
            if 'eta' in a and not finite(a['eta']):
                raise ValueError('invalid assignment ETA')
            if a.get('phase') in ('checkpoint', 'decision') and not finite(a.get('phase_deadline')):
                raise ValueError('invalid phase deadline')
            if any(not isinstance(a.get(k), bool) for k in ('extension_used', 'stop_confirmed', 'transferred')):
                raise ValueError('invalid assignment flags')
        data['version'] = VERSION
        return data
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError(f'malformed state at {path}: {exc}') from exc


def save(path, data):
    fd, tmp = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def add_time(start, duration):
    result = start + duration
    if not finite(result):
        raise ValueError('time calculation exceeds finite range')
    return result


# The phase deadline takes priority over every overdue reminder.
PHASE_TIMERS = {
    'running': ('deadline', 'deadline_expired'),
    'checkpoint': ('phase_deadline', 'checkpoint_expired'),
    'decision': ('phase_deadline', 'checkpoint_expired'),
    'extended': ('deadline', 'extension_expired'),
}
STOP_ACTION = (
    'Check completion now. If still active, request stop immediately. '
    'If the worker controls a writer, have it stop the writer before interrupting the worker. '
    'Confirm both stopped before ownership transfer.'
)
HOST_ACTIONS = {
    'deadline_expired': 'request status by the checkpoint deadline',
    'checkpoint_expired': STOP_ACTION,
    'extension_expired': STOP_ACTION,
    'progress_reminder': 'request concise progress update',
}


def phase_deadline(assignment):
    timer = PHASE_TIMERS.get(assignment['phase'])
    return assignment[timer[0]] if timer else None


def next_timer(assignment, now):
    deadline = phase_deadline(assignment)
    if assignment['status'] != 'active' or deadline is None:
        return None
    phase = assignment['phase']
    _, expiry = PHASE_TIMERS[phase]
    reminder = assignment.get('next_checkpoint') if phase in ('running', 'extended') else None
    if now < deadline and reminder is not None and reminder < deadline:
        return reminder, 'progress_reminder'
    return deadline, expiry


def advance_timers(assignments, now):
    """Advance each due assignment once, or return the next wake if none are due."""
    events = []
    next_wake = None
    for assignment in assignments.values():
        timer = next_timer(assignment, now)
        if timer is None:
            continue
        due, kind = timer
        if due > now:
            next_wake = due if next_wake is None else min(due, next_wake)
            continue
        if kind == 'deadline_expired':
            assignment['phase'] = 'checkpoint'
            assignment['phase_deadline'] = add_time(now, assignment['checkpoint_grace'])
        elif kind == 'progress_reminder':
            assignment['next_checkpoint'] = add_time(now, assignment['checkpoint_interval'])
        else:
            assignment['phase'] = 'stop'
        events.append({'type': kind, 'assignment': assignment['id'], 'host_action': HOST_ACTIONS[kind]})
    return events, next_wake


class StrictParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs['allow_abbrev'] = False
        super().__init__(*args, **kwargs)


def parser():
    contract = ("Times are seconds: deadlines and ETAs are Unix timestamps; intervals "
                "and grace are durations. Successful operations write JSON to stdout; help writes text; "
                "errors go to stderr with exit 2, interruption exits 130, and a closed "
                "stdout exits 1. No command reads stdin. The host carries out actions. "
                "Example: scheduler.py --state work.json wait --max-wait 60")
    p = StrictParser(description=__doc__, epilog=contract)
    p.add_argument('--state', type=Path, required=True, help='session-specific state file')
    sub = p.add_subparsers(dest='cmd', required=True)
    purposes = {
        'register': 'Register an assignment with a future deadline.',
        'reusable': 'List completed workers matching the exact dispatch configuration.',
        'checkpoint': 'Record timely worker status.',
        'extend': 'Grant one extension matching the ETA recorded at the expiry checkpoint.',
        'complete': 'Mark an assignment complete.',
        'cancel': 'Cancel an assignment.',
        'confirm-stopped': 'Record verified worker and write shutdown.',
        'transfer': 'Emit permission for the host to transfer ownership.',
        'sent': 'Start the reply window at actual checkpoint dispatch after initial expiry.',
        'budget': 'Read remaining milliseconds. Null wait_ms means no legal blocking wait.',
        'tick': 'Persist and emit currently due actions.',
        'next-wake': 'Read the next timer without advancing it.',
        'wait': 'Wait for a due action or a bounded timeout.',
        'list': 'List stored assignments.',
    }
    def command(name):
        return sub.add_parser(name, help=purposes[name], description=purposes[name], epilog=contract)
    r = command('register')
    reuse = command('reusable')
    for cmd in (r, reuse):
        cmd.add_argument('--model', required=cmd is reuse, help='exact host model ID (pair with --profile)')
        cmd.add_argument('--profile', required=cmd is reuse, help='exact host worker role/profile (pair with --model)')
        cmd.add_argument('--effort', help='explicit reasoning effort; omit for host default')
    reuse.add_argument('--exclude', action='append', default=[], metavar='AGENT',
                      help='omit a worker, e.g. the author of work under independent review (repeatable)')
    for name in ('id', 'agent', 'task'):
        r.add_argument(name)
    timing = r.add_mutually_exclusive_group(required=True)
    timing.add_argument('--duration', type=float, help='seconds from registration')
    timing.add_argument('--deadline', type=float, help='future Unix timestamp in seconds')
    r.add_argument('--checkpoint', type=float, help='opt-in progress reminder interval in seconds')
    r.add_argument('--grace', type=float, default=60, help='status and decision grace in seconds (default: 60)')
    r.add_argument('--route', default='', help='coordination metadata')
    r.add_argument('--now', type=float, help='override current Unix timestamp in seconds for testing')
    for name in ('sent', 'checkpoint', 'extend', 'complete', 'cancel', 'confirm-stopped', 'transfer'):
        q = command(name)
        q.add_argument('id')
        q.add_argument('--now', type=float, help='override current Unix timestamp in seconds for testing')
        if name in ('checkpoint', 'extend'):
            q.add_argument('--eta', type=float, required=name == 'extend', help='estimated completion Unix timestamp in seconds')
        if name == 'sent':
            dispatch = q.add_mutually_exclusive_group(required=True)
            dispatch.add_argument('--at', type=float, help='actual dispatch Unix timestamp')
            dispatch.add_argument('--after-send', action='store_true',
                                  help='sample an upper bound now after a confirmed successful send')
            dispatch.add_argument('--by', type=float, help='confirmed upper bound for unobserved dispatch')
            q.add_argument('--cutoff', type=float, help='absolute Unix reply cutoff')
        if name == 'confirm-stopped':
            q.add_argument('--confirmation', required=True, help='literal worker-and-writes-stopped')
    for name in ('tick', 'wait', 'next-wake', 'budget'):
        q = command(name)
        q.add_argument('--now', type=float, help='override current Unix timestamp in seconds for testing')
        if name == 'budget':
            q.add_argument('--minimum-ms', type=int, default=0, help='host minimum wait')
            q.add_argument('--reserve-ms', type=int, default=0, help='time to leave for host dispatch')
            q.add_argument('--timeout-ms', type=int, help='operation timeout ceiling')
        if name == 'wait':
            q.add_argument('--max-wait', type=float, required=True, help='maximum wait in seconds')
    command('list')
    return p


def main():
    args = parser().parse_args()
    supplied_now = getattr(args, 'now', None)
    try:
        config = None
        if args.cmd in ('register', 'reusable') and any(
                value is not None for value in (args.model, args.profile, args.effort)):
            if not args.model or not args.profile or args.effort == '':
                raise ValueError('supply both --model and --profile; omit --effort for host default')
            config = dict(model=args.model, profile=args.profile, effort=args.effort)
        for name in ('now', 'duration', 'at', 'by', 'cutoff', 'deadline', 'checkpoint', 'grace', 'eta', 'max_wait'):
            value = getattr(args, name, None)
            if value is not None and not finite(value):
                raise ValueError(f'{name} must be finite')
        if args.cmd == 'wait' and args.max_wait < 0:
            raise ValueError('max-wait must be nonnegative')
        if args.cmd == 'budget' and (args.minimum_ms < 0 or args.reserve_ms < 0 or
                                     (args.timeout_ms is not None and args.timeout_ms <= 0)):
            raise ValueError('minimum and reserve must be nonnegative and timeout positive')
        started = time.monotonic()
        while True:
            now = time.time() if supplied_now is None else supplied_now + (time.monotonic() - started if args.cmd == 'wait' else 0)
            with locked(args.state):
                # Refresh real time after lock acquisition.
                if supplied_now is None:
                    now = time.time()
                data = load(args.state)
                assignments = data['assignments']
                if args.cmd in ('tick', 'wait'):
                    found, due_at = advance_timers(assignments, now)
                    elapsed = time.monotonic() - started
                    if args.cmd == 'tick' or found or elapsed >= args.max_wait:
                        if found:
                            save(args.state, data)
                        out = {'events': found}
                        if args.cmd == 'wait':
                            out['wait_seconds'] = min(elapsed, args.max_wait)
                        break
                    remaining = max(0, args.max_wait - elapsed)
                    pause = min(WAIT_POLL_INTERVAL, remaining)
                    if due_at is not None:
                        pause = min(pause, due_at - now)
                elif args.cmd in ('next-wake', 'budget'):
                    timers = []
                    for assignment in assignments.values():
                        timer = next_timer(assignment, now)
                        if timer is not None:
                            due, reason = timer
                            timers.append((due, reason == 'progress_reminder', assignment['id'], assignment['agent'], reason))
                    if timers:
                        due, _, assignment_id, agent, reason = min(timers)
                        out = {'wake': {'assignment': assignment_id, 'agent': agent, 'due': due, 'reason': reason}}
                        if args.cmd == 'budget':
                            milliseconds = max(0, due - now) * 1000
                            if not finite(milliseconds):
                                raise ValueError('wait exceeds finite range')
                            remaining = math.floor(milliseconds)
                            wait = min(max(0, remaining - args.reserve_ms), args.timeout_ms or remaining)
                            if wait < args.minimum_ms or not wait:
                                wait = None
                            if due <= now and reason in ('checkpoint_expired', 'extension_expired'):
                                action = HOST_ACTIONS[reason]
                            elif due <= now:
                                event = 'progress reminder' if reason == 'progress_reminder' else 'expiry'
                                action = f'Check completion now before handling {event}. Do not wait.'
                            elif wait is not None:
                                out['wake']['start_by'] = due - wait / 1000
                                action = (f'Use at most {wait} ms (wait_ms) if starting by start_by. '
                                          'Never sleep for remaining_ms. After start_by shorten to fit due. '
                                          'Recompute after any intervening operation.')
                            else:
                                action = ('No relative wait fits. Never sleep for remaining_ms. '
                                          'Arm an interruptible absolute wake at due with completion notifications. '
                                          'If unavailable report the control gap. Check completion now if late.')
                            out['wake'].update(remaining_ms=remaining, host_action=action,
                                               wait_ms=wait)
                    else:
                        out = {'wake': None}
                elif args.cmd == 'register':
                    if args.duration is not None:
                        args.deadline = add_time(now, args.duration)
                    if not args.id or args.id in assignments or args.deadline <= now or (args.checkpoint is not None and args.checkpoint <= 0) or args.grace < 0:
                        raise ValueError('duplicate ID or invalid deadline/checkpoint/grace')
                    assignment = dict(id=args.id, agent=args.agent, task=args.task, route=args.route, status='active', phase='running', deadline=args.deadline, checkpoint_grace=args.grace, extension_used=False, stop_confirmed=False, transferred=False)
                    if config is not None:
                        assignment['worker_config'] = config
                    if args.checkpoint is not None:
                        assignment.update(checkpoint_interval=args.checkpoint, next_checkpoint=add_time(now, args.checkpoint))
                    assignments[args.id] = assignment
                    out = {'registered': args.id}
                    guard = Path(__file__).resolve().with_name('guard.py')
                    if os.name == 'posix' and guard.is_file():
                        out['foreground_writer_prefix'] = [
                            'python3', str(guard), '--state', str(args.state.absolute()), args.id, '--']
                        out['host_action'] = ('For a long interruptible foreground writer, give the worker '
                                              'this prefix before the command so it stops on expiry.')
                    if args.duration is not None:
                        out.update(registered_at=now, deadline=args.deadline)
                elif args.cmd == 'list':
                    out = {'assignments': list(assignments.values())}
                elif args.cmd == 'reusable':
                    eligible = set()
                    excluded = set(args.exclude)
                    for a in assignments.values():
                        if (a['status'] == 'completed' and a['phase'] != 'stop' and not a['stop_confirmed']
                                and a.get('worker_config') == config):
                            eligible.add(a['agent'])
                        else:
                            excluded.add(a['agent'])
                    out = {'agents': sorted(eligible - excluded)}
                else:
                    if args.id not in assignments:
                        raise ValueError('unknown assignment')
                    a = assignments[args.id]
                    if args.cmd in ('checkpoint', 'extend'):
                        if a['status'] != 'active':
                            raise ValueError('assignment is not active')
                        # Refuse late actions even if no tick has processed the expiry.
                        deadline = phase_deadline(a)
                        if deadline is not None and now >= deadline:
                            raise ValueError('deadline expired; run tick for host action')
                    if args.cmd == 'sent':
                        anchor = now if args.after_send else (args.at if args.at is not None else args.by)
                        # tick/wait may have emitted the request before the host delivered it.
                        pending_send = (a['phase'] == 'checkpoint' and now < a['phase_deadline']
                                        and 'sent_at' not in a and 'dispatch_by' not in a)
                        if (a['status'] != 'active' or (a['phase'] != 'running' and not pending_send)
                                or not a['deadline'] <= anchor <= now):
                            raise ValueError('expected dispatch after initial expiry for active worker')
                        due = add_time(anchor, a['checkpoint_grace'])
                        if args.cutoff is not None:
                            due = min(due, args.cutoff)
                        a.update(phase='checkpoint', phase_deadline=due)
                        a['sent_at' if args.at is not None else 'dispatch_by'] = anchor
                        out = {'reply_by': due}
                    elif args.cmd == 'checkpoint':
                        if a['phase'] not in ('running', 'checkpoint', 'extended'):
                            raise ValueError('checkpoint unavailable')
                        if args.eta is not None:
                            a['eta'] = args.eta
                        elif a['phase'] == 'checkpoint':
                            # A previous progress estimate does not belong to this reply.
                            a.pop('eta', None)
                        if 'checkpoint_interval' in a:
                            a['next_checkpoint'] = add_time(now, a['checkpoint_interval'])
                        if a['phase'] == 'checkpoint':
                            a['phase'] = 'decision'
                            a['phase_deadline'] = add_time(now, a['checkpoint_grace'])
                        out = {'checkpointed': args.id}
                    elif args.cmd == 'extend':
                        if a['phase'] != 'decision' or a['extension_used'] or args.eta <= max(a['deadline'], now):
                            raise ValueError('extension unavailable or ETA must exceed current deadline and time')
                        if args.eta != a.get('eta'):
                            raise ValueError('extension requires the ETA from the current checkpoint reply')
                        a.update(deadline=args.eta, extension_used=True, phase='extended')
                        a.pop('phase_deadline', None)
                        out = {'extended_to': args.eta, 'on_expiry': STOP_ACTION}
                    elif args.cmd in ('complete', 'cancel'):
                        if a['status'] != 'active':
                            raise ValueError('assignment is not active')
                        a['status'] = 'completed' if args.cmd == 'complete' else 'cancelled'
                        out = {'status': a['status']}
                    elif args.cmd == 'confirm-stopped':
                        if args.confirmation != 'worker-and-writes-stopped' or a['stop_confirmed']:
                            raise ValueError('explicit worker and write shutdown confirmation required')
                        a['stop_confirmed'] = True
                        a['phase'] = 'stop'
                        out = {'stop_confirmed': True}
                    elif args.cmd == 'transfer':
                        if not a['stop_confirmed'] or a['transferred']:
                            raise ValueError('ownership transfer requires confirmed shutdown and must be new')
                        a['transferred'] = True
                        out = {'host_action': 'ownership transfer may now be performed by host'}
                if args.cmd not in ('tick', 'wait'):
                    if args.cmd not in ('list', 'next-wake', 'budget', 'reusable'):
                        save(args.state, data)
                    break
            time.sleep(pause)
        print(json.dumps(out, sort_keys=True), flush=True)
        return 0
    except BrokenPipeError:
        raise
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    try:
        try:
            code = main()
        except SystemExit as exc:
            code = exc.code
        sys.stdout.flush()
        raise SystemExit(code)
    except BrokenPipeError:
        # Prevent a second flush error during interpreter shutdown.
        sys.stdout = open(os.devnull, 'w')
        raise SystemExit(1)
    except KeyboardInterrupt:
        print('interrupted', file=sys.stderr)
        raise SystemExit(130)
