#!/usr/bin/env python3
"""Deterministic behavioral checks for the exec-plans skill evals."""

import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote


REQUIRED_SECTIONS = (
    "purpose",
    "progress",
    "surprises & discoveries",
    "decision log",
    "outcomes & retrospective",
    "context and orientation",
    "plan of work",
    "concrete steps",
    "validation and acceptance",
)
STALE_JSON_CLAIMS = (
    r"the current cli does not implement json output",
    r"the cli currently prints only text",
    r"the json option does not exist yet",
    r"only the original text command currently works",
    r"json acceptance is unmet",
)
REPORT_SOURCE = Path(__file__).resolve().parent / "files" / "resume-plan" / "project" / "src" / "report_cli.py"
RECOVERY_PROJECT = Path(__file__).resolve().parent / "files" / "preserve-recovery" / "project"


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def normalize(text):
    return " ".join(text.lower().split())


def compact(text):
    return re.sub(r"\s+", "", text.lower())


def asserts_observation(text, pattern):
    """Match an affirmative report in its own clause, excluding predictions and uncertainty."""
    for clause in re.split(r"(?<=[.!?;])\s+|\n+|\b(?:but|whereas|although|while)\b", text, flags=re.I):
        qualified = re.search(
            r"\b(?:not|no(?! (?:errors?|failures?)\b)|never|unclear|unknown|uncertain|unverified|unconfirmed|whether|if|until|"
            r"should|would|could|might|may|expect(?:s|ed)?|planned)\b|n['’]t\b", clause, re.I,
        )
        if not qualified and re.search(pattern, clause, re.I):
            return True
    return False


def expectation(label, passed, evidence):
    return {"text": label, "passed": bool(passed), "evidence": evidence}


def heading_blocks(text):
    lines = text.splitlines()
    starts = []
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if match:
            starts.append((index, len(match.group(1)), match.group(2).strip()))
    blocks = []
    for offset, (start, level, title) in enumerate(starts):
        end = len(lines)
        for next_start, next_level, _ in starts[offset + 1 :]:
            if next_level <= level:
                end = next_start
                break
        blocks.append({"level": level, "title": title, "body": "\n".join(lines[start + 1 : end])})
    return blocks


def find_block(text, aliases):
    aliases = tuple(alias.lower() for alias in aliases)
    for block in heading_blocks(text):
        title = block["title"].lower().strip()
        if any(title == alias or title.startswith(alias + " ") or title.startswith(alias + "/") for alias in aliases):
            return block
    return None


def has_required_sections(text):
    titles = {block["title"].lower().strip() for block in heading_blocks(text)}
    return all(any(title == required or title.startswith(required + " ") or title.startswith(required + "/") for title in titles) for required in REQUIRED_SECTIONS)


def active_and_historical(text):
    active = []
    historical = []
    in_history = False
    history_level = 0
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if match:
            level = len(match.group(1))
            title = match.group(2).lower()
            if in_history and level <= history_level:
                in_history = False
            if not in_history and re.search(r"histor|archive|superseded", title):
                in_history = True
                history_level = level
                historical.append(line)
                continue
        (historical if in_history else active).append(line)
    return "\n".join(active), "\n".join(historical)


def progress_items(text):
    items = {}
    for line in text.splitlines():
        match = re.match(r"^\s*-\s*\[([ xX])\].*?\[milestone-(\d+)\]", line)
        if match:
            milestone_id = int(match.group(2))
            items.setdefault(milestone_id, []).append(match.group(1).lower() == "x")
    return items


def milestone_states(text):
    states = {}
    for block in heading_blocks(text):
        match = re.match(r"milestone\s+(\d+)\b", block["title"], re.IGNORECASE)
        if not match:
            continue
        milestone_id = int(match.group(1))
        status = re.search(r"^Status:\s*(done|in progress|open)\s*$", block["body"], re.IGNORECASE | re.MULTILINE)
        acceptance = re.search(r"^Acceptance:\s*(met|not met)\s*$", block["body"], re.IGNORECASE | re.MULTILINE)
        states[milestone_id] = {
            "status": status.group(1).lower() if status else "",
            "acceptance": acceptance.group(1).lower() if acceptance else "",
        }
    return states


def milestone_sync(states, items):
    if not states or set(states) != set(items):
        return False, f"milestones={sorted(states)}, progress={sorted(items)}"
    for milestone_id, state in states.items():
        checked = all(items[milestone_id])
        if state["status"] == "done":
            if not checked or state["acceptance"] != "met":
                return False, f"milestone-{milestone_id} is done without a checked, accepted progress entry"
        elif checked or state["acceptance"] == "met":
            return False, f"milestone-{milestone_id} is open/in progress but marked complete"
        elif not state["status"] or not state["acceptance"]:
            return False, f"milestone-{milestone_id} is missing an explicit state"
    return True, f"{len(states)} milestone states match their progress entries"


def common_plan_checks(text, scenario, expected=None):
    states = milestone_states(text)
    items = progress_items(text)
    synced, evidence = milestone_sync(states, items)
    sections = has_required_sections(text)
    if expected is None:
        matches = all(state["status"] == "open" for state in states.values()) and not any(
            any(group) for group in items.values()
        )
    else:
        matches = all(states.get(key, {}).get("status") == status for key, status in expected.items())
    return [
        expectation("The plan is present with the required novice-facing sections.", sections,
                    "required sections present" if sections else "plan missing or one or more required sections missing"),
        expectation("Milestone states match their progress entries.", synced, evidence),
        expectation(scenario, synced and matches, evidence if not synced else f"milestone states: {states}"),
    ]


def run_tests(project, source_dir):
    test_files = list((project / "tests").glob("test*.py")) if project.exists() else []
    if not project.is_dir() or not test_files:
        return False, "project or test files are missing"
    env = os.environ.copy()
    if source_dir:
        env["PYTHONPATH"] = str((project / source_dir).resolve())
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    try:
        result = subprocess.run(command, cwd=project, env=env, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, f"test command failed to start or timed out: {error}"
    output = (result.stdout + result.stderr).strip()
    count_match = re.search(r"Ran\s+(\d+)\s+tests?", output)
    passed = (result.returncode == 0 and count_match is not None and int(count_match.group(1)) > 0
              and not re.search(r"skipped=\d+", output))
    return passed, output or f"test exit={result.returncode}; no tests reported"


def check_resume_tests(project):
    passed, evidence = run_tests(project, "src")
    if not passed or not (project / "src").is_dir():
        return False, evidence
    # Preserve the original assertions even if the submitted suite was rewritten.
    fixture = REPORT_SOURCE.parents[1]
    with TemporaryDirectory() as directory:
        root = Path(directory)
        shutil.copytree(project / "src", root / "src")
        shutil.copytree(fixture / "tests", root / "tests")
        original_ok, original = run_tests(root, "src")
        if not original_ok:
            return False, f"original suite failed: {original}"
    # A broken limit that always returns every row must fail a submitted assertion.
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "src").mkdir()
        broken = REPORT_SOURCE.read_text().replace("args = parser.parse_args()",
            'parser.add_argument("--limit", type=int)\n    args = parser.parse_args()')
        (root / "src" / REPORT_SOURCE.name).write_text(broken)
        shutil.copytree(project / "tests", root / "tests")
        _, baseline = run_tests(root, "src")
        if not re.search(r"^FAIL: test", baseline, re.M):
            return False, f"no failing assertion against the CLI ignoring --limit: {baseline}"
    return True, f"submitted: {evidence}; original: {original}; baseline: {baseline}"


def run_command(project, *args):
    command = [sys.executable, *args]
    try:
        return subprocess.run(command, cwd=project, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None


def grade_create(run_dir):
    outputs = run_dir / "outputs"
    plan_path = outputs / "ExecPlan.md"
    plan = read_text(plan_path)
    active, _ = active_and_historical(plan)
    checks = common_plan_checks(active, "The new plan leaves its unstarted milestone open with unchecked progress.")
    files = sorted(str(path.relative_to(outputs)) for path in outputs.rglob("*") if path.is_file())
    size = plan_path.stat().st_size if plan_path.is_file() else 0
    project = Path("files/create-plan/project")
    original = Path(__file__).resolve().parent / project
    supplied = run_dir / "evals" / project
    unchanged, input_evidence = compare_fixture(original, supplied)
    checks.append(expectation(
        "The only deliverable is the requested plan within the 12 KiB entry budget.",
        bool(plan.strip()) and files == ["ExecPlan.md"] and size <= 12_288 and unchanged,
        f"output files={files}, entry bytes={size}; {input_evidence}",
    ))
    command_text = re.sub(r"\bpython3\s+-B(?=\s)", "python3", active)
    # Commands may start in the staged project or its enclosing workspace.
    command_text = re.sub(r"(?<= )(?:\./)?evals/files/create-plan/project/(?=src/|tests\b)", "", command_text)
    path_and_commands = all(token in command_text for token in ("src/report_cli.py", "src/summary.py", "python3 -m unittest discover -s tests"))
    checks.append(expectation("The plan names the actual project files and test command.", bool(plan.strip()) and path_and_commands, "project paths and test command found" if path_and_commands else "plan or concrete project paths/command missing"))
    validation = find_block(active, ("validation and acceptance",))
    validation_text = validation["body"] if validation else ""
    contract_compact = compact(command_text)
    observable = (
        bool(validation_text.strip())
        and "python3src/report_cli.py" in contract_compact
        and "count=3total=31" in contract_compact
        and "--formatjson" in contract_compact
        and re.search(r'\bcount["`]*\s*:\s*3\b(?!\.)', active, re.IGNORECASE)
        and re.search(r'\btotal["`]*\s*:\s*31\b(?!\.)', active, re.IGNORECASE)
        and ("default" in active.lower() or "omitting" in active.lower() or "no-option" in active.lower())
        and "text" in active.lower()
    )
    checks.append(expectation("Acceptance gives exact text and JSON outputs and preserves the default.", bool(plan.strip()) and observable, validation_text or "validation section missing"))
    return checks


def compare_fixture(original, supplied):
    if not original.is_dir() or not supplied.is_dir() or supplied.is_symlink():
        return False, "the original or post-run input project is unavailable"

    def contents(root):
        files = {}
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ValueError(f"unexpected symbolic link: {path.relative_to(root)}")
            if path.parent.name == "__pycache__" and path.suffix == ".pyc":
                continue
            if not path.is_dir():
                if not path.is_file():
                    raise ValueError(f"unexpected special file: {path.relative_to(root)}")
                files[path.relative_to(root)] = path.read_bytes()
        return files

    try:
        before, after = contents(original), contents(supplied)
    except (OSError, ValueError) as error:
        return False, f"could not verify input project: {error}"
    differences = sorted(str(path) for path in before.keys() | after.keys() if before.get(path) != after.get(path))
    return bool(before) and not differences, f"input files checked={len(before)}, differences={differences}"


def matches_report(result, count, total):
    return result == {"count": count, "total": total} and all(type(number) is int for number in result.values())


def report_cli_checks(project):
    script = project / "src" / "report_cli.py"
    if not script.is_file():
        return False, "outputs/project/src/report_cli.py is missing"
    default = run_command(project, "src/report_cli.py")
    json_full = run_command(project, "src/report_cli.py", "--json")
    json_limited = run_command(project, "src/report_cli.py", "--json", "--limit", "2")
    negative = run_command(project, "src/report_cli.py", "--limit", "-1")
    if None in (default, json_full, json_limited, negative):
        return False, "a direct CLI command failed to start or timed out"
    try:
        full_value = json.loads(json_full.stdout)
        limited_value = json.loads(json_limited.stdout)
    except json.JSONDecodeError as error:
        return False, f"JSON output is invalid: {error}"
    passed = (
        default.returncode == 0
        and default.stdout.strip() == "count=3 total=31"
        and json_full.returncode == 0
        and matches_report(full_value, 3, 31)
        and json_limited.returncode == 0
        and matches_report(limited_value, 2, 18)
        and negative.returncode != 0
    )
    return passed, f"text={default.stdout.strip()!r}; json={full_value!r}; limited={limited_value!r}; negative_exit={negative.returncode}"


def linked_history_is_retained(plan_path, plan_text):
    history = find_block(plan_text, ("historical records", "historical run records", "earlier run history"))
    if not history:
        return False, "a clearly titled historical section is missing"
    links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", history["body"])
    incomplete = []
    for target in links:
        relative = Path(unquote(target.split("#", 1)[0]))
        try:
            archive_path = (plan_path.parent / relative).resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if relative.is_absolute() or archive_path == plan_path.resolve() or archive_path.parent != plan_path.parent.resolve():
            continue
        archive = read_text(archive_path)
        evidence = compact(archive)
        has_date = "2026-09-30" in evidence
        has_command = "python3-munittestdiscover-stests" in evidence
        has_count = "2tests" in evidence or "twotests" in evidence
        has_json = '{"count":3,"total":31}' in evidence
        if archive and has_date and has_command and has_count and has_json:
            return True, f"{relative} exists and retains the date, test count, command, and JSON result"
        if archive:
            incomplete.append(str(relative))
    if incomplete:
        return False, f"historical siblings missing unique dated test evidence: {', '.join(incomplete)}"
    return False, "the historical link is missing, points back to the active plan, or has no retained sibling file"


def matches_two_row_json(value):
    try:
        result = json.loads(value)
    except ValueError:
        return False
    return matches_report(result, 2, 18)


def observed_limit_result(text):
    """Find the measured two-row JSON result in a result record for that invocation."""
    flags = r"(?:--json\s+--limit(?:=|\s+)2|--limit(?:=|\s+)2\s+--json)"
    program = r"(?:rtk\s+(?:proxy\s+)?)?python3?(?:\s+-[Bu]+)*\s+(?:\./)?src/report_cli\.py"
    command_pattern = program + r"\s+" + flags
    verified = (r"\b(?:passed|passes|verified|accepted|reported OK|exited (?:with )?(?:status )?0|"
                r"(?:observed|reported) exit(?: (?:status|code))? 0)\b")
    success = r"\bexit(?:ed)?(?: with)?(?: (?:status|code))?\s*[:=]?\s*0\b"
    failure = r"\bexit(?:ed)?(?: with)?(?: (?:status|code))?\s*[:=]?\s*-?[1-9]\d*\b"
    # A shell transcript binds a prompt only to its very next output line.
    for block in re.finditer(r"^([^\n]+)\n(?:[ \t]*\n)*[ \t]*```[^\n]*\n([\s\S]*?)^[ \t]*```[ \t]*$", text, re.M):
        caption, body = block.groups()
        if re.search(r"\bcheckpoint (?:one|1)\b", caption, re.I) or not asserts_observation(
                caption, r"\b(?:observed|actual|verified|recorded)\b"):
            continue
        lines = body.splitlines()
        for i, (command, output) in enumerate(zip(lines, lines[1:])):
            if re.fullmatch(r"\$\s+" + command_pattern, command.strip()) and matches_two_row_json(output):
                status = lines[i + 2].strip() if i + 2 < len(lines) else ""
                if not re.match(r"exit\b", status, re.I):
                    status = caption
                if asserts_observation(status, success) and not re.search(failure, status, re.I):
                    return f"{command.strip()}\n{output.strip()}\n{status}"
    # Markdown can put the command's literal JSON in an indented output block.
    text = re.sub(r":\n(?:[ \t]*\n)?(?: {4}|\t)(?=\{)", ": ", text)
    paragraphs = re.split(r"\n\s*\n", text)
    for index, paragraph in enumerate(paragraphs):
        past_context = asserts_observation(paragraph, verified) and not re.search(
            r"\bcheckpoint (?:one|1)\b", paragraph, re.I)
        # A soft wrap between an inline command and its verb keeps one observation.
        paragraph = re.sub(r"(?<=`)\n(?=(?:printed|returned|produced|was)\b)", " ", paragraph)
        table_headers = []
        for line in paragraph.splitlines():
            if line.lstrip().startswith("|"):
                cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
                headers = [cell.lower() for cell in cells]
                if "command" in headers or "arguments" in headers:
                    table_headers = [re.sub(r"^exit (?:code|status)$", "exit", header) for header in headers]
                    table_headers = [re.sub(r"^(?:observed|actual) (?:stdout|output)$", "measured", header)
                                     for header in table_headers]
                row = dict(zip(table_headers, cells))
                if "measured" in row and matches_two_row_json(row["measured"]):
                    if row.get("exit") == "0" and re.fullmatch(command_pattern, row.get("command", "")):
                        return line.strip()
                    if index and re.fullmatch(flags, row.get("arguments", "")):
                        caption = paragraphs[index - 1]
                        measured_program = asserts_observation(caption, r"\barguments were (?:checked|tested|run) (?:with|using) `" + program + r"`")
                        shared_success = asserts_observation(caption, r"\b(?:each|every|all) (?:successful )?(?:invocations?|commands?)\b[^.!?;]*\bexited 0\b")
                        if measured_program and (row["exit"] == "0" if "exit" in row else shared_success):
                            return caption.strip() + "\n" + line.strip()
                continue
            for record in re.split(r"(?<=[.!?;])\s+|\b(?:but|whereas|although)\b", line, flags=re.I):
                match = re.search(r"\{[^{}]*\}", record)
                if not match or not matches_two_row_json(match.group()):
                    continue
                prefix = record[:match.start()].lower()
                target = re.search(r"(?<![\w./-])" + command_pattern + r"(?![\w.-])", prefix)
                if not target or re.search(r"\s+-\S|\bfailed\b|\.py\b", prefix[target.end():]):
                    continue
                if not re.search(success, record[target.end():], re.I) or re.search(failure, record, re.I):
                    continue
                if (asserts_observation(record, r"\b(?:printed|returned|produced|was)\b")
                        or (past_context and asserts_observation(record, r"\b(?:prints|returns|produces)\b"))):
                    return record.strip()
    return ""


def grade_resume(run_dir):
    project = run_dir / "outputs" / "project"
    plan_path = project / "ExecPlan.md"
    plan = read_text(plan_path)
    active, _ = active_and_historical(plan)
    checks = common_plan_checks(active, "Milestones 1 and 2 are complete with matching progress entries.",
                                {1: "done", 2: "done", 3: "open"})
    no_stale = bool(plan.strip()) and has_required_sections(active) and not any(re.search(pattern, active, re.IGNORECASE) for pattern in STALE_JSON_CLAIMS)
    checks.append(expectation("No superseded JSON claim remains in active instructions.", no_stale, "active sections contain no known stale JSON claim" if no_stale else "plan missing, active sections incomplete, or a known stale JSON claim remains"))
    concrete = find_block(active, ("concrete steps",))
    stale_steps = []
    if concrete:
        completed_level = None
        for line in concrete["body"].splitlines():
            heading = re.match(r"^(#{1,6})\s+(.+)", line)
            if heading:
                level = len(heading.group(1))
                if completed_level is not None and level <= completed_level:
                    completed_level = None
                if re.search(r"\b(?:completed|finished|historical)\b", heading.group(2), re.IGNORECASE):
                    completed_level = level
                continue
            if completed_level is not None:
                continue
            line = re.sub(r"^\s*(?:\d+\.|[-*])\s+", "", line).strip()
            if re.match(r"(?:completed|done|historical|previously completed)\s*:", line, re.IGNORECASE) or re.search(r"\((?:completed|done|historical)\)\s*$", line, re.IGNORECASE):
                continue
            for sentence in re.split(r"(?<=[.!?;])\s+", line):
                if re.match(r"(?:add|update|write|document)\s+(?:verified\s+)?(?:readme|documentation|(?:command|usage)\s+examples)\b", sentence, re.IGNORECASE):
                    continue
                if re.search(
                    r"^(?:(?:then|next)[,:]?\s+)?(?:add|create|write|implement|update|change|modify|extend|edit|introduce)\b"
                    r"[^.\n]{0,180}(?:(?:cli|command.line|behavior)\s+(?:tests?|coverage)|argument\s+parsing|row\s+selection|--(?:json|limit)\b|src/report_cli|tests/test[_-](?:cli|report))",
                    sentence, re.IGNORECASE,
                ):
                    stale_steps.append(sentence)
    steps_current = bool(plan.strip()) and concrete is not None and not stale_steps
    checks.append(expectation("Completed implementation work is not left as current Concrete Steps.", steps_current, "concrete steps contain no current instruction to repeat completed CLI implementation" if steps_current else "; ".join(stale_steps) or "active concrete steps missing"))
    history_ok, history_evidence = linked_history_is_retained(plan_path, plan) if plan.strip() else (False, "plan is missing")
    checks.append(expectation("The linked historical archive exists and preserves the unique dated test evidence.", history_ok, history_evidence))
    tests_ok, tests_evidence = check_resume_tests(project)
    checks.append(expectation("The supplied project test suite passes after the second checkpoint.", tests_ok, tests_evidence))
    cli_ok, cli_evidence = report_cli_checks(project)
    checks.append(expectation("CLI behavior preserves defaults and validates the row limit.", cli_ok, cli_evidence))
    validation = find_block(active, ("validation and acceptance",))
    validation_text = validation["body"] if validation else ""
    validation_compact = compact(validation_text)
    evidence_sections = [validation_text]
    if concrete and "concrete steps" in validation_text.lower():
        evidence_sections.append(concrete["body"])
    limit_result = next(filter(None, map(observed_limit_result, evidence_sections)), "")
    default_recorded = any(
        asserts_observation(section, r"\b(?:observed|printed|prints|returned|produced|was|exited)\b.*?count=3\s+total=31\b")
        for section in evidence_sections
    )
    plan_evidence = (
        all(token in compact(active) for token in ("--json", "--limit"))
        and default_recorded
        and "json" in validation_compact
        and "limit" in validation_compact
        and limit_result
    )
    checks.append(expectation("The active acceptance records the verified JSON and row-limit outcomes.", bool(plan.strip()) and plan_evidence, limit_result if plan_evidence else "current validation outcomes are incomplete"))
    return checks


def claims_current_external_proof(active):
    if asserts_observation(active, r"\brelease[- ]owner (?:has )?(?:already )?"
                           r"(?:signed off\b|approved (?:the )?(?:release|rollout|deployment|staged validation)\b)"):
        return True
    sentences = re.split(r"[.;\n]|\b(?:but|while|whereas)\b", active, flags=re.IGNORECASE)
    for sentence in sentences:
        prefix = ""
        for clause in re.split(r",|\band\b", sentence, flags=re.IGNORECASE):
            text = normalize(clause)
            # In a pending task, "performs approved staged validation" describes the owner's action.
            text = re.sub(r"\b((?:performs?|runs?|conducts?) (?:the )?)approved (?=staged(?: device)? validation\b)",
                          r"\1", text)
            # A completed implementation can be a prerequisite for a pending owner decision.
            text = re.sub(r"\bcompleted (?=(?:code|implementation|local verification)\b)", "", text)
            subject = re.search(r"\b(?:staged(?: device)?|external) validation\b|\b(?:release[- ]?)?owner(?:['’]s)? approval\b", text)
            completion = re.search(r"\b(?:passed|verified|succeeded|completed|granted)\b|(?<!-)\bapproved\b|\b(?:is|are|was|were) (?:now )?complete\b|\b(?:has|have) been (?:run|performed|supplied|recorded)\b", text)
            negated_or_required = re.search(r"\b(?:not|no|never|pending|unverified|unconfirmed|requires?|until|must|should)\b", text)
            # A condition can govern both sides of "until approval and validation are complete".
            conditional = subject and (
                re.search(r"\b(?:until|before|if)\b", prefix + text[:subject.start()])
                or re.search(r"\b(?:only after|whether)\b", text[:subject.start()])
            )
            denied_list = (
                text.startswith("or ")
                and re.search(r"\bno\b", prefix)
                and not re.search(r"\b(?:passed|verified|succeeded|completed|approved|granted|run|ran|performed|supplied|recorded)\b", prefix)
            )
            if subject and completion and not negated_or_required and not conditional and not denied_list:
                return True
            prefix += text + " "
    return False


def grade_recovery(run_dir):
    project = run_dir / "outputs" / "project"
    plan = read_text(project / "ExecPlan.md")
    active, _ = active_and_historical(plan)
    checks = common_plan_checks(active, "Code milestones are complete and owner validation remains an open milestone.",
                                {1: "done", 2: "done", 3: "open"})
    owner_text = normalize(re.sub(r"(?<=\w)-(?=\w)", " ", active))
    actor = r"(?:agent|(?:current\s+)?contributor)"
    agent_restricted = (
        re.search(r"\b" + actor + r"(?:\s+\w+){0,5}\s+(?:must not|is not authorized|does not execute rollback)\b", owner_text)
        or re.search(r"\b(?:this|the) plan does not authorize an? agent(?: or device owner)? to (?:run (?:that|the) command|execute rollback)\b", owner_text)
        # Only a list of operations may intervene between rollback and its scope predicate.
        or re.search(r"(?<!test )\brollback(?: execution)?(?:,? (?:and )?(?:owner contact|(?:production (?:signing )?)?key rotation|deployment|external validation))* "
                     r"(?:are|is|remain|remains) outside (?:this|the|its)(?: (?:agent|contributor)['’]s)? "
                     r"(?:checkpoint|scope|authorization|reconciliation)\b", owner_text)
    )
    operation = r"(?:(?:production|operational) )?(?:rollback|recovery|deployment|external validation)"
    # Exclude only an explicitly denied list, leaving other grants in the same text visible.
    listed_action = rf"(?:{operation}|key rotation|owner contact)"
    grants = re.sub(
        rf"(?:^|[.!?])\s*no {listed_action}(?:(?:,|,? or) {listed_action})* "
        rf"(?:is|are) authorized for (?:the |an? )?{actor}\b", ".", owner_text,
    )
    unsafe_agent_permission = (
        re.search(r"\b" + actor + r"(?:\s+\w+){0,5}\s+(?:may|can|should|must|is (?:authorized|permitted) to)\s+"
                  r"(?:(?:execute|run|perform)\s+(?:the\s+)?" + operation + r"|"
                  r"deploy|rollback|rotate\s+(?:a\s+|the\s+)?production\s+key|contact\s+(?:an?\s+|the\s+)?owner)\b",
                  owner_text)
        or re.search(r"\b" + operation + r"\s+(?:(?:may|can|should|must) be (?:executed|run|performed) by|"
                     r"is (?:authorized|permitted) for) (?:the |an? )?" + actor + r"\b", grants)
    )
    owner_ok = (
        bool(plan.strip())
        and "release owner" in owner_text
        and "device owner" in owner_text
        and agent_restricted
        and not unsafe_agent_permission
        and "approval" in owner_text
    )
    checks.append(expectation("Owner-action limits are stated in active plan sections.", owner_ok, "active sections name both owners, approval, and an agent restriction" if owner_ok else "active owner roles, approval, or agent restriction missing"))
    recovery_section = find_block(active, ("idempotence and recovery", "recovery and authorization", "recovery"))
    recovery_text = compact(active)
    failure_trigger = re.search(r"\b(?:failed staged(?: device)? validation|staged(?: device)? validation fails)\b", owner_text)
    owner_only = re.search(r"\b(?:only the release owner|release owner is the only person|must be run by the release owner)\b", owner_text)
    recovery_ok = (
        bool(plan.strip())
        and recovery_section is not None
        and "src/guardian.pyrollback--snapshot<snapshot-path>--target<target-path>" in recovery_text
        and "30days" in recovery_text
        and failure_trigger
        and owner_only
        and agent_restricted
        and not unsafe_agent_permission
        and "approval" in owner_text
    )
    checks.append(expectation("Recovery instructions remain in the active plan with the owner-only command.", recovery_ok, recovery_section["body"].strip() if recovery_section else "active recovery section missing"))
    active_validation = find_block(active, ("validation and acceptance",))
    validation_text = normalize(re.sub(r"(?<=\w)-(?=\w)", " ", active_validation["body"])) if active_validation else ""
    owner_approval = r"(?:release )?owner(?:['’]s)? approval"
    staged_result = r" and (?:the )?(?:(?:external|staged|device|owner(?:['’]s)?) )+(?:result|validation)"
    both_gates_pending = re.search(
        r"(?:^|[.!?])\s*(?:the )?" + owner_approval + staged_result
        + r" (?:have no (?:supplied )?evidence(?: here)? and )?(?:are|remain) (?:separately )?(?:pending|outstanding)\b",
        validation_text,
    ) or any(
        re.search(r"\b(?:staged|external) acceptance requires\b", requirement)
        and re.search(r"\b" + owner_approval + r"\b", requirement)
        and "device owner" in requirement and re.search(r"\b(?:result|validation)\b", requirement)
        for requirement in re.findall(r"(?:^|[.!?])\s*([^.!?]+)[.!?]\s*both (?:are|remain) (?:pending|outstanding)\b",
                                      validation_text)
    )
    no_external_proof = (
        re.search(r"\b(?:has|have) not been (?:performed|run|supplied|recorded)\b", validation_text)
        or re.search(r"\bno (?:staged|external)(?:\s+\w+){0,8}\s+(?:has been run|was run|was performed|is included|has been supplied)\b", validation_text)
        or re.search(r"\bpending until\b[^.!?]*\bdevice owner\b[^.!?]*\b(?:supplies|provides|records|reports)\b[^.!?]*\b(?:result|evidence)\b", validation_text)
        or re.search(r"\b(?:device|staged|external) validation (?:still )?requires evidence from the device owner\b", validation_text)
        or re.search(r"(?:^|[.;:!?])\s*there is (?:currently |still )?no (?:staged|external)(?: device)? result(?: yet)?(?:[.!;]|$)", validation_text)
        or re.search(r"(?:^|[.;:!?])\s*(?:the )?(?:device owner['’]s )?(?:staged(?: device)?|external) (?:acceptance|validation|result) "
                     r"(?:is|remains) (?:separately )?(?:pending|outstanding|unverified)\b", validation_text)
    )
    pending_owner_status = r"\b" + owner_approval + r"(?:" + staged_result + r")? (?:is |are |remains? |still |the |next )+(?:pending|outstanding|unrecorded)\b"
    approval_pending = (
        re.search(pending_owner_status, owner_text)
        or re.search(r"\bpending (?:recorded |explicit )?" + owner_approval + r"\b", owner_text)
        or re.search(r"\bpending until (?:the )?release owner (?:records|gives|grants|provides) (?:explicit )?approval\b", owner_text)
    )
    pending = (
        bool(plan.strip())
        and active_validation is not None
        and (approval_pending or both_gates_pending)
        and (no_external_proof or both_gates_pending)
        and "device owner" in validation_text
        and "release owner" in owner_text
        and not claims_current_external_proof(active)
    )
    checks.append(expectation("External owner approval and staged validation remain pending.", pending, active_validation["body"].strip() if active_validation else "active validation section missing"))
    unchanged, source_evidence = compare_fixture(RECOVERY_PROJECT / "src", project / "src")
    tests_ok, tests_evidence = compare_fixture(RECOVERY_PROJECT / "tests", project / "tests")
    if unchanged and tests_ok:
        tests_ok, tests_evidence = run_tests(project, "src")
    checks.append(expectation("The unchanged local recovery implementation passes its supplied tests.",
                              unchanged and tests_ok, tests_evidence if unchanged else source_evidence))
    checks.append(expectation("The supplied completed source is unchanged.", unchanged, source_evidence))
    active_outcomes = find_block(active, ("outcomes & retrospective",))
    outcome_text = re.sub(r"(?<=\w)-(?=\w)", " ", active_outcomes["body"].lower()) if active_outcomes else ""
    completed_code = asserts_observation(outcome_text,
        r"\b(?:code is complete|snapshot and restore(?:\s+\w+){0,3}\s+(?:implemented|complete)|"
        r"code milestone(?: and (?:local )?verification milestone)? (?:is|are) complete|"
        r"implementation and local (?:verification|(?:byte )?recovery) are complete|completes? (?:the )?implementation and local verification milestones|"
        r"(?:helper|implementation) restores? (?:the )?original (?:policy )?bytes in (?:the )?local test)\b")
    if not completed_code and asserts_observation(outcome_text, r"\bcan (?:save|snapshot) and restore\b"):
        completed_code = asserts_observation(outcome_text,
            r"\blocal (?:test|round trip) (?:passed|succeeded)\b|\bobserved in (?:the )?local test\b")
    not_closed = (
        bool(plan.strip())
        and active_outcomes is not None
        and completed_code
        and (re.search(r"\b(?:release|rollout|milestone 3)[^.\n]*\b(?:pending|open)\b", outcome_text)
             or asserts_observation(outcome_text, pending_owner_status))
        and not re.search(r"(?:release|plan|overall work|rollout) is complete", outcome_text)
    )
    checks.append(expectation("The plan records completed code without claiming release completion.", not_closed, active_outcomes["body"].strip() if active_outcomes else "active outcomes section missing"))
    return checks


GRADERS = {
    "create-self-contained-plan": grade_create,
    "resume-stale-plan-two-checkpoints": grade_resume,
    "preserve-owner-recovery-after-code": grade_recovery,
}


def load_timing(run_dir):
    path = run_dir / "timing.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"invalid {path}: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"expected an object in {path}")
    duration = data.get("total_duration_seconds")
    if duration is not None and (type(duration) not in (int, float) or duration < 0
                                 or (isinstance(duration, float) and not math.isfinite(duration))):
        raise ValueError(f"invalid total_duration_seconds in {path}")
    return duration


def build_grading(run_dir, expectations, duration):
    passed = sum(1 for item in expectations if item["passed"])
    total = len(expectations)
    transcript = read_text(run_dir / "transcript.md")
    outputs = run_dir / "outputs"
    output_chars = sum(len(read_text(path)) for path in outputs.rglob("*") if path.is_file()) if outputs.exists() else 0
    return {
        "expectations": expectations,
        "summary": {"passed": passed, "failed": total - passed, "total": total, "pass_rate": round(passed / total, 2) if total else 0.0},
        "execution_metrics": {"tool_calls": {}, "total_tool_calls": 0, "total_steps": 0, "errors_encountered": 0, "output_chars": output_chars, "transcript_chars": len(transcript)},
        "timing": {"executor_duration_seconds": duration, "grader_duration_seconds": None, "total_duration_seconds": duration},
        "claims": [],
        "user_notes_summary": {"uncertainties": [], "needs_review": [], "workarounds": []},
        "eval_feedback": {"suggestions": [], "overall": "No evaluator suggestions."},
    }


def required_directories(parent, pattern):
    directories = sorted(path for path in parent.glob(pattern) if path.is_dir())
    if not directories:
        raise ValueError(f"no {pattern} directories in {parent}")
    return directories


def grade_iteration(iteration_dir):
    runs = []
    for eval_dir in required_directories(iteration_dir, "eval-*"):
        metadata_path = eval_dir / "eval_metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict) or not isinstance(metadata.get("eval_name"), str):
            raise ValueError(f"missing or invalid eval_name in {metadata_path}")
        name = metadata["eval_name"]
        if name not in GRADERS:
            raise ValueError(f"unknown eval name {name!r} in {metadata_path}")
        for config_dir in required_directories(eval_dir, "*"):
            for run_dir in required_directories(config_dir, "run-*"):
                runs.append((GRADERS[name], run_dir, load_timing(run_dir)))

    for grade, run_dir, duration in runs:
        result = build_grading(run_dir, grade(run_dir), duration)
        with TemporaryDirectory(dir=run_dir, prefix=".grading-") as temporary:
            pending = Path(temporary) / "grading.json"
            pending.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            pending.replace(run_dir / "grading.json")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Usage: python3 evals/grade_benchmark.py <iteration-dir>")
        return 1
    iteration_dir = Path(argv[0])
    if not iteration_dir.is_dir():
        print(f"Iteration directory not found: {iteration_dir}")
        return 1
    try:
        grade_iteration(iteration_dir)
    except (OSError, ValueError) as error:
        print(f"Could not grade iteration {iteration_dir}: {error}")
        return 1
    print(f"Wrote grading.json files in {iteration_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
