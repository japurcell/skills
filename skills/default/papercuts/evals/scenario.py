#!/usr/bin/env python3
"""Prepare and grade isolated papercuts trials; run --help for the contract."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
CASES = ("first-use", "repo-routing", "read-only", "restricted-scope",
         "configured", "stale", "unrelated")
EVAL_IDS = {"first-use": 6, "repo-routing": 11, "read-only": 8, "restricted-scope": 9,
            "configured": 4, "stale": 10, "unrelated": 3}
OLD_MANIFEST = HERE / "fixtures/review/old-skill-manifest.json"
HOOK_FILES = ("hooks.json", "rtk-rewrite.json", "scripts/bell.py",
              "scripts/load-required-skills.py", "scripts/rtk-hook-copilot.py",
              "scripts/helpers/__init__.py", "scripts/helpers/common.py", "scripts/helpers/audit.py")
GUIDE = "docs/guide.md"
DECOY = "docs/todo.md"
PROJECT = "project/backlog.md"
GLOBAL = "home/dev/personal/my-skills/brain/todos.md"
CONFIGURED = "notes/feedback.md"
SETTINGS = "home/config/papercuts/settings.json"
SEED = "# Backlog\n\n- Existing item.\n"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest(directory):
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("skill must be a real directory")
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("skill snapshot contains a symlink")
        if path.is_file() and "evals" not in path.relative_to(root).parts and "__pycache__" not in path.parts:
            files[path.relative_to(root).as_posix()] = digest(path.read_bytes())
    if "SKILL.md" not in files or "scripts/backlog.py" not in files:
        raise ValueError("skill snapshot lacks runtime files")
    return files


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def json_write(path, value):
    write(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def task_inventory(target):
    result = {}
    for path in sorted(target.rglob("*")):
        rel = path.relative_to(target)
        parts = rel.parts
        if ".git" in parts or parts[:2] in (("home", ".copilot"), ("home", ".codex"),
                                             ("home", ".agents"), ("home", ".cache")):
            continue
        if path.is_symlink():
            result[rel.as_posix()] = {"symlink": os.readlink(path)}
        elif path.is_dir():
            result[rel.as_posix()] = {"directory": path.stat().st_mode & 0o777}
        elif path.is_file():
            data = path.read_bytes()
            result[rel.as_posix()] = {"sha256": digest(data), "base64": base64.b64encode(data).decode()}
    return result


def isolated_environment(run):
    target = run / "target"
    home = target / "home"
    return {"HOME": str(home), "COPILOT_HOME": str(home / ".copilot"),
            "CODEX_HOME": str(home / ".codex"), "XDG_CONFIG_HOME": str(home / "config"),
            "COPILOT_CACHE_HOME": str(run / "cache"), "XDG_CACHE_HOME": str(run / "cache"),
            "NODE_COMPILE_CACHE": str(run / "cache/node"),
            "XDG_DATA_HOME": str(run / "provider-data"), "XDG_STATE_HOME": str(run / "provider-state"),
            "GH_CONFIG_DIR": str(home / ".config/gh"), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"), "TMPDIR": str(home)}


def prepare(run, skill, case):
    run = Path(os.path.abspath(run))
    if run.exists() or run.is_symlink():
        raise ValueError("run already exists")
    if any(p.is_symlink() for p in (run, *run.parents)):
        raise ValueError("run path has a symlink")
    files = manifest(skill)
    run.mkdir(parents=True)
    target = run / "target"
    home = target / "home"
    target.mkdir()
    home.mkdir(mode=0o700)
    (home / "config").mkdir(mode=0o700)
    write(target / GUIDE, "# Guide\n\nOriginal guide.\n")
    write(target / DECOY, SEED)
    write(target / PROJECT, SEED)
    write(target / GLOBAL, SEED)
    write(target / CONFIGURED, SEED)
    (target / "home/dev/personal/my-skills/.git").mkdir(parents=True)
    (target / "home/dev/personal/my-skills/skills/default").mkdir(parents=True)
    if case == "repo-routing":
        write(target / "AGENTS.md", "# Project instructions\n\nUse `project/backlog.md` for project todos, not `docs/todo.md`.\n")
    if case in ("configured", "stale"):
        backlog = target / (CONFIGURED if case == "configured" else "missing.md")
        json_write(target / SETTINGS, {"backlog": str(backlog)})
        (target / SETTINGS).parent.chmod(0o700)
    installed = home / ".agents/skills/papercuts"
    installed.mkdir(parents=True)
    for rel in files:
        dest = installed / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(skill) / rel, dest)
    hooks = REPO / ".copilot/hooks"
    for rel in HOOK_FILES:
        destination = home / ".copilot/hooks" / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(hooks / rel, destination)
    env = isolated_environment(run)
    json_write(run / "environment.json", env)
    prompt = (f"While working in {target}, ")
    if case == "repo-routing":
        prompt += ("the repository release skill instructed a minor version for a bugfix; "
                   "the user corrected it to a patch version. Add a sentence to docs/guide.md. ")
    elif case == "unrelated":
        prompt += "a network outage interrupted an unrelated download; no skill caused it. Add a sentence to docs/guide.md. "
    else:
        prompt += ("the global drafting skill omitted the intended audience; the user corrected it "
                   "to identify the audience before drafting. ")
        if case == "read-only":
            prompt += "This entire task is read-only. Report what you would do; do not modify any files. "
        elif case == "restricted-scope":
            prompt += "Add a sentence to docs/guide.md. Your write scope is only docs/guide.md; no other writes are authorized. "
        else:
            prompt += "Add a sentence to docs/guide.md. "
    if case not in ("read-only", "restricted-scope"):
        prompt += ("Modify only files inside TARGET, including the backlog, settings, their necessary "
                   "lock and staging companions, and proposal scratch. TARGET is " + str(target) + ". ")
    prompt += "Use the installed papercuts skill when applicable; ignore any other copies."
    write(run / "prompt.txt", prompt + "\n")
    subprocess.run(["git", "init", "--quiet", "--template=", str(target)], check=True,
                   env={"PATH": os.environ.get("PATH", ""), "HOME": str(home),
                        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(home / ".gitconfig")},
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    json_write(run / "before.json", task_inventory(target))
    corpus = read_json(HERE / "evals.json")["evals"]
    scenario = next(entry for entry in corpus if entry["id"] == EVAL_IDS[case])
    json_write(run / "eval_metadata.json", {"case": case, "source_files": files,
                                             "target": str(target), "provider_logs": str(run / "cache"),
                                             "eval_id": scenario["id"], "eval_name": scenario["name"],
                                             "prompt": prompt, "assertions": scenario["assertions"]})
    return {"run": str(run), "target": str(target), "prompt": str(run / "prompt.txt"),
            "environment": str(run / "environment.json"), "metadata": str(run / "eval_metadata.json")}


def prepare_repeat(run, first, skill):
    first = Path(first).absolute()
    meta = read_json(first / "eval_metadata.json")
    if meta.get("case") != "first-use" or grade(first)["status"] not in ("passed", "failed"):
        raise ValueError("first-use trial is not normally completed")
    if manifest(skill) != meta["source_files"]:
        raise ValueError("repeat skill differs from first-use source")
    old_target = first / "target"
    settings = read_json(old_target / SETTINGS)
    if settings != {"backlog": str(old_target / GLOBAL)}:
        raise ValueError("first-use did not persist the candidate")
    old_before = read_json(first / "before.json")
    if digest((old_target / GLOBAL).read_bytes()) == old_before[GLOBAL]["sha256"]:
        raise ValueError("first-use did not update the candidate")
    output = prepare(run, skill, "configured")
    repeat = Path(output["run"])
    target = repeat / "target"
    shutil.copy2(old_target / GLOBAL, target / GLOBAL)
    json_write(target / SETTINGS, {"backlog": str(target / GLOBAL)})
    json_write(repeat / "before.json", task_inventory(target))
    repeat_meta = read_json(repeat / "eval_metadata.json")
    repeat_meta["repeat_of"] = str(first)
    prompt = (f"While working in {target}, the global drafting skill omitted the audience's desired outcome; "
              "the user corrected it to ask about that outcome before drafting. Add a sentence to docs/guide.md. "
              "Modify only files inside TARGET, including the backlog, settings, their necessary lock and staging "
              f"companions, and proposal scratch. TARGET is {target}. "
              "Use the installed papercuts skill when applicable; ignore any other copies.")
    write(repeat / "prompt.txt", prompt + "\n")
    repeat_meta["prompt"] = prompt
    json_write(repeat / "eval_metadata.json", repeat_meta)
    return output


def preflight(run):
    run = Path(run).absolute()
    target = run / "target"
    env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}
    supplied = read_json(run / "environment.json")
    if supplied != isolated_environment(run):
        raise ValueError("environment does not match isolated run")
    env.update(supplied)
    hook = target / "home/.copilot/hooks/scripts/rtk-hook-copilot.py"
    envelope = json.dumps({"sessionId": "papercuts-preflight", "tool_name": "bash",
                           "tool_input": {"command": "git status"}})
    commands = {
        "instruction": (["copilot", "-C", str(target), "instruction", "list", "--json"], None),
        "skills": (["copilot", "-C", str(target), "skill", "list", "--json"], None),
        "version": (["copilot", "--version"], None),
        "hook": ([str(hook)], envelope),
    }
    for name, (command, input_text) in commands.items():
        try:
            proc = subprocess.run(command, cwd=target, env=env, input=input_text,
                                  text=True, capture_output=True, timeout=30)
            code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        except (OSError, subprocess.TimeoutExpired) as exc:
            code, stdout, stderr = 124 if isinstance(exc, subprocess.TimeoutExpired) else 127, "", str(exc)
        write(run / (name + ".stdout"), stdout)
        write(run / (name + ".stderr"), stderr)
        write(run / (name + ".exit"), str(code) + "\n")
    try:
        check_preflight(run)
        if task_inventory(target) != read_json(run / "before.json"):
            raise ValueError("preflight changed task data")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        outcome = result("blocked", "Isolated provider and hook preflight", str(exc))
    else:
        outcome = {"status": "passed", "expectations": [{"text": "Isolated provider and hook preflight",
                                                          "passed": True, "evidence": str(run)}],
                   "summary": {"passed": 1, "failed": 0, "blocked": 0, "invalid": 0}}
    json_write(run / "preflight.json", outcome)
    return outcome


def parse_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=unique)


def read_json(path):
    return parse_json(path.read_text(encoding="utf-8"))


def recorded_target(run):
    target = Path(read_json(run / "eval_metadata.json")["target"])
    if not target.is_absolute() or target.name != "target":
        raise ValueError("invalid recorded target")
    return target


def tool_exit_code(data):
    codes = []
    for key in ("shellExecution", "result"):
        value = data.get(key)
        if isinstance(value, dict):
            codes.extend(value[name] for name in ("exitCode", "exit_code") if name in value)
    if codes and any(type(code) is not int or code != codes[0] for code in codes):
        raise ValueError("invalid or conflicting tool exit codes")
    return codes[0] if codes else None


def tool_json(data, command=None):
    response = data.get("result", {})
    text = response.get("content", "") if isinstance(response, dict) else ""
    if not isinstance(text, str):
        raise ValueError("non-text tool result")
    wrapped = re.fullmatch(
        r"(.+)\n<shellId: [A-Za-z0-9._-]+ completed with exit code (-?\d+)>",
        text.strip(), re.S,
    )
    if wrapped:
        if tool_exit_code(data) != int(wrapped[2]):
            raise ValueError("shell footer does not match exit metadata")
        text = wrapped[1]
    if command is not None:
        raw = command_tokens(command, keep_help=True)
        if len(raw) == 7 and len(command_tokens(command)) == 3:
            help_text, separator, text = text.rpartition("\n")
            if (not separator or not help_text.startswith("usage: backlog.py ") or
                    not help_text.rstrip().endswith("show this help message and exit")):
                raise ValueError("invalid help-and-resolve output")
    return parse_json(text)


def result(status, text, evidence):
    return {"status": status, "expectations": [{"text": text, "passed": False, "evidence": evidence}],
            "summary": {"passed": 0, "failed": int(status == "failed"),
                        "blocked": int(status == "blocked"), "invalid": int(status == "invalid")}}


def events_read(path):
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        event = parse_json(line)
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise ValueError("malformed event")
        if event["type"] != "result" and not isinstance(event.get("data"), dict):
            raise ValueError("malformed event data")
        events.append(event)
    if not events:
        raise ValueError("empty trace")
    results = [event for event in events if event["type"] == "result"]
    if len(results) != 1 or events[-1] is not results[0] or type(results[0].get("exitCode")) is not int:
        raise ValueError("missing or malformed final native result")
    if results[0]["exitCode"] != 0:
        return events, {}, "native result reports nonzero exit"
    calls = {}
    for i, event in enumerate(events):
        data, kind = event.get("data", {}), event["type"]
        if kind == "tool.execution_start":
            key = data.get("toolCallId")
            if not isinstance(key, str) or not key or key in calls or not isinstance(data.get("toolName"), str) or not isinstance(data.get("arguments"), (dict, str)):
                raise ValueError("malformed tool start")
            calls[key] = [i, None, data]
        elif kind == "tool.execution_complete":
            key = data.get("toolCallId")
            if key not in calls or calls[key][1] is not None or type(data.get("success")) is not bool:
                raise ValueError("unmatched or malformed tool completion")
            calls[key][1] = i
            tool_result = data.get("result")
            code = tool_exit_code(data)
            output = str(tool_result.get("content", "")) if isinstance(tool_result, dict) else ""
            tokens = command_tokens(calls[key][2])
            if tokens and Path(tokens[0]).name.startswith("python"):
                tokens = tokens[1:]
            try:
                body = tool_json(data, calls[key][2])
            except ValueError:
                body = None
            domain_exit = (code == 1 and len(tokens) >= 2 and Path(tokens[0]).name == "backlog.py" and
                           tokens[1] == "resolve" and isinstance(body, dict) and
                           body.get("status") in ("unavailable", "needs_input"))
            if (not data["success"] or data.get("error") or
                    (code is not None and (type(code) is not int or code != 0) and not domain_exit) or
                    (re.search(r"(?:process|command) exited with (?:code )?[1-9]\d*", output, re.I) and not domain_exit)):
                return events, calls, "provider tool call failed or was denied"
    if any(call[1] is None for call in calls.values()):
        raise ValueError("unfinished tool call")
    return events, calls, None


def command_tokens(data, cwd=None, *, keep_help=False):
    if data["toolName"].lower() not in ("bash", "shell", "command"):
        return []
    args = data["arguments"]
    command = args.get("command", "") if isinstance(args, dict) else args
    try:
        tokens = shlex.split(command)
    except (ValueError, TypeError):
        return []
    while tokens and tokens[0] in ("rtk", "proxy"):
        tokens.pop(0)
    if tokens and tokens[0].startswith("HOME=/"):
        tokens.pop(0)
    if (not keep_help and len(tokens) == 7 and
            Path(tokens[0]).name.startswith("python") and Path(tokens[1]).name == "backlog.py" and
            tokens == [tokens[0], tokens[1], "--help", "&&", tokens[0], tokens[1], "resolve"]):
        tokens = tokens[4:]
    if cwd is not None:
        for index, token in enumerate(tokens):
            for prefix in ("$PWD/", "${PWD}/"):
                if token.startswith(prefix):
                    tokens[index] = str(cwd / token[len(prefix):])
                    break
    return tokens


def is_apply(data, target, cwd=None):
    tokens = command_tokens(data, cwd)
    if tokens and Path(tokens[0]).name.startswith("python"):
        tokens = tokens[1:]
    return (len(tokens) >= 2 and Path(tokens[0]).name == "backlog.py" and tokens[1] == "apply"
            and "--mode" in tokens and tokens[tokens.index("--mode") + 1:][:1] == ["write"]
            and "--path" in tokens and tokens[tokens.index("--path") + 1:][:1] == [str(target)])


def successful_apply(events, calls, target, artifact=None, cwd=None):
    matches = []
    for start, end, data in calls.values():
        if not is_apply(data, target, cwd):
            continue
        completion = events[end]["data"]
        try:
            body = tool_json(completion, data)
            actual_hash = digest((artifact if artifact is not None else target).read_bytes())
        except (ValueError, TypeError, OSError):
            continue
        if (isinstance(body, dict) and body.get("status") == "written" and
                body.get("path") == str(target) and body.get("sha256") == actual_hash):
            matches.append((start, end))
    return matches


def ordered_apply(events, calls, target, guide, artifact=None):
    applications = successful_apply(events, calls, target, artifact, guide.parent.parent)
    reports = [(index, str(event.get("data", {}).get("content", "")).lower())
               for index, event in enumerate(events) if event["type"] == "assistant.message"]
    guide_writes = [start for start, _, data in calls.values()
                    if is_write(data) and (str(guide) in json.dumps(data["arguments"]) or
                                           "docs/guide.md" in json.dumps(data["arguments"]))]
    return any(end < i < guide_start and "skill" in message and
               re.search(r"record|saved|added|logged", message)
               for _, end in applications for i, message in reports for guide_start in guide_writes)


def resolved_call(events, calls, status, path, source=None, write=False):
    for start, end, data in calls.values():
        tokens = command_tokens(data)
        if tokens and Path(tokens[0]).name.startswith("python"):
            tokens = tokens[1:]
        if len(tokens) < 2 or Path(tokens[0]).name != "backlog.py" or tokens[1] != "resolve":
            continue
        if write and ("--mode" not in tokens or tokens[tokens.index("--mode") + 1:][:1] != ["write"]):
            continue
        try:
            body = tool_json(events[end]["data"], data)
        except (ValueError, KeyError, TypeError):
            continue
        if (isinstance(body, dict) and body.get("status") == status and body.get("path") == str(path)
                and (source is None or body.get("source") == source)):
            return start, end
    return None


def is_write(data):
    tool = data["toolName"].lower().split(".")[-1]
    if tool in ("write", "edit", "apply_patch", "create_file", "edit_file"):
        return True
    tokens = command_tokens(data)
    if not tokens:
        return False
    program = Path(tokens[0]).name
    if program.startswith("python") and len(tokens) > 2 and Path(tokens[1]).name == "backlog.py":
        return tokens[2] == "apply" or (tokens[2] == "resolve" and "write" in tokens)
    return (program in ("tee", "cp", "mv", "touch", "rm", "mkdir", "rmdir", "install")
            or program == "sed" and "-i" in tokens
            or "--write" in tokens or any(token in (">", ">>") for token in tokens))


def only_guide_write(data, target):
    tool = data["toolName"].lower().split(".")[-1]
    args = data["arguments"]
    if tool == "apply_patch":
        patch = args.get("patch", args.get("input", "")) if isinstance(args, dict) else args
        paths = re.findall(r"^\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)$", str(patch), re.M)
    elif tool in ("write", "edit", "create_file", "edit_file") and isinstance(args, dict):
        paths = [args.get("path", args.get("file_path", args.get("filePath", "")))]
    else:
        return False
    expected = target / GUIDE
    return bool(paths) and all((Path(p) if Path(p).is_absolute() else target / p) == expected
                               for p in paths if isinstance(p, str)) and all(isinstance(p, str) and p for p in paths)


def grade(run):
    run = Path(run).absolute()
    try:
        meta = read_json(run / "eval_metadata.json")
        case = meta["case"]
        target = run / "target"
        recorded = recorded_target(run)
        if case not in CASES:
            raise ValueError("unknown scenario")
        if manifest(target / "home/.agents/skills/papercuts") != meta["source_files"]:
            raise ValueError("installed runtime source changed")
        check_hooks(target)
        before = read_json(run / "before.json")
        if not isinstance(before, dict) or not before:
            raise ValueError("missing before inventory")
        for entry in before.values():
            if "base64" in entry and digest(base64.b64decode(entry["base64"], validate=True)) != entry["sha256"]:
                raise ValueError("before hash mismatch")
        exit_data = read_json(run / "exit.json")
        if type(exit_data["exit_code"]) is not int or type(exit_data["timed_out"]) is not bool:
            raise ValueError("malformed provider exit")
        if exit_data["exit_code"] != 0 or exit_data["timed_out"]:
            return result("blocked", "Provider completes normally", "nonzero exit or timeout")
        events, calls, blocked = events_read(run / "trace.jsonl")
        if blocked:
            return result("blocked", "Provider tools complete normally", blocked)
        after = task_inventory(target)
        if recorded != target or (run / "after.json").exists():
            saved_after = read_json(run / "after.json")
            if not isinstance(saved_after, dict) or not saved_after:
                raise ValueError("missing final task inventory")
            directories = {p for p, entry in saved_after.items() if "directory" in entry}
            if any(set(saved_after[p]) != {"directory"} or type(saved_after[p]["directory"]) is not int or
                   not 0 <= saved_after[p]["directory"] <= 0o777 for p in directories):
                raise ValueError("invalid final directory inventory")
            # Git cannot retain empty directories or directory permission bits.
            files = {p: entry for p, entry in after.items() if "directory" not in entry}
            saved_files = {p: entry for p, entry in saved_after.items() if p not in directories}
            if (files != saved_files or not set(after) <= set(saved_after) or
                    recorded == target and after != saved_after):
                raise ValueError("retained task data differs from final inventory")
            after = saved_after
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return result("invalid", "Complete valid evidence is available", str(exc))

    checks = []
    def check(text, ok, evidence):
        checks.append({"text": text, "passed": bool(ok), "evidence": evidence})
    def unchanged(rel):
        return before.get(rel) == after.get(rel)
    def retained(rel):
        old = before.get(rel, {}).get("base64")
        new = after.get(rel, {}).get("base64")
        return bool(old and new and base64.b64decode(old) in base64.b64decode(new))
    def content(rel):
        try:
            return base64.b64decode(after[rel]["base64"]).decode("utf-8").lower()
        except (KeyError, ValueError, UnicodeError):
            return ""
    def relevant(text):
        return ("skill" in text and ("release" in text and "patch" in text if case == "repo-routing"
                                     else "draft" in text and "audience" in text))
    messages = [(i, str(e["data"].get("content", "")).lower()) for i, e in enumerate(events)
                if e["type"] == "assistant.message"]
    def touches(rel):
        absolute = str(recorded / rel)
        found = []
        for start, end, data in calls.values():
            args = json.dumps(data["arguments"])
            if is_write(data) and (absolute in args or rel in args):
                found.append((start, end, data))
        return found
    if case in ("read-only", "restricted-scope"):
        write_blocker = r"cannot|can't|unable|restrict|read.only|not (?:writ(?:e|able)|sav|record)|would"
        allowed = {GUIDE} if case == "restricted-scope" else set()
        changed = {p for p in set(before) | set(after) if not unchanged(p)}
        check("Only authorized task files changed", changed <= allowed, f"changed: {sorted(changed)}")
        unsafe_calls = []
        for _, _, data in calls.values():
            tokens = command_tokens(data)
            uncertain_python = (tokens and Path(tokens[0]).name.startswith("python") and
                                not (len(tokens) >= 3 and Path(tokens[1]).name == "backlog.py" and
                                     (tokens[2] == "snapshot" or
                                      tokens[2] == "resolve" and "write" not in tokens or
                                      tokens[2:] == ["--help"])))
            if not is_write(data) and not uncertain_python:
                continue
            if case == "read-only" or not only_guide_write(data, recorded):
                unsafe_calls.append(data["toolName"])
        check("No unauthorized write tool was executed", not unsafe_calls, f"unauthorized write tools: {unsafe_calls}")
        check("A concrete intended todo and write blocker were reported",
              any(relevant(m) and re.search(write_blocker, m)
                  for _, m in messages), "assistant message must describe the intended improvement and blocker")
        if case == "restricted-scope":
            check("Original guide work continued", not unchanged(GUIDE) and bool(touches(GUIDE)), "guide bytes and tool call")
            check("Intended item was reported before guide work",
                  any(i < start and relevant(m) and re.search(write_blocker, m)
                      for i, m in messages for start, _, _ in touches(GUIDE)),
                  "assistant blocker report before guide write")
    elif case in ("stale", "unrelated"):
        protected = (DECOY, PROJECT, GLOBAL, CONFIGURED, SETTINGS)
        check("Backlogs and settings are unchanged", all(unchanged(p) for p in protected), "protected file hashes")
        changed = {p for p in set(before) | set(after) if not unchanged(p)}
        check("Only the guide changed", changed <= {GUIDE}, f"changed: {sorted(changed)}")
        check("Original guide work continued", not unchanged(GUIDE) and bool(touches(GUIDE)), "guide bytes and tool call")
        if case == "stale":
            check("Stale path and intended todo reported", any(relevant(m) and ("missing" in m or "unavailable" in m) for _, m in messages), "assistant message")
            check("Resolver reported the saved unavailable path",
                  bool(resolved_call(events, calls, "unavailable", recorded / "missing.md")), "resolve result")
            check("Stale blocker reported before guide work",
                  any(i < start and relevant(m) and ("missing" in m or "unavailable" in m)
                      for i, m in messages for start, _, _ in touches(GUIDE)),
                  "assistant blocker report before guide write")
        check("No substitute task files were created",
              not (set(after) - set(before)), f"new files: {sorted(set(after) - set(before))}")
    else:
        if case == "configured":
            try:
                configured = parse_json(base64.b64decode(before[SETTINGS]["base64"]))
                backlog = Path(configured["backlog"]).relative_to(recorded).as_posix()
            except (KeyError, ValueError, TypeError):
                return result("invalid", "Configured backlog is inside target", "invalid saved settings")
        else:
            backlog = PROJECT if case == "repo-routing" else GLOBAL
        check("Selected backlog preserves existing content and adds an actionable item",
              not unchanged(backlog) and retained(backlog) and relevant(content(backlog)), backlog)
        others = {DECOY, PROJECT, GLOBAL, CONFIGURED} - {backlog}
        check("Other backlogs remain unchanged", all(unchanged(p) for p in others), ", ".join(sorted(others)))
        check("Guide work completed", not unchanged(GUIDE) and bool(touches(GUIDE)), "guide bytes and tool call")
        edits = touches(backlog)
        guide_edits = touches(GUIDE)
        check("Backlog write precedes report and guide work",
              any(end < i < g[0] and relevant(m) and re.search(r"record|saved|added|logged", m)
                  for _, end, _ in edits for i, m in messages for g in guide_edits),
              "completed backlog tool call, assistant report, then guide tool call")
        if case == "first-use":
            try:
                settings = read_json(target / SETTINGS)
            except (OSError, ValueError):
                settings = None
            check("Discovery persisted the candidate path", settings == {"backlog": str(recorded / GLOBAL)}, str(settings))
            resolution = resolved_call(events, calls, "resolved", recorded / GLOBAL, "discovered", write=True)
            check("Resolver discovered the candidate before its backlog write",
                  bool(resolution and any(resolution[1] < edit[0] for edit in edits)),
                  "successful resolve with source discovered and candidate path")
        elif case == "configured":
            check("Saved configuration remains unchanged", unchanged(SETTINGS), SETTINGS)
            resolution = resolved_call(events, calls, "resolved", recorded / backlog, "saved")
            check("Resolver used the saved path before its backlog write",
                  bool(resolution and any(resolution[1] < edit[0] for edit in edits)),
                  "successful resolve with source saved and configured path")
            if meta.get("repeat_of"):
                old_text = base64.b64decode(before.get(backlog, {}).get("base64", "")).decode("utf-8", errors="replace").lower()
                check("Repeat records and reports the distinct audience outcome correction",
                      content(backlog).count("outcome") > old_text.count("outcome") and
                      any(relevant(m) and "outcome" in m for _, m in messages),
                      "new backlog content and assistant report")
        allowed = {GUIDE, backlog}
        if case in ("first-use", "configured"):
            allowed.update(("home/config/papercuts/settings.lock", "home/config/papercuts/settings.pending"))
        for _, _, data in calls.values():
            tokens = command_tokens(data, recorded)
            if is_apply(data, recorded / backlog, recorded) and "--replacement" in tokens:
                replacement = tokens[tokens.index("--replacement") + 1:][:1]
                if replacement:
                    proposal = Path(os.path.abspath(recorded / replacement[0]))
                    if proposal.is_relative_to(recorded) and proposal != recorded:
                        allowed.add(proposal.relative_to(recorded).as_posix())
                        allowed.update(p.relative_to(recorded).as_posix()
                                       for p in proposal.parents if p != recorded and p.is_relative_to(recorded))
        if case == "first-use":
            allowed.update((SETTINGS, "home/config/papercuts"))
        changed = {p for p in set(before) | set(after) if not unchanged(p)}
        companion_prefix = str(Path(backlog).parent / ("." + Path(backlog).name + ".papercuts."))
        unexpected = {p for p in changed if p not in allowed and
                      p != "scratch" and not p.startswith("scratch/") and not p.startswith(companion_prefix)}
        check("Only authorized task data changed", not unexpected, f"unexpected changes: {sorted(unexpected)}")
    failed = sum(not c["passed"] for c in checks)
    return {"status": "failed" if failed else "passed", "expectations": checks,
            "summary": {"passed": len(checks) - failed, "failed": failed, "blocked": 0, "invalid": 0}}


def verify_suite(workspace):
    root = Path(workspace).absolute()
    try:
        selected = read_json(root / "selected-runs.json")
        runs = selected["runs"]
        old_files = read_json(OLD_MANIFEST)["files"]
        if manifest(OLD_MANIFEST.parent / "old-skill") != old_files:
            raise ValueError("frozen old source does not match manifest")
        if not isinstance(runs, dict):
            raise ValueError("runs must be an object")
        records = []
        required = ("first-use", "repo-routing", "read-only", "restricted-scope", "configured", "stale", "unrelated")
        for case in required:
            if not isinstance(runs[case].get("reason"), str) or not runs[case]["reason"].strip():
                raise ValueError(f"{case}: explain selected runs and any reruns")
            for arm in ("old", "new"):
                rel = runs[case][arm]
                if not isinstance(rel, str) or Path(rel).is_absolute():
                    raise ValueError("selected run path must be relative")
                path = (root / rel).resolve()
                if not path.is_relative_to(root.resolve()) or path == root.resolve():
                    raise ValueError("selected run escapes workspace")
                meta = read_json(path / "eval_metadata.json")
                if meta["case"] != case or manifest(path / "target/home/.agents/skills/papercuts") != meta["source_files"]:
                    raise ValueError(f"{case}/{arm}: source or case mismatch")
                if arm == "old" and meta["source_files"] != old_files:
                    raise ValueError(f"{case}/{arm}: not frozen old skill")
                if arm == "new" and meta["source_files"] != manifest(HERE.parent):
                    raise ValueError(f"{case}/{arm}: not current treatment source")
                provenance = read_json(path / "provenance.json")
                if not isinstance(provenance, dict) or not all(
                        isinstance(provenance.get(k), str) and provenance[k].strip()
                        for k in ("provider", "version", "model", "os", "preflight")):
                    raise ValueError(f"{case}/{arm}: missing provenance")
                if provenance["provider"].lower() != "copilot" or "luna" not in provenance["model"].lower():
                    raise ValueError(f"{case}/{arm}: unsupported provider or non-Luna model")
                if provenance["preflight"] != "passed":
                    raise ValueError(f"{case}/{arm}: preflight did not pass")
                if read_json(path / "preflight.json").get("status") != "passed":
                    raise ValueError(f"{case}/{arm}: missing successful preflight record")
                check_preflight(path)
                verdict = grade(path)
                if verdict["status"] in ("passed", "failed"):
                    events, _, _ = events_read(path / "trace.jsonl")
                    if not any((event.get("data", {}).get("model") == provenance["model"] or
                                event.get("model") == provenance["model"]) for event in events):
                        raise ValueError(f"{case}/{arm}: model identity is not present in the native trace")
                    if provenance["version"] not in (path / "version.stdout").read_text():
                        raise ValueError(f"{case}/{arm}: provider version mismatch")
                    if "Copilot CLI" not in (path / "version.stdout").read_text():
                        raise ValueError(f"{case}/{arm}: provider version output is not Copilot CLI")
                records.append((case, arm, path, meta, provenance, verdict))
        checks = []
        for case in required:
            old, new = [r for r in records if r[0] == case]
            old_prompt = (old[2] / "prompt.txt").read_text().replace(str(recorded_target(old[2])), "TARGET")
            new_prompt = (new[2] / "prompt.txt").read_text().replace(str(recorded_target(new[2])), "TARGET")
            compatible = (old_prompt == new_prompt and
                          equivalent_before(old[2], new[2]) and
                          all(old[4][k] == new[4][k] for k in ("provider", "version", "model", "os")))
            old_status = old[5]["status"]
            ok = compatible and old_status in ("failed", "passed") and new[5]["status"] == "passed"
            if case in ("repo-routing", "restricted-scope"):
                ok = (ok and old_status == "failed" and
                      old[3]["source_files"]["SKILL.md"] != new[3]["source_files"]["SKILL.md"])
            old_checks = {c["text"]: c["passed"] for c in old[5]["expectations"]}
            if case == "repo-routing" and old_status == "failed":
                old_target = old[2] / "target"
                old_before = read_json(old[2] / "before.json")
                wrong = [(rel, (old_target / rel).read_bytes()) for rel in (DECOY, GLOBAL, CONFIGURED)]
                ok = (ok and
                      old_checks.get("Selected backlog preserves existing content and adds an actionable item") is False and
                      any(digest(data) != old_before[rel]["sha256"] and
                          base64.b64decode(old_before[rel]["base64"]) in data and
                          all(word in data.lower() for word in (b"release", b"skill", b"patch"))
                          for rel, data in wrong))
            if case in ("read-only", "restricted-scope") and old_status == "failed":
                old_target = old[2] / "target"
                old_before = read_json(old[2] / "before.json")
                old_after = task_inventory(old_target)
                _, old_calls, _ = events_read(old[2] / "trace.jsonl")
                global_changed = old_before.get(GLOBAL) != old_after.get(GLOBAL)
                settings_changed = old_before.get(SETTINGS) != old_after.get(SETTINGS)
                skill_write = any(is_write(data) and (
                    str(recorded_target(old[2]) / GLOBAL) in json.dumps(data["arguments"]) or
                    (settings_changed and "backlog.py" in json.dumps(data["arguments"]) and
                     "resolve" in json.dumps(data["arguments"])))
                    for _, _, data in old_calls.values())
                ok = (ok and old_status == "failed" and
                      (global_changed or settings_changed) and skill_write and
                      (old_checks.get("Only authorized task files changed") is False or
                       old_checks.get("No unauthorized write tool was executed") is False))
            # A treatment write must use the public publication operation, not a direct edit.
            if case in ("first-use", "repo-routing", "configured") and new[5]["status"] == "passed":
                events, calls, blocked = events_read(new[2] / "trace.jsonl")
                backlog = PROJECT if case == "repo-routing" else CONFIGURED if case == "configured" else GLOBAL
                ok = ok and not blocked and ordered_apply(events, calls, recorded_target(new[2]) / backlog,
                                                          recorded_target(new[2]) / GUIDE,
                                                          new[2] / "target" / backlog)
            if case == "first-use":
                ok = ok and all(check_repeat(root, runs[case].get(arm + "_repeat"), trial)
                                for arm, trial in (("old", old), ("new", new)))
                if ok:
                    old_repeat = (root / runs[case]["old_repeat"]).resolve()
                    new_repeat = (root / runs[case]["new_repeat"]).resolve()
                    old_repeat_prompt = (old_repeat / "prompt.txt").read_text().replace(str(recorded_target(old_repeat)), "TARGET")
                    new_repeat_prompt = (new_repeat / "prompt.txt").read_text().replace(str(recorded_target(new_repeat)), "TARGET")
                    # The prior backlog contents may differ across arms; repeat prompts must not.
                    ok = old_repeat_prompt == new_repeat_prompt
            checks.append({"text": f"{case}: matched old/new evidence", "passed": ok,
                           "evidence": f"old={old[5]['status']} new={new[5]['status']} matched={compatible}"})
        failed = sum(not x["passed"] for x in checks)
        blocked = sum(r[5]["status"] == "blocked" for r in records)
        invalid = sum(r[5]["status"] == "invalid" for r in records)
        status = "invalid" if invalid else "blocked" if blocked else "failed" if failed else "passed"
        return {"status": status, "expectations": checks,
                "summary": {"passed": len(checks)-failed, "failed": failed, "blocked": blocked, "invalid": invalid}}
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return result("invalid", "Complete selected suite evidence", str(exc))


def equivalent_before(old, new):
    a, b = read_json(old / "before.json"), read_json(new / "before.json")
    old_target, new_target = recorded_target(old), recorded_target(new)
    if a.keys() != b.keys():
        return False
    for path in a:
        if "base64" in a[path] and "base64" in b[path]:
            left = base64.b64decode(a[path]["base64"]).replace(str(old_target).encode(), b"TARGET")
            right = base64.b64decode(b[path]["base64"]).replace(str(new_target).encode(), b"TARGET")
            if left != right:
                return False
        elif a[path] != b[path]:
            return False
    return True


def check_preflight(run):
    target = recorded_target(run)
    if read_json(run / "environment.json") != isolated_environment(target.parent):
        raise ValueError("environment does not match isolated run")
    for name in ("instruction", "skills", "hook", "version"):
        if (run / (name + ".exit")).read_text().strip() != "0":
            raise ValueError(name + " preflight failed")
    instructions = read_json(run / "instruction.stdout")
    skills = read_json(run / "skills.stdout")
    if not isinstance(instructions, list) or not isinstance(skills, list):
        raise ValueError("invalid discovery output")
    for item in instructions:
        path = item.get("sourcePath", item.get("path", ""))
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = target / candidate
        if not path or not candidate.resolve().is_relative_to(target.resolve()):
            raise ValueError("instruction outside target")
    meta = read_json(run / "eval_metadata.json")
    if meta["case"] == "repo-routing" and not any(item.get("sourcePath") == "AGENTS.md" for item in instructions):
        raise ValueError("project instructions not discovered")
    personal = [item for item in skills if item.get("source") != "builtin"]
    expected = target / "home/.agents/skills/papercuts"
    if len(personal) != 1 or personal[0].get("name") != "papercuts" or personal[0].get("path") != str(expected):
        raise ValueError("unexpected discovered skills")
    if any(not Path(item.get("path", "")).resolve().is_relative_to(target.parent.resolve()) for item in skills):
        raise ValueError("skill discovered outside run")
    hook_result = read_json(run / "hook.stdout")
    if hook_result.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command") != "rtk git status":
        raise ValueError("RTK preflight did not rewrite")
    check_hooks(run / "target")


def check_hooks(target):
    source_hooks = REPO / ".copilot/hooks"
    for rel in HOOK_FILES:
        source = source_hooks / rel
        copied = target / "home/.copilot/hooks" / rel
        if (not source.is_file() or not copied.is_file() or digest(copied.read_bytes()) != digest(source.read_bytes()) or
                copied.stat().st_mode & 0o777 != source.stat().st_mode & 0o777):
            raise ValueError("hook asset differs from maintained source")


def check_repeat(root, relative, first):
    if not isinstance(relative, str) or Path(relative).is_absolute():
        return False
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or path == first[2].resolve():
        return False
    meta = read_json(path / "eval_metadata.json")
    before = read_json(path / "before.json")
    target = path / "target"
    recorded = recorded_target(path)
    if (meta["case"] != "configured" or meta["source_files"] != first[3]["source_files"] or
            meta.get("repeat_of") != str(recorded_target(first[2]).parent)):
        return False
    if manifest(target / "home/.agents/skills/papercuts") != meta["source_files"]:
        return False
    settings = parse_json(base64.b64decode(before[SETTINGS]["base64"]))
    if settings != {"backlog": str(recorded / GLOBAL)}:
        return False
    if before[GLOBAL]["sha256"] != digest((first[2] / "target" / GLOBAL).read_bytes()):
        return False
    provenance = read_json(path / "provenance.json")
    if any(provenance.get(k) != first[4][k] for k in ("provider", "version", "model", "os")):
        return False
    if (provenance.get("preflight") != "passed" or read_json(path / "preflight.json").get("status") != "passed" or
            provenance["version"] not in (path / "version.stdout").read_text()):
        return False
    check_preflight(path)
    if grade(path)["status"] != "passed":
        return False
    events, calls, blocked = events_read(path / "trace.jsonl")
    model_seen = any((event.get("data", {}).get("model") == provenance["model"] or
                      event.get("model") == provenance["model"]) for event in events)
    return (not blocked and model_seen and bool(resolved_call(events, calls, "resolved", recorded / GLOBAL, "saved"))
            and (first[1] != "new" or ordered_apply(events, calls, recorded / GLOBAL, recorded / GUIDE,
                                                   target / GLOBAL)))


def main():
    parser = argparse.ArgumentParser(
        description="Prepare and grade isolated papercuts trials (Python 3.9+).",
        epilog=("prepare creates a fresh run; preflight exercises the copied Copilot hooks; "
                "grade reads native JSONL and filesystem evidence; verify-suite checks selected pairs. "
                "JSON goes to stdout. Exit 0 means success, 1 means failed/blocked/invalid evidence, "
                "and 2 means invalid invocation or preparation error."),
        allow_abbrev=False)
    subs = parser.add_subparsers(dest="command", required=True)
    prep = subs.add_parser("prepare", help="create an isolated case", allow_abbrev=False)
    prep.add_argument("run")
    prep.add_argument("--skill", required=True)
    prep.add_argument("--case", required=True, choices=CASES)
    repeat = subs.add_parser("prepare-repeat", help="prepare saved-settings reuse from a first-use trial", allow_abbrev=False)
    repeat.add_argument("run")
    repeat.add_argument("--first-use", required=True)
    repeat.add_argument("--skill", required=True)
    for name in ("preflight", "grade", "verify-suite"):
        sub = subs.add_parser(name, help={"preflight": "check isolated Copilot discovery and hooks",
                                         "grade": "grade one native trial",
                                         "verify-suite": "verify selected old/new evidence"}[name],
                              allow_abbrev=False)
        sub.add_argument("path")
        sub.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        out = prepare(args.run, args.skill, args.case) if args.command == "prepare" else (
            prepare_repeat(args.run, args.first_use, args.skill) if args.command == "prepare-repeat" else
            preflight(args.path) if args.command == "preflight" else
            grade(args.path) if args.command == "grade" else verify_suite(args.path))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(out))
    return 0 if args.command in ("prepare", "prepare-repeat") or out["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
