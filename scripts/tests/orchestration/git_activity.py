"""Count Git processes in a disposable fixture's Trace2 event stream."""
import argparse
from collections import Counter
import json
from pathlib import Path


def summarize(rows):
    """Count starts once per session. Keep Git's internal children separate."""
    commands = {}
    nested = 0
    for row in rows:
        event = row["event"]
        if event not in ("start", "cmd_name", "exit"):
            continue
        sid = row["sid"]
        if "/" in sid:
            nested += event == "start"
            continue
        if event == "start":
            if sid in commands:
                raise ValueError("duplicate Git session start")
            commands[sid] = {"name": "unknown", "code": None}
        elif sid not in commands:
            raise ValueError("missing Git session start")
        elif event == "cmd_name":
            commands[sid]["name"] = row["name"]
        else:
            if commands[sid]["code"] is not None or type(row["code"]) is not int:
                raise ValueError("invalid Git exit record")
            commands[sid]["code"] = row["code"]
    if not commands:
        raise ValueError("no top-level Git starts observed")
    operations = Counter(command["name"] for command in commands.values())
    codes = [cmd["code"] for cmd in commands.values()]
    succeeded, unknown = codes.count(0), codes.count(None)
    return dict(started=len(commands), operations=dict(operations), nested=nested,
                succeeded=succeeded, failed=len(commands) - succeeded - unknown, unknown=unknown)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("events", type=Path)
    with cli.parse_args().events.open(encoding="utf-8") as stream:
        print(json.dumps(summarize(map(json.loads, stream)), sort_keys=True))
