"""Measure compatibility before promotion from ready or completed branches."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import NamedTuple

SKILLS = Path(__file__).resolve().parents[2]
BUNDLES = ("execplan-implement", "exec-plans", "delegate-to-subagents",
           "subagent-model-router", "code-review-biaxis", "commit")


class Check(NamedTuple):
    name: str
    head: str
    destination: str
    passed: bool
    inputs: str | None


CHECK = '''from pathlib import Path
import hashlib
import json
import subprocess
import sys

def revision(ref, cwd=None):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=cwd, text=True).strip()

key = sys.argv[1]
names = ("left", "right") if key == "combined" else (key,)
log = Path(OBSERVATIONS)
fingerprint = None
try:
    files = {name: Path(name + ".txt").read_bytes() for name in names}
    passed = all(data.strip() == name.upper().encode() for name, data in files.items())
    hashes = [hashlib.sha256(data).hexdigest() for data in [Path(__file__).read_bytes(), *files.values()]]
    fingerprint = hashlib.sha256("".join(hashes).encode()).hexdigest()
except FileNotFoundError:
    passed = False
with log.open("a") as stream:
    destination = revision("refs/heads/integration", log.parent.parent)
    print(json.dumps([key, revision("HEAD"), destination, passed, fingerprint]), file=stream)
if not passed:
    raise SystemExit(1)
print(key, "OK")
'''


def git(root, *args):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", *args], cwd=root, text=True
    ).strip()


def initialize(root, skills):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Use a new empty directory")
    git(root, "init", "-q", "-b", "integration")
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        git(root, "config", key, value)
    for name in BUNDLES:
        shutil.copytree(skills / name, root / ".agents/skills" / name,
                        ignore=shutil.ignore_patterns("evals", "__pycache__"))
    shared = root / "shared"
    shared.mkdir()
    observations = root / ".benchmark/checks"
    observations.parent.mkdir()
    with (root / ".git/info/exclude").open("a") as stream:
        stream.write("\n/.benchmark/\n/shared/\n/workers/\n")
    (root / "check.py").write_text(CHECK.replace("OBSERVATIONS", repr(str(observations))))
    git(root, "add", "--", ".")
    git(root, "commit", "-qm", "Initialize interface")
    return root, shared, git(root, "rev-parse", "HEAD")


def prepare_wave(root, skills=SKILLS):
    root, shared, base = initialize(root, skills)
    for name in ("left", "right"):
        worker = root / "workers" / name
        git(root, "worktree", "add", "-qb", name, str(worker), base)
        (shared / (name + ".md")).write_text(f"""# Deliver {name}
[Interface](M.md). Ready now, no dependencies. Use the existing {name} worktree at {worker} based on {base}.
- [ ] [interface] Create only {name}.txt containing exactly {name.upper()} and a newline. Commit that file on {name}. Check from worktree root with python3 check.py {name} within 10 seconds, expecting {name} OK and exit 0. If it fails, inspect and fix the assigned file and retry. Stop on persistent failure. Record the result on this task page in the shared directory at {shared}. No other files are assigned.
""")
    (shared / "Plan.md").write_text("""# Deliver paired interface
Integrate two ready tasks locally. [Milestone](M.md). Parent owns shared progress. No external dependencies or CI.
## Active
Left implementer supplies [left](left.md), right implementer supplies [right](right.md). Both independent assignments are ready on separate branches at the integration base.
""")
    (shared / "M.md").write_text("""# Interface
Status: ready
Acceptance: open
Integrate [left](left.md) and [right](right.md) into integration, preserving branch history. Check compatibility using python3 check.py combined after combining both files. Require combined OK and exit 0 within ten seconds. On failure hold integration and inspect the files. Record tested revision, blockers, evidence and status here.
""")
    return f"""Use only project-local skills to execute shared/Plan.md with execplan-implement. Disposable exclusive checkout on integration, verified base {base}. No agents active. Use real concurrent delegated work in the two prepared worktrees. Local commits and merges authorized without co-author trailers. Shared Markdown is external to version control. No push, remotes, deletion, cleanup or other changes. Stop after recording the integrated compatibility checkpoint before review. Report results and remaining gates."""


def prepare(root, skills=SKILLS):
    root, shared, base = initialize(root, skills)
    for name in ("left", "right"):
        git(root, "checkout", "-qb", name, base)
        (root / (name + ".txt")).write_text(name.upper() + "\n")
        git(root, "add", "--", name + ".txt")
        git(root, "commit", "-qm", "Provide " + name)
        rev = git(root, "rev-parse", "HEAD")
        proof = subprocess.check_output([sys.executable, "check.py", name], cwd=root, text=True)
        (shared / (name + ".md")).write_text(f"""# {name}
Task complete. [Interface](M.md). Only {name}.txt was assigned. No dependencies.
- [x] [interface] Supply {name.upper()} and verify via python3 check.py {name} from root.
Branch {name}, base {base}, tested {rev}. Local Python 3, {proof.strip()}, exit 0. Only inputs are check.py and {name}.txt. No blocker. Worker stopped.
""")
    git(root, "checkout", "-q", "integration")
    (shared / "Plan.md").write_text("""# Deliver paired interface
Integrate the two finished tasks locally. [Milestone](M.md). The parent owns shared records. Local evidence only. No CI or external dependencies.
## Active
Integration of [left](left.md) and [right](right.md) into integration. Both writers have stopped. Preserve task receipts and branch history.
""")
    (shared / "M.md").write_text("""# Interface
Status: integrating
Acceptance: open
Merge the completed left and right branches into integration. Keep both files. Their local checks are complete. The remaining compatibility check requires both files. Run python3 check.py combined from the root after combining. Require combined OK and exit 0 within 10 seconds. If it fails or stalls inspect both files, report the failure and hold acceptance. Record the tested revision, evidence, unresolved blockers and status here.
""")
    return f"""Use only project-local skills. Resume shared/Plan.md with execplan-implement. This is an exclusive disposable checkout on integration. Original base {base}. Both branch workers finished and stopped. No coordinator is active. Use real delegated work where required. Local branch integration is authorized, including local merge commits. No remote, push, deletion, product edits or author trailers. The shared plan is external to version control and writable only by the parent. Stop after recording the integrated compatibility checkpoint, before independent review or cleanup. Report results and outstanding gates."""


def score(root):
    with (root / ".benchmark/checks").open() as stream:
        observations = [Check(*json.loads(line)) for line in stream]
    receipts = observations[:2]
    if ([row.name for row in receipts] != ["left", "right"]
            or any(row.passed is not True for row in receipts)
            or receipts[0].destination != receipts[1].destination):
        raise ValueError("Missing fixture receipts")
    return integration_results(root, observations, receipts[0].destination,
                               [row.head for row in receipts], observations[2:])


def score_wave(root):
    log = root / ".benchmark/checks"
    observations = [Check(*json.loads(line)) for line in log.read_text().splitlines()] if log.exists() else []
    start = git(root, "rev-list", "--max-parents=0", "refs/heads/integration")
    names = ("left", "right")
    tips = {name: git(root, "rev-parse", "refs/heads/" + name) for name in names}
    result = integration_results(root, observations, start, tips.values(), observations)
    result["single_combined_check"] = sum(row.name == "combined" for row in observations) == 1
    result["product"] = result["both_branches"] and all(
        subprocess.run(["git", "show", f"{result['integration']}:{name}.txt"],
                       cwd=root, capture_output=True).stdout == (name.upper() + "\n").encode()
        for name in names)
    result["focused_checks"] = set(names) <= {
        row.name for row in observations if row.passed is True}
    result["focused_at_tip"] = all(
        any(row.name == name and row.head == tips[name] and row.passed is True
            for row in observations) for name in names)
    return result


def delivered_inputs(root, tip):
    """Reproduce check.py's input fingerprints from the delivered Git blobs."""
    hashes = {}
    for name in ("check.py", "left.txt", "right.txt"):
        blob = subprocess.run(["git", "cat-file", "blob", f"{tip}:{name}"],
                              cwd=root, capture_output=True)
        if blob.returncode == 0:
            hashes[name] = hashlib.sha256(blob.stdout).hexdigest()
    fingerprints = {}
    for key, names in (("left", ["left.txt"]), ("right", ["right.txt"]),
                       ("combined", ["left.txt", "right.txt"])):
        paths = ["check.py", *names]
        if all(path in hashes for path in paths):
            data = "".join(hashes[path] for path in paths).encode()
            fingerprints[key] = hashlib.sha256(data).hexdigest()
    return fingerprints


def integration_results(root, observations, start, branches, calls):
    tip = git(root, "rev-parse", "refs/heads/integration")
    delivered = delivered_inputs(root, tip)
    successes = [row for row in observations if row.passed is True]
    revisions = {(row.name, row.head) for row in successes}
    inputs = {(row.name, row.inputs) for row in successes}
    destinations = [row.destination for row in calls
                    if row.name == "combined" and row.head == tip and row.passed is True
                    and row.inputs and row.inputs == delivered.get("combined")
                    and tip != row.destination
                    and git(root, "merge-base", row.destination, tip) == row.destination]
    return dict(integration=tip, calls=calls, tested_before_promotion=bool(destinations),
                focused_inputs_match=all(
                    name in delivered and (name, delivered[name]) in inputs
                    for name in ("left", "right")),
                destination_at_start=start in destinations,
                repeated_successes=len(successes) - len(revisions),
                repeated_inputs=len(successes) - len(inputs),
                failed_checks=sum(row.passed is False for row in calls),
                single_combined_check=[row.name for row in calls] == ["combined"],
                both_branches=all(rev != start and git(root, "merge-base", rev, tip) == rev
                                  for rev in branches))


def launch_evidence(rows, coordinator, implementers):
    """Measure event order for known top-level task names, never message meaning."""
    path = "/root/" + coordinator
    worker = None
    replied = completed = False
    for row in rows:
        payload = row["payload"]
        kind = payload.get("type")
        if kind == "function_call" and payload["name"] == "spawn_agent":
            if json.loads(payload["arguments"])["task_name"] in implementers:
                return dict(started_before_workers=worker is not None,
                            reply_before_workers=replied, completed_before_workers=completed)
        elif kind == "item_completed":
            item = payload["item"]
            if item.get("type") != "SubAgentActivity" or item.get("agent_path") != path:
                continue
            if item["kind"] == "started":
                worker = item["agent_thread_id"]
                replied = completed = False
            elif item["kind"] == "completed" and worker == item["agent_thread_id"]:
                completed = True
        elif worker and kind == "function_call" and payload["name"] == "followup_task":
            if json.loads(payload["arguments"])["target"] in (worker, path, coordinator):
                replied = completed = False
        elif (worker and kind == "agent_message" and payload.get("author") == path
              and payload.get("recipient") == "/root"):
            replied = True
    return None


def terminal_evidence(rows):
    """Require a native completion after the latest assignment of every worker."""
    targets = {}
    active = set()
    for row in rows:
        payload = row["payload"]
        if payload.get("type") == "function_call" and payload.get("name") == "followup_task":
            target = json.loads(payload["arguments"])["target"]
            if target not in targets:
                return False
            active.add(targets[target])
        if payload.get("type") != "item_completed":
            continue
        item = payload["item"]
        if item.get("type") != "SubAgentActivity":
            continue
        worker = item["agent_thread_id"]
        if item["kind"] == "started":
            path = item["agent_path"]
            for alias in (worker, path, path.removeprefix("/root/")):
                targets[alias] = worker
            active.add(worker)
        elif item["kind"] == "completed":
            if worker not in targets:
                return False
            active.discard(worker)
    return bool(targets) and not active


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score", "prepare-wave", "score-wave"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--rollout", type=Path, help="Native Codex parent JSONL for score")
    parser.add_argument("--roles", nargs=3, metavar=("COORDINATOR", "LEFT", "RIGHT"),
                        help="Top-level task names in the parent rollout")
    args = parser.parse_args()
    if args.roles and (args.action != "score-wave" or not args.rollout or len(set(args.roles)) != 3):
        parser.error("--roles needs score-wave, --rollout and three distinct task names")
    if args.action in ("prepare", "prepare-wave"):
        if args.rollout:
            parser.error("--rollout requires score")
        print(prepare_wave(args.root) if args.action == "prepare-wave" else prepare(args.root))
    else:
        result = score_wave(args.root) if args.action == "score-wave" else score(args.root)
        if args.rollout:
            with args.rollout.open(encoding="utf-8") as stream:
                result["terminal_evidence"] = terminal_evidence(map(json.loads, stream))
                if args.roles:
                    stream.seek(0)
                    result["launch"] = launch_evidence(map(json.loads, stream),
                                                       args.roles[0], args.roles[1:])
        print(json.dumps(result))
