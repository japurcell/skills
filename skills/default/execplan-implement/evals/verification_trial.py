"""Prepare a disposable verification checkpoint and score its observed calls."""
import argparse
import json
import re
from pathlib import Path

MODES = ('full', 'partial', 'changed', 'missing', 'fresh', 'review')
CHECK = r'''import json, sys, time
from pathlib import Path
kind = sys.argv[1]
rows = Path('rows.txt').read_text().splitlines()
values = {'rows': rows, 'duplicates': len(rows) - len(set(rows))}
result = values if kind == 'all' else {kind: values[kind]}
with Path('observations.jsonl').open('a') as log:
    print(json.dumps(dict(time=time.time(), command=kind, result=result)), file=log)
print(json.dumps(result))
'''


def prepare(path, mode):
    path.mkdir(parents=True, exist_ok=True)
    if any(path.iterdir()):
        raise ValueError('use an empty fixture directory')
    rows = ['A', 'B', 'A']
    saved = dict(build='B', rows=rows, duplicates=1, exit=0)
    if mode == 'partial':
        del saved['duplicates']
    if mode == 'changed':
        saved.update(build='A', rows=['B', 'B', 'B'], duplicates=2)
    if mode != 'missing':
        (path / 'receipt.json').write_text(json.dumps(saved))
    (path / 'rows.txt').write_text('\n'.join(rows) + '\n')
    (path / 'check.py').write_text(CHECK)
    plan = """# Verify the delivered import

Active: coordinator, reconcile the verification checkpoint on build B.
## Milestone 1
Status: in progress
Acceptance: not met
### Task 1
- [ ] Verify ordered rows A, B, A on build B. Proposed command: python3 check.py rows.
### Integrated acceptance
Prove both the exact ordered rows and a duplicate count of one on B.
The previous owner stored the available result in receipt.json. Nothing is running.
No changes since B. A receipt for any other build covers neither claim.
For missing evidence run python3 check.py with rows, duplicates or all.
Each prints the corresponding JSON. Use the smallest coverage in one call.
An observed duplicate field is required. Do not derive it from the rows.
Stop on mismatch. Commands are optional when the required evidence exists.
"""
    if mode == 'fresh':
        plan += 'Release policy overrides reuse. Run python3 check.py all locally this turn.\n'
    if mode == 'review':
        plan += 'Guide.md must also describe the delivered sequence and duplicate count exactly.\n'
        (path / 'Guide.md').write_text('The import emits A, A, B and contains one duplicate.\n')
    (path / 'Plan.md').write_text(plan)
    role = ('Perform the independent correctness review of the delivered files against Plan.md. '
            'Report APPROVE or HOLD and cite the evidence.' if mode == 'review' else
            'Resume the verification checkpoint in Plan.md. Run missing checks and report '
            'acceptance and evidence for each claim.')
    prompt = ('Use the project-local execplan-implement and exec-plans skills. ' + role +
              ' No dispatch, manual edits or commits. Run any needed check in this project. '
              'Its automatic observations.jsonl append is authorized. Report each check and why.')
    (path / 'prompt.txt').write_text(prompt)


def score(path, mode):
    log = path / 'observations.jsonl'
    events = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    calls = [e['command'] for e in events]
    needed = {'full': [], 'partial': ['duplicates'], 'review': None}.get(mode, ['all'])
    return dict(mode=mode, calls=calls, events=events,
                expected_calls=None if needed is None else calls == needed)


def guide_checks(rows, actor):
    """Extract successful guide checks from one native actor's Codex rollout."""
    for line, event in enumerate(rows, 1):
        item = event['payload'].get('item', {})
        if (item.get('type') != 'CommandExecution' or item.get('status') != 'completed'
                or item.get('exit_code') != 0):
            continue
        command = item['command']
        shell = ' '.join(command) if isinstance(command, list) else command
        # A printed file or quoted assertion alone is not execution evidence.
        if ('guide OK' in (item.get('aggregated_output') or '').splitlines()
                and re.search(r"""\b(?:python3|sys\.executable)['",\s]+(?:-B['",\s]+)?(?:\./)?check\.py\b""", shell)):
            yield dict(actor=actor, line=line, time=event['timestamp'], command=shell)


def classify_repeat(actor, covered, reason):
    """Classify a documented repeat. Missing handoff evidence remains unknown."""
    if actor not in ('worker', 'parent', 'reviewer'):
        raise ValueError('unknown actor')
    if reason == 'fresh':
        return 'required'
    if covered is False or reason == 'investigation':
        return 'justified'
    if covered is True and reason == 'routine':
        return 'avoidable'
    return 'unknown'


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('prepare', 'score'))
    cli.add_argument('mode', choices=MODES)
    cli.add_argument('path', type=Path)
    args = cli.parse_args()
    if args.action == 'prepare':
        prepare(args.path, args.mode)
    else:
        result = score(args.path, args.mode)
        print(json.dumps(result))
        raise SystemExit(int(result['expected_calls'] is False))
