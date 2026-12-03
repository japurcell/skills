#!/usr/bin/env python3
"""Self-contained ExecPlan v1 authoring, validation, and status CLI."""

from __future__ import annotations

import argparse
from collections import deque
import fnmatch
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import sys
import tempfile
from typing import Any, Iterator


ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
DEC_RE = re.compile(r"^DEC-[0-9]{2,4}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")

TOP_LEVEL_KEYS = {"schema_version", "slug", "title", "milestones", "tasks", "replacement"}
MILESTONE_KEYS = {"id", "title", "prerequisites", "required_checks"}
TASK_KEYS = {
    "id",
    "milestone",
    "title",
    "prerequisites",
    "write_scope",
    "outputs",
    "required_checks",
    "decision_refs",
    "brief_file",
    "stop_condition",
}
LOCAL_CHECK_KEYS = {"id", "runner", "cmd", "cwd", "timeout_seconds"}
EXTERNAL_CHECK_KEYS = {"id", "runner", "description"}
REPLACEMENT_KEYS = {"probes", "original", "candidate", "comparison", "promotion"}
CANDIDATE_KEYS = {"task_id", "paths"}
COMPARISON_KEYS = {"task_id"}
PROMOTION_KEYS = {"task_id", "approval_check_id"}


class UsageError(Exception):
    """Raised for exit-2 CLI, malformed JSON, schema_version, or Git errors."""


def _install_signal_handlers() -> None:
    def _handle(signum: int, _frame: Any) -> None:
        sys.exit(128 + signum)

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)


def _loads_strict_json(raw: str, source: str) -> Any:
    def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise UsageError(f"{source}: duplicate JSON key {key!r}")
            obj[key] = value
        return obj

    try:
        return json.loads(raw, object_pairs_hook=_reject_duplicates)
    except json.JSONDecodeError as exc:
        raise UsageError(f"{source}: invalid JSON: {exc}") from exc


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_link_or_reparse(info: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(reparse_flag and attributes & reparse_flag)


def _is_safe_scaffold_destination(info: os.stat_result) -> bool:
    return stat.S_ISREG(info.st_mode) and not _is_link_or_reparse(info) and info.st_nlink == 1


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_normalized_posix_path(path: Any, *, allow_dot: bool = False) -> bool:
    if not isinstance(path, str) or not path:
        return False
    if allow_dot and path == ".":
        return True
    if "\\" in path or path.startswith("/") or path.endswith("/"):
        return False
    segments = path.split("/")
    for seg in segments:
        if seg in ("", ".", ".."):
            return False
    return True


def _is_valid_glob_pattern(pattern: Any) -> bool:
    if not _is_normalized_posix_path(pattern, allow_dot=False):
        return False
    for seg in pattern.split("/"):
        if "**" in seg and seg != "**":
            return False
    return True


def _glob_matches_segments(
    pat_segs: list[str], path_segs: list[str], *, prefix: bool = False
) -> bool:
    memo: dict[tuple[int, int], bool] = {}

    def _dp(i: int, j: int) -> bool:
        key = (i, j)
        if key in memo:
            return memo[key]
        if j == len(path_segs) and (prefix or i == len(pat_segs)):
            res = True
        elif i == len(pat_segs):
            res = False
        elif pat_segs[i] == "**":
            res = _dp(i + 1, j) or (j < len(path_segs) and _dp(i, j + 1))
        elif j == len(path_segs):
            res = False
        else:
            res = fnmatch.fnmatchcase(path_segs[j], pat_segs[i]) and _dp(i + 1, j + 1)
        memo[key] = res
        return res

    return _dp(0, 0)


def glob_match(pattern: str, path: str) -> bool:
    return _glob_matches_segments(pattern.split("/"), path.split("/"))


def _paths_overlap_literal(a: str, b: str) -> bool:
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def _pattern_overlaps_path(pattern: str, target_path: str) -> bool:
    target_segments = target_path.split("/")
    return _glob_matches_segments(pattern.split("/"), target_segments, prefix=True) or any(
        glob_match(pattern, "/".join(target_segments[:length]))
        for length in range(1, len(target_segments))
    )


def _plan_path_prefix(plan_rel: str) -> str:
    return "" if plan_rel in ("", ".") else plan_rel + "/"


def _reserved_plan_paths(plan_rel: str) -> tuple[list[str], list[str]]:
    prefix = _plan_path_prefix(plan_rel)
    return (
        [prefix + name for name in ("plan.json", "plan.md", "accomplishment-report.md")],
        [prefix + name for name in ("tasks", "receipts")],
    )


def _pattern_touches_reserved_plan_paths(pattern: str, plan_rel: str) -> bool:
    files, directories = _reserved_plan_paths(plan_rel)
    return any(glob_match(pattern, path) for path in files) or any(
        _pattern_overlaps_path(pattern, path) for path in directories
    )


def _git_run(
    args: list[str],
    *,
    cwd: Path,
    check: bool = False,
) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise UsageError(f"git {' '.join(args)} failed: {err}")
    return proc


def _resolve_main_repo_root(start_dir: Path) -> Path | None:
    proc = _git_run(["worktree", "list", "--porcelain", "-z"], cwd=start_dir)
    if proc.returncode != 0:
        return None
    tokens = proc.stdout.split(b"\0")
    first_worktree: str | None = None
    in_first = False
    for tok in tokens:
        if not tok:
            if in_first:
                break
            continue
        text = tok.decode("utf-8", errors="replace")
        if text.startswith("worktree "):
            if first_worktree is None:
                first_worktree = text[len("worktree "):]
                in_first = True
            else:
                break
        elif in_first and text == "bare":
            raise UsageError("bare Git repositories are not supported")
    if first_worktree is None:
        return None
    return Path(first_worktree).resolve()


def _normalize_plan_rel(plan_dir_arg: str, repo_root: Path | None) -> tuple[Path, str]:
    raw_path = Path(plan_dir_arg)
    abs_path = (Path.cwd() / raw_path).resolve() if not raw_path.is_absolute() else raw_path.resolve()
    if repo_root is not None:
        try:
            rel = abs_path.relative_to(repo_root).as_posix()
            return abs_path, rel
        except ValueError:
            pass
    # Fallback when outside Git repo: try relative to cwd first
    try:
        rel = abs_path.relative_to(Path.cwd().resolve()).as_posix()
        return abs_path, rel
    except ValueError:
        pass
    rel_clean = plan_dir_arg.replace("\\", "/").strip("/")
    while rel_clean.startswith("./"):
        rel_clean = rel_clean[2:]
    return abs_path, rel_clean or "."


def _git_show_text(repo_root: Path, rev: str, rel_path: str) -> str | None:
    proc = _git_run(["show", f"{rev}:{rel_path}"], cwd=repo_root)
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", errors="replace")


def _git_show_bytes(repo_root: Path, rev: str, rel_path: str) -> bytes | None:
    proc = _git_run(["show", f"{rev}:{rel_path}"], cwd=repo_root)
    if proc.returncode != 0:
        return None
    return proc.stdout


def _git_tree_mode(repo_root: Path, rev: str, rel_path: str) -> str | None:
    proc = _git_run(["ls-tree", "-z", rev, "--", rel_path], cwd=repo_root)
    if proc.returncode != 0 or not proc.stdout:
        return None
    entry = proc.stdout.split(b"\0")[0].decode("utf-8", errors="replace")
    if not entry:
        return None
    meta = entry.split("\t", 1)[0]
    parts = meta.split(" ")
    return parts[0] if parts else None


def _git_list_tree_files(repo_root: Path, rev: str, rel_dir: str) -> list[str]:
    prefix = rel_dir.strip("/")
    args = ["ls-tree", "-r", "--name-only", "-z", rev]
    if prefix and prefix != ".":
        args.extend(["--", prefix])
    proc = _git_run(args, cwd=repo_root)
    if proc.returncode != 0 or not proc.stdout:
        return []
    return [p.decode("utf-8", errors="replace") for p in proc.stdout.split(b"\0") if p]


def _check_cycles_and_reachability(
    nodes: list[str],
    prereqs: dict[str, list[str]],
) -> tuple[list[str], dict[str, set[str]]]:
    """Return (cycle_errors, transitive_prerequisites_map)."""
    errors: list[str] = []
    indegree = {n: 0 for n in nodes}
    dependents: dict[str, list[str]] = {n: [] for n in nodes}
    for node in nodes:
        for pre in prereqs.get(node, []):
            if pre in indegree:
                indegree[node] += 1
                dependents[pre].append(node)

    queue = deque(n for n in nodes if indegree[n] == 0)
    topo: list[str] = []
    while queue:
        cur = queue.popleft()
        topo.append(cur)
        for nxt in dependents[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    if len(topo) != len(nodes):
        cyclic = sorted(set(nodes) - set(topo))
        errors.append(f"dependency cycle detected involving: {', '.join(cyclic)}")
        return errors, {}

    trans: dict[str, set[str]] = {}
    for node in topo:
        ancestors: set[str] = set()
        for pre in prereqs.get(node, []):
            if pre in trans:
                ancestors.add(pre)
                ancestors.update(trans[pre])
        trans[node] = ancestors
    return errors, trans


def validate_plan_data(
    data: Any,
    *,
    plan_rel: str,
) -> list[str]:
    """Validate plan.json v1 schema and semantic invariants (shared contract)."""
    if not isinstance(data, dict):
        return ["plan.json top-level value must be a JSON object"]

    if "schema_version" in data:
        sv = data["schema_version"]
        if not (_is_int(sv) and sv == 1):
            raise UsageError(f"unsupported schema_version: {sv!r} (expected 1)")

    errors: list[str] = []
    unknown_top = sorted(set(data.keys()) - TOP_LEVEL_KEYS)
    if unknown_top:
        errors.append(f"unknown top-level keys: {', '.join(unknown_top)}")

    for req in ("schema_version", "slug", "title", "milestones", "tasks"):
        if req not in data:
            errors.append(f"missing required top-level key: {req}")

    slug = data.get("slug")
    if not isinstance(slug, str) or not ID_RE.match(slug):
        errors.append(f"invalid slug {slug!r}: must match {ID_RE.pattern}")

    if not _is_nonempty_str(data.get("title")):
        errors.append("title must be a non-empty string")

    milestones_raw = data.get("milestones")
    tasks_raw = data.get("tasks")

    milestones_by_id: dict[str, dict[str, Any]] = {}
    milestone_prereqs: dict[str, list[str]] = {}
    milestone_checks: dict[str, dict[str, dict[str, Any]]] = {}

    if not isinstance(milestones_raw, list) or len(milestones_raw) == 0:
        errors.append("milestones must be a non-empty array")
    else:
        for idx, m in enumerate(milestones_raw):
            ctx = f"milestones[{idx}]"
            if not isinstance(m, dict):
                errors.append(f"{ctx} must be an object")
                continue
            unknown = sorted(set(m.keys()) - MILESTONE_KEYS)
            if unknown:
                errors.append(f"{ctx}: unknown keys: {', '.join(unknown)}")
            for req in MILESTONE_KEYS:
                if req not in m:
                    errors.append(f"{ctx}: missing required key {req}")
            mid = m.get("id")
            if not isinstance(mid, str) or not ID_RE.match(mid):
                errors.append(f"{ctx}: invalid id {mid!r}")
                continue
            if mid in milestones_by_id:
                errors.append(f"duplicate milestone id: {mid}")
                continue
            milestones_by_id[mid] = m
            if not _is_nonempty_str(m.get("title")):
                errors.append(f"milestone {mid}: title must be a non-empty string")
            prereqs = m.get("prerequisites")
            if not isinstance(prereqs, list) or not all(isinstance(p, str) for p in prereqs):
                errors.append(f"milestone {mid}: prerequisites must be a list of strings")
                milestone_prereqs[mid] = []
            else:
                milestone_prereqs[mid] = prereqs

            milestone_checks[mid] = _validate_required_checks(
                m.get("required_checks"), owner=f"milestone {mid}", allow_external=True, errors=errors
            )

    for mid, prereqs in milestone_prereqs.items():
        seen_p: set[str] = set()
        for pre in prereqs:
            if pre == mid:
                errors.append(f"milestone {mid}: cannot depend on itself")
            elif pre not in milestones_by_id:
                errors.append(f"milestone {mid}: unknown prerequisite milestone {pre!r}")
            if pre in seen_p:
                errors.append(f"milestone {mid}: duplicate prerequisite {pre!r}")
            seen_p.add(pre)

    m_cycle_errs, m_trans = _check_cycles_and_reachability(
        list(milestones_by_id.keys()), milestone_prereqs
    )
    for err in m_cycle_errs:
        errors.append(f"milestones: {err}")

    tasks_by_id: dict[str, dict[str, Any]] = {}
    task_prereqs: dict[str, list[str]] = {}
    task_checks: dict[str, dict[str, dict[str, Any]]] = {}

    if not isinstance(tasks_raw, list) or len(tasks_raw) == 0:
        errors.append("tasks must be a non-empty array")
    else:
        for idx, t in enumerate(tasks_raw):
            ctx = f"tasks[{idx}]"
            if not isinstance(t, dict):
                errors.append(f"{ctx} must be an object")
                continue
            unknown = sorted(set(t.keys()) - TASK_KEYS)
            if unknown:
                errors.append(f"{ctx}: unknown keys: {', '.join(unknown)}")
            for req in (
                "id",
                "milestone",
                "title",
                "prerequisites",
                "write_scope",
                "outputs",
                "required_checks",
                "decision_refs",
                "stop_condition",
            ):
                if req not in t:
                    errors.append(f"{ctx}: missing required key {req}")
            tid = t.get("id")
            if not isinstance(tid, str) or not ID_RE.match(tid):
                errors.append(f"{ctx}: invalid id {tid!r}")
                continue
            if tid in tasks_by_id:
                errors.append(f"duplicate task id: {tid}")
                continue
            tasks_by_id[tid] = t

            t_mile = t.get("milestone")
            if not isinstance(t_mile, str) or t_mile not in milestones_by_id:
                errors.append(f"task {tid}: unknown milestone {t_mile!r}")

            if not _is_nonempty_str(t.get("title")):
                errors.append(f"task {tid}: title must be a non-empty string")
            if not _is_nonempty_str(t.get("stop_condition")):
                errors.append(f"task {tid}: stop_condition must be a non-empty string")

            prereqs = t.get("prerequisites")
            if not isinstance(prereqs, list) or not all(isinstance(p, str) for p in prereqs):
                errors.append(f"task {tid}: prerequisites must be a list of strings")
                task_prereqs[tid] = []
            else:
                task_prereqs[tid] = prereqs

            write_scope = t.get("write_scope")
            valid_scopes: list[str] = []
            if not isinstance(write_scope, list) or len(write_scope) == 0:
                errors.append(f"task {tid}: write_scope must be a non-empty list")
            else:
                for pat in write_scope:
                    if not _is_valid_glob_pattern(pat):
                        errors.append(f"task {tid}: invalid write_scope pattern {pat!r}")
                    else:
                        if _pattern_touches_reserved_plan_paths(pat, plan_rel):
                            errors.append(
                                f"task {tid}: write_scope pattern {pat!r} matches reserved plan control path under {plan_rel}"
                            )
                        valid_scopes.append(pat)

            outputs = t.get("outputs")
            if not isinstance(outputs, list):
                errors.append(f"task {tid}: outputs must be a list")
            else:
                for out in outputs:
                    if not _is_normalized_posix_path(out, allow_dot=False):
                        errors.append(f"task {tid}: invalid output path {out!r}")
                    elif valid_scopes and not any(glob_match(pat, out) for pat in valid_scopes):
                        errors.append(
                            f"task {tid}: output {out!r} is not matched by any write_scope pattern"
                        )

            task_checks[tid] = _validate_required_checks(
                t.get("required_checks"), owner=f"task {tid}", allow_external=False, errors=errors
            )

            dec_refs = t.get("decision_refs")
            if not isinstance(dec_refs, list) or not all(
                isinstance(d, str) and DEC_RE.match(d) for d in dec_refs
            ):
                errors.append(f"task {tid}: decision_refs must be a list of DEC-NN identifiers")

            brief_file = t.get("brief_file")
            if brief_file is not None:
                if (
                    not _is_normalized_posix_path(brief_file, allow_dot=False)
                    or not brief_file.startswith("tasks/")
                    or not brief_file.endswith(".md")
                ):
                    errors.append(
                        f"task {tid}: brief_file {brief_file!r} must be plan-dir-relative tasks/<subpath>.md"
                    )

    for tid, prereqs in task_prereqs.items():
        seen_p: set[str] = set()
        t_mile = tasks_by_id[tid].get("milestone")
        for pre in prereqs:
            if pre == tid:
                errors.append(f"task {tid}: cannot depend on itself")
            elif pre not in tasks_by_id:
                errors.append(f"task {tid}: unknown prerequisite task {pre!r}")
            else:
                pre_mile = tasks_by_id[pre].get("milestone")
                if (
                    isinstance(t_mile, str)
                    and isinstance(pre_mile, str)
                    and t_mile in m_trans
                    and pre_mile != t_mile
                    and pre_mile not in m_trans[t_mile]
                ):
                    errors.append(
                        f"task {tid} (milestone {t_mile}) depends on task {pre} "
                        f"(milestone {pre_mile}), which is not a prerequisite milestone"
                    )
            if pre in seen_p:
                errors.append(f"task {tid}: duplicate prerequisite {pre!r}")
            seen_p.add(pre)

    t_cycle_errs, t_trans = _check_cycles_and_reachability(
        list(tasks_by_id.keys()), task_prereqs
    )
    for err in t_cycle_errs:
        errors.append(f"tasks: {err}")

    replacement = data.get("replacement")
    if replacement is not None:
        _validate_replacement(
            replacement,
            tasks_by_id=tasks_by_id,
            task_checks=task_checks,
            t_trans=t_trans,
            milestones_by_id=milestones_by_id,
            milestone_checks=milestone_checks,
            m_trans=m_trans,
            errors=errors,
        )

    return errors


def _validate_required_checks(
    checks: Any,
    *,
    owner: str,
    allow_external: bool,
    errors: list[str],
) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(checks, list):
        errors.append(f"{owner}: required_checks must be a list")
        return by_id

    for index, check in enumerate(checks):
        _validate_check(
            check,
            owner=f"{owner}.required_checks[{index}]",
            allow_external=allow_external,
            seen=by_id,
            errors=errors,
        )
    return by_id


def _validate_check(
    chk: Any,
    *,
    owner: str,
    allow_external: bool,
    seen: dict[str, dict[str, Any]],
    errors: list[str],
) -> None:
    if not isinstance(chk, dict):
        errors.append(f"{owner}: check must be an object")
        return
    cid = chk.get("id")
    if not isinstance(cid, str) or not ID_RE.match(cid):
        errors.append(f"{owner}: invalid check id {cid!r}")
    elif cid in seen:
        errors.append(f"{owner}: duplicate check id {cid!r}")
    else:
        seen[cid] = chk

    runner = chk.get("runner")
    if runner == "local":
        unknown = sorted(set(chk.keys()) - LOCAL_CHECK_KEYS)
        if unknown:
            errors.append(f"{owner}: unknown keys for local check: {', '.join(unknown)}")
        cmd = chk.get("cmd")
        if (
            not isinstance(cmd, list)
            or len(cmd) == 0
            or not all(isinstance(arg, str) and arg != "" for arg in cmd)
        ):
            errors.append(f"{owner}: local check cmd must be a non-empty list of non-empty strings")
        cwd = chk.get("cwd", ".")
        if not _is_normalized_posix_path(cwd, allow_dot=True):
            errors.append(f"{owner}: invalid cwd {cwd!r}")
        timeout = chk.get("timeout_seconds", 300)
        if not (_is_int(timeout) and timeout > 0):
            errors.append(f"{owner}: timeout_seconds must be a positive integer")
    elif runner in ("ci", "manual"):
        if not allow_external:
            errors.append(f"{owner}: runner {runner!r} is only allowed on milestones, not tasks")
            return
        unknown = sorted(set(chk.keys()) - EXTERNAL_CHECK_KEYS)
        if unknown:
            errors.append(f"{owner}: unknown keys for {runner} check: {', '.join(unknown)}")
        if not _is_nonempty_str(chk.get("description")):
            errors.append(f"{owner}: {runner} check requires a non-empty description")
    else:
        errors.append(f"{owner}: invalid check runner {runner!r}")


def _validate_replacement(
    rep: Any,
    *,
    tasks_by_id: dict[str, dict[str, Any]],
    task_checks: dict[str, dict[str, dict[str, Any]]],
    t_trans: dict[str, set[str]],
    milestones_by_id: dict[str, dict[str, Any]],
    milestone_checks: dict[str, dict[str, dict[str, Any]]],
    m_trans: dict[str, set[str]],
    errors: list[str],
) -> None:
    if not isinstance(rep, dict):
        errors.append("replacement must be an object or null")
        return
    unknown = sorted(set(rep.keys()) - REPLACEMENT_KEYS)
    if unknown:
        errors.append(f"replacement: unknown keys: {', '.join(unknown)}")
    for req in ("probes", "original", "candidate", "comparison", "promotion"):
        if req not in rep:
            errors.append(f"replacement: missing required key {req}")

    probes = rep.get("probes")
    valid_probes: list[str] = []
    if not isinstance(probes, list) or not all(isinstance(p, str) for p in probes):
        errors.append("replacement.probes must be a list of task IDs")
    else:
        for pid in probes:
            if pid not in tasks_by_id:
                errors.append(f"replacement.probes: unknown task id {pid!r}")
            else:
                valid_probes.append(pid)

    original = rep.get("original")
    valid_original: list[str] = []
    if not isinstance(original, list) or len(original) == 0:
        errors.append("replacement.original must be a non-empty list of paths")
    else:
        for path in original:
            if not _is_normalized_posix_path(path, allow_dot=False):
                errors.append(f"replacement.original: invalid path {path!r}")
            else:
                valid_original.append(path)

    candidate = rep.get("candidate")
    cand_tid: str | None = None
    cand_paths: list[str] = []
    if not isinstance(candidate, dict):
        errors.append("replacement.candidate must be an object")
    else:
        u = sorted(set(candidate.keys()) - CANDIDATE_KEYS)
        if u:
            errors.append(f"replacement.candidate: unknown keys: {', '.join(u)}")
        tid = candidate.get("task_id")
        if not isinstance(tid, str) or tid not in tasks_by_id:
            errors.append(f"replacement.candidate.task_id: unknown task {tid!r}")
        else:
            cand_tid = tid
        paths = candidate.get("paths")
        if not isinstance(paths, list) or len(paths) == 0:
            errors.append("replacement.candidate.paths must be a non-empty list of paths")
        else:
            for path in paths:
                if not _is_normalized_posix_path(path, allow_dot=False):
                    errors.append(f"replacement.candidate.paths: invalid path {path!r}")
                else:
                    cand_paths.append(path)

    comparison = rep.get("comparison")
    comp_tid: str | None = None
    if not isinstance(comparison, dict):
        errors.append("replacement.comparison must be an object")
    else:
        u = sorted(set(comparison.keys()) - COMPARISON_KEYS)
        if u:
            errors.append(f"replacement.comparison: unknown keys: {', '.join(u)}")
        tid = comparison.get("task_id")
        if not isinstance(tid, str) or tid not in tasks_by_id:
            errors.append(f"replacement.comparison.task_id: unknown task {tid!r}")
        else:
            comp_tid = tid

    promotion = rep.get("promotion")
    prom_tid: str | None = None
    approval_cid: str | None = None
    if not isinstance(promotion, dict):
        errors.append("replacement.promotion must be an object")
    else:
        u = sorted(set(promotion.keys()) - PROMOTION_KEYS)
        if u:
            errors.append(f"replacement.promotion: unknown keys: {', '.join(u)}")
        tid = promotion.get("task_id")
        if not isinstance(tid, str) or tid not in tasks_by_id:
            errors.append(f"replacement.promotion.task_id: unknown task {tid!r}")
        else:
            prom_tid = tid
        acid = promotion.get("approval_check_id")
        if acid is not None:
            if not isinstance(acid, str) or not ID_RE.match(acid):
                errors.append(f"replacement.promotion.approval_check_id: invalid id {acid!r}")
            else:
                approval_cid = acid

    # Distinctness of all named replacement task IDs
    named_ids = list(valid_probes)
    for x in (cand_tid, comp_tid, prom_tid):
        if x is not None:
            named_ids.append(x)
    if len(named_ids) != len(set(named_ids)):
        errors.append("replacement task IDs (probes, candidate, comparison, promotion) must be distinct")

    # Candidate paths disjoint from original (symmetric prefix + glob check)
    for cpath in cand_paths:
        for opath in valid_original:
            if (
                _paths_overlap_literal(cpath, opath)
                or _pattern_overlaps_path(cpath, opath)
                or _pattern_overlaps_path(opath, cpath)
            ):
                errors.append(
                    f"replacement.candidate.paths entry {cpath!r} overlaps original path {opath!r}"
                )

    # Candidate paths covered by candidate task's write_scope and outputs
    if cand_tid is not None:
        ctask = tasks_by_id[cand_tid]
        raw_scopes = ctask.get("write_scope")
        c_scopes = (
            [p for p in raw_scopes if _is_valid_glob_pattern(p)]
            if isinstance(raw_scopes, list)
            else []
        )
        raw_outputs = ctask.get("outputs")
        c_outputs = {path for path in raw_outputs if isinstance(path, str)} if isinstance(raw_outputs, list) else set()
        for cpath in cand_paths:
            if not any(glob_match(pat, cpath) for pat in c_scopes):
                errors.append(
                    f"replacement.candidate.paths entry {cpath!r} is not matched by candidate task {cand_tid} write_scope"
                )
            if cpath not in c_outputs:
                errors.append(
                    f"replacement.candidate.paths entry {cpath!r} is missing from candidate task {cand_tid} outputs"
                )

    # Comparison task: >=1 local check and transitive prereqs on all probes + candidate
    if comp_tid is not None:
        comp_local = [c for c in task_checks.get(comp_tid, {}).values() if c.get("runner") == "local"]
        if not comp_local:
            errors.append(f"replacement.comparison task {comp_tid} must declare at least one local check")
        comp_anc = t_trans.get(comp_tid, set())
        for pid in valid_probes:
            if pid not in comp_anc:
                errors.append(
                    f"replacement.comparison task {comp_tid} must depend transitively on probe {pid}"
                )
        if cand_tid is not None and cand_tid not in comp_anc:
            errors.append(
                f"replacement.comparison task {comp_tid} must depend transitively on candidate {cand_tid}"
            )

    # Promotion task: transitive prereq on comparison + optional manual approval check
    if prom_tid is not None:
        prom_anc = t_trans.get(prom_tid, set())
        if comp_tid is not None and comp_tid not in prom_anc:
            errors.append(
                f"replacement.promotion task {prom_tid} must depend transitively on comparison {comp_tid}"
            )
        if approval_cid is not None:
            prom_mile = tasks_by_id[prom_tid].get("milestone")
            allowed_miles: set[str] = set()
            if isinstance(prom_mile, str) and prom_mile in milestones_by_id:
                allowed_miles.add(prom_mile)
                allowed_miles.update(m_trans.get(prom_mile, set()))
            found_manual = False
            for mid in allowed_miles:
                chk = milestone_checks.get(mid, {}).get(approval_cid)
                if chk is not None and chk.get("runner") == "manual":
                    found_manual = True
                    break
            if not found_manual:
                errors.append(
                    f"replacement.promotion.approval_check_id {approval_cid!r} must reference a manual check "
                    f"on milestone {prom_mile!r} or one of its prerequisite milestones"
                )

    # Original path isolation: no task other than promotion (or transitive dependents of promotion)
    # may have a write_scope overlapping any path in original.
    if valid_original and prom_tid is not None:
        for tid, task in tasks_by_id.items():
            if tid == prom_tid or prom_tid in t_trans.get(tid, set()):
                continue
            scopes = task.get("write_scope", [])
            if not isinstance(scopes, list):
                continue
            for pat in scopes:
                if not _is_valid_glob_pattern(pat):
                    continue
                for opath in valid_original:
                    if _pattern_overlaps_path(pat, opath):
                        errors.append(
                            f"task {tid}: write_scope {pat!r} overlaps replacement.original {opath!r} "
                            f"without depending on promotion task {prom_tid}"
                        )


def _find_dec_anchors(plan_md: str) -> set[str]:
    anchors: set[str] = set()
    heading_re = re.compile(r"^\s{0,3}#{1,6}\s+(DEC-[0-9]{2,4})\b")
    list_re = re.compile(r"^\s*[-*+]\s+(DEC-[0-9]{2,4}):")
    for line in plan_md.splitlines():
        m1 = heading_re.match(line)
        if m1:
            anchors.add(m1.group(1))
            continue
        m2 = list_re.match(line)
        if m2:
            anchors.add(m2.group(1))
    return anchors


def _task_authoring_references(
    data: dict[str, Any], anchors: set[str]
) -> Iterator[tuple[Any, list[str], str | None]]:
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return
    for task in tasks:
        if not isinstance(task, dict):
            continue
        refs = task.get("decision_refs")
        if not isinstance(refs, list):
            refs = []
        unanchored = [ref for ref in refs if isinstance(ref, str) and DEC_RE.match(ref) and ref not in anchors]
        brief = task.get("brief_file")
        valid_brief = (
            brief
            if _is_normalized_posix_path(brief, allow_dot=False)
            and brief.startswith("tasks/")
            and brief.endswith(".md")
            else None
        )
        yield task.get("id", "<unknown>"), unanchored, valid_brief


def _validate_authoring_disk(
    plan_dir: Path,
    data: dict[str, Any],
    errors: list[str],
) -> None:
    plan_md_path = plan_dir / "plan.md"
    if not plan_md_path.is_file():
        errors.append(f"missing plan.md at {plan_md_path}")
        anchors: set[str] = set()
    else:
        anchors = _find_dec_anchors(plan_md_path.read_text(encoding="utf-8", errors="replace"))

    if not isinstance(data.get("tasks"), list):
        return
    references = list(_task_authoring_references(data, anchors))
    briefs = [(tid, brief) for tid, _, brief in references if brief is not None]
    tasks_dir_resolved: Path | None = None
    if briefs:
        tasks_dir = plan_dir / "tasks"
        try:
            tasks_dir_info = tasks_dir.lstat()
            if not stat.S_ISDIR(tasks_dir_info.st_mode) or _is_link_or_reparse(tasks_dir_info):
                errors.append(f"tasks path is not a directory: {tasks_dir}")
            else:
                tasks_dir_resolved = tasks_dir.resolve(strict=True)
                tasks_dir_resolved.relative_to(plan_dir.resolve(strict=True))
        except (OSError, ValueError):
            errors.append(f"tasks directory is missing or escapes plan directory: {tasks_dir}")
    for tid, unanchored, brief in references:
        for dec in unanchored:
            errors.append(
                f"task {tid}: decision_ref {dec} not anchored in plan.md "
                f"(expected ATX heading or '- {dec}:' list label)"
            )
        if brief is not None and tasks_dir_resolved is not None:
            brief_path = plan_dir / brief
            try:
                resolved = brief_path.resolve(strict=True)
                resolved.relative_to(tasks_dir_resolved)
                if not stat.S_ISREG(resolved.stat().st_mode):
                    raise ValueError("brief target is not a regular file")
            except FileNotFoundError:
                errors.append(f"task {tid}: brief_file {brief!r} is missing or dangling")
            except (OSError, RuntimeError, ValueError):
                errors.append(
                    f"task {tid}: brief_file {brief!r} is cyclic, non-regular, or escapes {tasks_dir}"
                )


def _validate_authoring_git(
    repo_root: Path,
    rev: str,
    plan_rel: str,
    data: dict[str, Any],
    errors: list[str],
) -> None:
    prefix = _plan_path_prefix(plan_rel)
    plan_md = _git_show_text(repo_root, rev, f"{prefix}plan.md")
    if plan_md is None:
        errors.append(f"missing {prefix}plan.md at {rev}")
        anchors: set[str] = set()
    else:
        anchors = _find_dec_anchors(plan_md)

    for tid, unanchored, brief in _task_authoring_references(data, anchors):
        for dec in unanchored:
            errors.append(
                f"task {tid}: decision_ref {dec} not anchored in {prefix}plan.md at {rev}"
            )
        if brief is not None:
            valid, reason = _git_brief_target_is_regular(repo_root, rev, prefix, brief)
            if not valid:
                errors.append(f"task {tid}: brief_file {brief!r} {reason} at {rev}")


def _git_brief_target_is_regular(
    repo_root: Path, rev: str, prefix: str, brief: str
) -> tuple[bool, str]:
    root_parts = [part for part in f"{prefix}tasks".split("/") if part]
    current_parts = list(root_parts)
    pending = brief[len("tasks/"):].split("/")
    symlink_count = 0
    while pending:
        component = pending.pop(0)
        if component in ("", "."):
            continue
        if component == "..":
            if len(current_parts) <= len(root_parts):
                return False, "escapes tasks/"
            current_parts.pop()
            continue

        current_parts.append(component)
        current = "/".join(current_parts)
        mode = _git_tree_mode(repo_root, rev, current)
        if mode is None:
            return False, "is missing or dangling"
        if mode == "120000":
            symlink_count += 1
            if symlink_count > 40:
                return False, "is cyclic"
            target_bytes = _git_show_bytes(repo_root, rev, current)
            if (
                target_bytes is None
                or not target_bytes
                or b"\0" in target_bytes
                or target_bytes.startswith(b"/")
                or b"\\" in target_bytes
            ):
                return False, "has an invalid symlink target"
            current_parts.pop()
            target = os.fsdecode(target_bytes)
            if os.fsencode(target) != target_bytes:
                return False, "has a symlink target that cannot be represented safely"
            pending = target.split("/") + pending
            continue
        if pending:
            if mode != "040000":
                return False, "contains a non-directory path component"
        elif mode in {"100644", "100755"}:
            return True, ""
        else:
            return False, "does not resolve to a regular file"

    return False, "does not resolve to a regular file"


def _load_plan_source(
    plan_dir_arg: str,
    rev: str | None,
) -> tuple[dict[str, Any], Path, str, Path | None, str | None]:
    """Return (plan_data, abs_plan_dir, plan_rel, repo_root, resolved_rev)."""
    raw_path = Path(plan_dir_arg)
    abs_path = (Path.cwd() / raw_path).resolve() if not raw_path.is_absolute() else raw_path.resolve()
    search_start = abs_path if abs_path.exists() else Path.cwd()
    repo_root = _resolve_main_repo_root(search_start)
    abs_path, plan_rel = _normalize_plan_rel(plan_dir_arg, repo_root)

    if rev is not None:
        if repo_root is None:
            raise UsageError("--rev requires a Git repository")
        verify = _git_run(["rev-parse", "--verify", f"{rev}^{{commit}}"], cwd=repo_root)
        if verify.returncode != 0:
            raise UsageError(f"invalid Git revision: {rev!r}")
        resolved_rev = verify.stdout.decode("utf-8", errors="replace").strip()
        prefix = _plan_path_prefix(plan_rel)
        raw_json = _git_show_text(repo_root, resolved_rev, f"{prefix}plan.json")
        if raw_json is None:
            raise UsageError(f"{prefix}plan.json not found at revision {rev}")
        data = _loads_strict_json(raw_json, f"{rev}:{prefix}plan.json")
        return data, abs_path, plan_rel, repo_root, resolved_rev

    plan_json_path = abs_path / "plan.json"
    if not plan_json_path.is_file():
        raise UsageError(f"plan.json not found at {plan_json_path}")
    try:
        raw_json = plan_json_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"failed to read {plan_json_path}: {exc}") from exc
    data = _loads_strict_json(raw_json, str(plan_json_path))
    return data, abs_path, plan_rel, repo_root, None


def _is_code_tree_equivalent(
    repo_root: Path,
    plan_rel: str,
    plan_data: dict[str, Any],
    sha_a: str,
    sha_b: str,
) -> bool:
    if sha_a == sha_b:
        return True
    proc = _git_run(["diff", "--name-only", "-z", "--no-renames", "--ignore-submodules=none", sha_a, sha_b], cwd=repo_root)
    if proc.returncode != 0:
        return False
    prefix = _plan_path_prefix(plan_rel)
    allowed: set[str] = {f"{prefix}accomplishment-report.md"}
    for t in plan_data.get("tasks", []):
        if isinstance(t, dict) and isinstance(t.get("id"), str):
            allowed.add(f"{prefix}receipts/tasks/{t['id']}.json")
    for m in plan_data.get("milestones", []):
        if isinstance(m, dict) and isinstance(m.get("id"), str):
            allowed.add(f"{prefix}receipts/milestones/{m['id']}.json")
    changed = [p.decode("utf-8", errors="replace") for p in proc.stdout.split(b"\0") if p]
    return all(path in allowed for path in changed)


def _validated_task_receipt_sha(receipt: dict[str, Any], task: dict[str, Any]) -> str | None:
    if not (_is_int(receipt.get("schema_version")) and receipt["schema_version"] == 1):
        raise ValueError("unsupported task receipt schema_version")
    if receipt.get("kind") != "task" or receipt.get("task_id") != task["id"]:
        raise ValueError("task receipt header mismatch")
    if receipt.get("outcome") != "pass":
        raise ValueError("task receipt outcome is not pass")
    if not isinstance(receipt.get("base_sha"), str) or not SHA_RE.fullmatch(receipt["base_sha"]):
        raise ValueError("invalid task receipt base_sha")
    tested_sha = receipt.get("tested_sha")
    dirty = receipt.get("dirty")
    if tested_sha is None:
        if dirty is not True:
            raise ValueError("task receipt with null tested_sha must be dirty")
    elif not isinstance(tested_sha, str) or not SHA_RE.fullmatch(tested_sha) or dirty is not False:
        raise ValueError("invalid committed task receipt tested_sha/dirty state")
    if receipt.get("outputs") != task["outputs"]:
        raise ValueError("task receipt outputs mismatch")
    if not _is_nonempty_str(receipt.get("recorded_at")):
        raise ValueError("missing task receipt recorded_at")

    raw_checks = receipt.get("checks")
    if not isinstance(raw_checks, list):
        raise ValueError("task receipt checks must be a list")
    declared = {check["id"]: check for check in task["required_checks"]}
    actual: dict[str, dict[str, Any]] = {}
    for check in raw_checks:
        if not isinstance(check, dict):
            raise ValueError("task check evidence must be an object")
        check_id = check.get("id")
        if not isinstance(check_id, str) or check_id not in declared or check_id in actual:
            raise ValueError("task check evidence does not match declared checks")
        expected = declared[check_id]
        if (
            check.get("runner") != "local"
            or check.get("cmd") != expected["cmd"]
            or check.get("outcome") != "pass"
            or not _is_int(check.get("exit_code"))
            or check["exit_code"] != 0
            or check.get("timed_out") is not False
            or not isinstance(check.get("summary"), str)
            or "log_path" not in check
            or check["log_path"] is not None
        ):
            raise ValueError("task check evidence is not a valid pass")
        actual[check_id] = check
    if set(actual) != set(declared):
        raise ValueError("task receipt does not contain every declared check")
    return tested_sha


def _validated_milestone_receipt_status(
    receipt: dict[str, Any],
    milestone: dict[str, Any],
    member_task_ids: set[str],
    task_receipt_shas: dict[str, str],
    *,
    repo_root: Path | None,
    plan_rel: str,
    plan_data: dict[str, Any],
) -> tuple[str, list[str], list[str]]:
    """Validate receipt check evidence and derive status from declared checks."""
    if not (_is_int(receipt.get("schema_version")) and receipt.get("schema_version") == 1):
        raise ValueError("unsupported receipt schema_version")
    if not isinstance(receipt.get("tested_sha"), str) or not SHA_RE.fullmatch(receipt["tested_sha"]):
        raise ValueError("invalid tested_sha")
    task_receipts = receipt.get("task_receipts")
    if not isinstance(task_receipts, dict) or not all(
        isinstance(task_id, str)
        and task_id in member_task_ids
        and isinstance(sha, str)
        and SHA_RE.fullmatch(sha)
        and task_receipt_shas.get(task_id) == sha
        for task_id, sha in task_receipts.items()
    ):
        raise ValueError("invalid task_receipts")
    if not _is_nonempty_str(receipt.get("recorded_at")):
        raise ValueError("missing recorded_at")
    raw_checks = receipt.get("checks")
    if not isinstance(raw_checks, list):
        raise ValueError("checks must be a list")
    declared = {check["id"]: check for check in milestone["required_checks"]}
    actual: dict[str, dict[str, Any]] = {}
    for check in raw_checks:
        if not isinstance(check, dict):
            raise ValueError("check evidence must be an object")
        check_id = check.get("id")
        if not isinstance(check_id, str) or check_id not in declared or check_id in actual:
            raise ValueError("check evidence does not match declared checks")
        expected = declared[check_id]
        if check.get("runner") != expected["runner"]:
            raise ValueError("check runner mismatch")
        outcome = check.get("outcome")
        if not isinstance(outcome, str) or outcome not in {"pass", "pending", "fail", "failed"}:
            raise ValueError("invalid check outcome")
        is_failed = outcome in {"fail", "failed"}
        if expected["runner"] == "local":
            if check.get("cmd") != expected["cmd"] or not isinstance(check.get("timed_out"), bool):
                raise ValueError("incomplete local check evidence")
            if outcome == "pending":
                if check.get("exit_code") is not None or check.get("summary") is not None:
                    raise ValueError("pending local check has completed evidence")
            elif (
                not _is_int(check.get("exit_code"))
                or not isinstance(check.get("summary"), str)
            ):
                raise ValueError("incomplete completed local check evidence")
            elif outcome == "pass" and (check["exit_code"] != 0 or check["timed_out"]):
                raise ValueError("local check pass contradicts exit evidence")
            elif is_failed and check["exit_code"] == 0 and not check["timed_out"]:
                raise ValueError("local check failure contradicts exit evidence")
        elif outcome == "pending":
            if any(check.get(key) is not None for key in ("tested_sha", "ref", "summary")):
                raise ValueError("pending external check has completed evidence")
        elif (
            not isinstance(check.get("tested_sha"), str)
            or not SHA_RE.fullmatch(check["tested_sha"])
            or not _is_nonempty_str(check.get("ref"))
            or ("summary" in check and check["summary"] is not None and not isinstance(check["summary"], str))
        ):
            raise ValueError("incomplete completed external check evidence")
        elif repo_root is not None and not _is_code_tree_equivalent(
            repo_root,
            plan_rel,
            plan_data,
            check["tested_sha"],
            receipt["tested_sha"],
        ):
            raise ValueError("external check tested_sha is not code-tree-equivalent to milestone tested_sha")
        actual[check_id] = check
    if set(actual) != set(declared):
        raise ValueError("receipt does not contain every declared check")

    check_order = [check["id"] for check in milestone["required_checks"]]
    pending = [cid for cid in check_order if actual[cid]["outcome"] == "pending"]
    failed = [cid for cid in check_order if actual[cid]["outcome"] in {"fail", "failed"}]
    all_member_tasks_recorded = set(task_receipts) == member_task_ids
    derived = "met" if not pending and not failed and all_member_tasks_recorded else "open"
    if receipt.get("status") != derived:
        raise ValueError("receipt status contradicts check evidence")
    raw_pending = receipt.get("pending_checks")
    raw_failed = receipt.get("failed_checks")
    if (
        not isinstance(raw_pending, list)
        or not all(isinstance(cid, str) for cid in raw_pending)
        or len(raw_pending) != len(set(raw_pending))
        or set(raw_pending) != set(pending)
        or not isinstance(raw_failed, list)
        or not all(isinstance(cid, str) for cid in raw_failed)
        or len(raw_failed) != len(set(raw_failed))
        or set(raw_failed) != set(failed)
    ):
        raise ValueError("receipt pending/failed check lists contradict check evidence")
    return derived, pending, failed


def _sanitize_slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:64].strip("-")
    return s


def _resolve_init_plan_dir(raw_path: str) -> Path:
    path = Path(raw_path)
    components = list(path.parts)
    current = Path(path.anchor) if path.is_absolute() else Path.cwd()
    if path.is_absolute():
        components = components[1:]
    components = [part for part in components if part not in ("", ".")]
    for index, component in enumerate(components):
        if component == "..":
            current = current.parent
            continue
        candidate = current / component
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            current = candidate
            continue
        except OSError as exc:
            raise ValueError(f"cannot inspect plan path component {candidate}: {exc}") from exc
        if _is_link_or_reparse(info):
            if index == len(components) - 1:
                raise ValueError(f"plan directory must not be a symlink: {candidate}")
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError) as exc:
                raise ValueError(f"plan path contains a dangling symlink: {candidate}") from exc
            known_aliases = {
                Path("/tmp"): Path("/private/tmp"),
                Path("/var"): Path("/private/var"),
            }
            if known_aliases.get(candidate) != resolved:
                raise ValueError(f"plan path contains a symlinked parent: {candidate}")
            current = resolved
        else:
            current = candidate
    return current


def cmd_init(args: argparse.Namespace) -> int:
    try:
        plan_dir = _resolve_init_plan_dir(args.plan_dir)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if plan_dir.exists() and not plan_dir.is_dir():
        print(f"error: plan path is not a directory: {plan_dir}", file=sys.stderr)
        return 1
    if plan_dir.exists() and not args.force:
        print(
            f"error: directory already exists: {plan_dir} (pass --force to overwrite plan.md and plan.json)",
            file=sys.stderr,
        )
        return 1

    slug = args.slug if args.slug is not None else _sanitize_slug(plan_dir.resolve().name)
    if not ID_RE.match(slug):
        raise UsageError(f"invalid slug {slug!r}: must match {ID_RE.pattern}")
    if not _is_nonempty_str(args.title):
        raise UsageError("--title must be a non-empty string")

    scaffold_dirs = (
        plan_dir,
        plan_dir / "tasks",
        plan_dir / "receipts",
        plan_dir / "receipts" / "tasks",
        plan_dir / "receipts" / "milestones",
    )
    for directory in scaffold_dirs:
        try:
            info = directory.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            print(f"error: cannot inspect scaffold directory {directory}: {exc}", file=sys.stderr)
            return 1
        if not stat.S_ISDIR(info.st_mode) or _is_link_or_reparse(info):
            print(f"error: scaffold path component must be a directory: {directory}", file=sys.stderr)
            return 1

    if args.force and plan_dir.is_dir():
        for name in ("plan.md", "plan.json"):
            target = plan_dir / name
            try:
                info = target.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                print(f"error: cannot inspect scaffold destination {target}: {exc}", file=sys.stderr)
                return 1
            if not _is_safe_scaffold_destination(info):
                print(f"error: scaffold destination must be an unlinked regular file: {target}", file=sys.stderr)
                return 1

    plan_dir.mkdir(parents=True, exist_ok=True)
    for directory in scaffold_dirs[1:]:
        directory.mkdir(parents=True, exist_ok=True)
    plan_root = plan_dir.resolve(strict=True)
    for directory in scaffold_dirs[1:]:
        resolved = directory.resolve(strict=True)
        try:
            resolved.relative_to(plan_root)
        except ValueError:
            print(f"error: scaffold directory escapes plan directory: {directory}", file=sys.stderr)
            return 1
        directory_info = directory.lstat()
        if not stat.S_ISDIR(directory_info.st_mode) or _is_link_or_reparse(directory_info):
            print(f"error: scaffold path component must be a directory: {directory}", file=sys.stderr)
            return 1

    plan_md = (
        f"# {args.title.strip()}\n\n"
        f"Plan directory: `{plan_dir.as_posix().rstrip('/')}/`\n\n"
        "## Purpose / Big Picture\n\n"
        "Describe the observable outcome and scope boundaries.\n\n"
        "## Context and Orientation\n\n"
        "Name key repository-relative files, invariants, and terms.\n\n"
        "## Architecture and Design Alternatives\n\n"
        "Summarize the alternatives evaluated and why this design was selected.\n\n"
        "## Decision Log\n\n"
        "- DEC-01: Initial plan scaffold created; replace with concrete engineering decisions.\n\n"
        "## Interfaces and Recovery\n\n"
        "Document stable interfaces, contracts, and rollback/recovery steps.\n\n"
        "## Outcomes and Durable Lessons\n\n"
        "Pending implementation.\n"
    )

    plan_json = {
        "schema_version": 1,
        "slug": slug,
        "title": args.title.strip(),
        "milestones": [
            {
                "id": "m1",
                "title": "Milestone 1",
                "prerequisites": [],
                "required_checks": [
                    {
                        "id": "m1-check",
                        "runner": "local",
                        "cmd": ["python3", "-c", "print('ok')"],
                        "cwd": ".",
                        "timeout_seconds": 120,
                    }
                ],
            }
        ],
        "tasks": [
            {
                "id": "t1",
                "milestone": "m1",
                "title": "Initial task",
                "prerequisites": [],
                "write_scope": ["src/example.py"],
                "outputs": ["src/example.py"],
                "required_checks": [
                    {
                        "id": "t1-check",
                        "runner": "local",
                        "cmd": ["python3", "-c", "print('ok')"],
                        "cwd": ".",
                        "timeout_seconds": 120,
                    }
                ],
                "decision_refs": ["DEC-01"],
                "brief_file": None,
                "stop_condition": "Stop after initial task outputs and checks pass.",
            }
        ],
        "replacement": None,
    }

    try:
        _atomic_write_scaffold(plan_dir, "plan.md", plan_md)
        _atomic_write_scaffold(plan_dir, "plan.json", json.dumps(plan_json, indent=2) + "\n")
    except OSError as exc:
        print(f"error: failed to write scaffold: {exc}", file=sys.stderr)
        return 1
    print(f"Initialized ExecPlan at {plan_dir} (slug: {slug})")
    return 0


def _assert_no_reparse_components(path: Path) -> None:
    current = Path(path.anchor)
    for component in path.parts[1:]:
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if _is_link_or_reparse(info):
            raise OSError(f"path contains a symlink or reparse point: {current}")


def _verify_scaffold_destination(dir_fd: int, plan_dir: Path, name: str) -> None:
    try:
        info = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if not _is_safe_scaffold_destination(info):
        raise OSError(f"scaffold destination is no longer an unlinked regular file: {plan_dir / name}")


def _atomic_write_scaffold_windows(plan_dir: Path, name: str, content: str) -> None:
    physical_dir = plan_dir.resolve(strict=True)
    _assert_no_reparse_components(physical_dir)
    opened_dir = physical_dir.stat()
    if not stat.S_ISDIR(opened_dir.st_mode):
        raise OSError(f"plan directory is not a directory: {physical_dir}")

    def verify_destination() -> None:
        try:
            info = (physical_dir / name).lstat()
        except FileNotFoundError:
            return
        if not _is_safe_scaffold_destination(info):
            raise OSError(f"scaffold destination is no longer an unlinked regular file: {physical_dir / name}")

    verify_destination()
    fd, temp_path = tempfile.mkstemp(prefix=f".{name}.", dir=physical_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        _assert_no_reparse_components(physical_dir)
        current = plan_dir.resolve(strict=True)
        current_info = current.stat()
        if (
            not os.path.samefile(current, physical_dir)
            or (current_info.st_dev, current_info.st_ino) != (opened_dir.st_dev, opened_dir.st_ino)
        ):
            raise OSError(f"plan directory changed during scaffold: {plan_dir}")
        verify_destination()
        os.replace(temp_path, physical_dir / name)
    finally:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass


def _atomic_write_scaffold(plan_dir: Path, name: str, content: str) -> None:
    if os.name == "nt":
        _atomic_write_scaffold_windows(plan_dir, name, content)
        return
    dir_fd = os.open(
        plan_dir,
        os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    temp_name: str | None = None
    try:
        opened_dir = os.fstat(dir_fd)
        current_dir = plan_dir.lstat()
        if (
            not stat.S_ISDIR(opened_dir.st_mode)
            or not stat.S_ISDIR(current_dir.st_mode)
            or (opened_dir.st_dev, opened_dir.st_ino) != (current_dir.st_dev, current_dir.st_ino)
        ):
            raise OSError(f"plan directory changed during scaffold: {plan_dir}")

        _verify_scaffold_destination(dir_fd, plan_dir, name)
        for _ in range(10):
            temp_name = f".{name}.{secrets.token_hex(8)}.tmp"
            try:
                fd = os.open(
                    temp_name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                    dir_fd=dir_fd,
                )
                break
            except FileExistsError:
                continue
        else:
            raise OSError(f"could not allocate temporary scaffold file in {plan_dir}")

        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        _verify_scaffold_destination(dir_fd, plan_dir, name)
        os.replace(temp_name, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        os.fsync(dir_fd)
    finally:
        if temp_name is not None:
            try:
                os.unlink(temp_name, dir_fd=dir_fd)
            except FileNotFoundError:
                pass
        os.close(dir_fd)


def _print_validation_errors(plan_rel: str, errors: list[str]) -> None:
    print(f"INVALID: {plan_rel} ({len(errors)} error(s))")
    for error in errors:
        print(f"- {error}")


def cmd_validate(args: argparse.Namespace) -> int:
    data, abs_plan_dir, plan_rel, repo_root, resolved_rev = _load_plan_source(
        args.plan_dir, args.rev
    )
    errors = validate_plan_data(data, plan_rel=plan_rel)
    if isinstance(data, dict):
        if resolved_rev is not None and repo_root is not None:
            _validate_authoring_git(repo_root, resolved_rev, plan_rel, data, errors)
        else:
            _validate_authoring_disk(abs_plan_dir, data, errors)

    valid = len(errors) == 0
    if args.json:
        payload = {
            "valid": valid,
            "plan_dir": plan_rel,
            "rev": resolved_rev,
            "slug": data.get("slug") if isinstance(data, dict) else None,
            "errors": errors,
        }
        print(json.dumps(payload, indent=2))
    elif valid:
        rev_note = f" at {resolved_rev[:12]}" if resolved_rev else ""
        print(f"OK: {plan_rel}{rev_note} (slug: {data.get('slug')})")
    else:
        _print_validation_errors(plan_rel, errors)
    return 0 if valid else 1


def cmd_status(args: argparse.Namespace) -> int:
    data, abs_plan_dir, plan_rel, repo_root, resolved_rev = _load_plan_source(
        args.plan_dir, args.rev
    )
    errors = validate_plan_data(data, plan_rel=plan_rel)
    if errors:
        if args.json:
            print(json.dumps({"valid": False, "plan_dir": plan_rel, "errors": errors}, indent=2))
        else:
            _print_validation_errors(plan_rel, errors)
        return 1

    # Determine reference commit for staleness checks if inside a Git repo
    compare_sha: str | None = resolved_rev
    if compare_sha is None and repo_root is not None:
        head_proc = _git_run(["rev-parse", "--verify", "HEAD^{commit}"], cwd=repo_root)
        if head_proc.returncode == 0:
            compare_sha = head_proc.stdout.decode("utf-8", errors="replace").strip()

    task_receipt_raw: dict[str, str] = {}
    milestone_receipt_raw: dict[str, str] = {}
    valid_task_receipt_shas: dict[str, str] = {}
    orphaned_receipts: list[str] = []
    malformed_receipts: list[str] = []
    receipt_groups = (
        ("receipts/tasks/", {task["id"] for task in data["tasks"]}, task_receipt_raw),
        ("receipts/milestones/", {milestone["id"] for milestone in data["milestones"]}, milestone_receipt_raw),
    )

    prefix = _plan_path_prefix(plan_rel)
    if resolved_rev is not None and repo_root is not None:
        files = _git_list_tree_files(repo_root, resolved_rev, f"{prefix}receipts")
        for fpath in files:
            rel_inside = fpath[len(prefix):] if prefix and fpath.startswith(prefix) else fpath
            for directory, declared_ids, receipts in receipt_groups:
                if not rel_inside.startswith(directory) or not rel_inside.endswith(".json"):
                    continue
                receipt_id = Path(rel_inside).stem
                if receipt_id not in declared_ids or rel_inside != f"{directory}{receipt_id}.json":
                    orphaned_receipts.append(rel_inside)
                    break
                mode = _git_tree_mode(repo_root, resolved_rev, fpath)
                if mode not in {"100644", "100755"}:
                    malformed_receipts.append(rel_inside)
                    break
                content = _git_show_text(repo_root, resolved_rev, fpath)
                if content is not None:
                    receipts[receipt_id] = content
                else:
                    malformed_receipts.append(rel_inside)
                break
    else:
        receipts_root = abs_plan_dir / "receipts"
        try:
            receipts_root_info = receipts_root.lstat()
        except FileNotFoundError:
            receipts_root_info = None
        except OSError:
            receipts_root_info = None
            malformed_receipts.append("receipts")
        receipts_root_ok = (
            receipts_root_info is not None
            and stat.S_ISDIR(receipts_root_info.st_mode)
            and not _is_link_or_reparse(receipts_root_info)
        )
        if receipts_root_info is not None and not receipts_root_ok:
            malformed_receipts.append("receipts")
        for directory, declared_ids, receipts in receipt_groups:
            if not receipts_root_ok:
                continue
            receipt_dir = abs_plan_dir / directory
            try:
                directory_info = receipt_dir.lstat()
            except FileNotFoundError:
                continue
            except OSError:
                malformed_receipts.append(directory.rstrip("/"))
                continue
            if not stat.S_ISDIR(directory_info.st_mode) or _is_link_or_reparse(directory_info):
                malformed_receipts.append(directory.rstrip("/"))
                continue
            try:
                paths = sorted(receipt_dir.iterdir())
            except OSError:
                malformed_receipts.append(directory.rstrip("/"))
                continue
            for path in paths:
                if path.suffix != ".json":
                    continue
                rel_receipt = f"{directory}{path.name}"
                try:
                    info = path.lstat()
                except OSError:
                    malformed_receipts.append(rel_receipt)
                    continue
                if not stat.S_ISREG(info.st_mode) or _is_link_or_reparse(info):
                    malformed_receipts.append(rel_receipt)
                    continue
                if path.stem not in declared_ids:
                    orphaned_receipts.append(rel_receipt)
                else:
                    try:
                        receipts[path.stem] = path.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        malformed_receipts.append(rel_receipt)

    task_statuses: list[dict[str, Any]] = []
    tasks_by_id = {task["id"]: task for task in data["tasks"]}
    for t in data["tasks"]:
        tid = t["id"]
        if tid not in task_receipt_raw:
            task_statuses.append({"id": tid, "milestone": t["milestone"], "status": "pending", "tested_sha": None, "dirty": False})
            continue
        try:
            rec = _loads_strict_json(task_receipt_raw[tid], f"receipts/tasks/{tid}.json")
            if (
                not isinstance(rec, dict)
                or rec.get("kind") != "task"
                or rec.get("task_id") != tid
                or not _is_int(rec.get("schema_version"))
                or rec.get("schema_version") != 1
            ):
                raise ValueError("receipt header mismatch")
            outcome = rec.get("outcome")
            if outcome == "pass":
                tested_sha = _validated_task_receipt_sha(rec, t)
                if tested_sha is not None:
                    valid_task_receipt_shas[tid] = tested_sha
                status = "done"
            else:
                status = "failed"
            task_statuses.append({
                "id": tid,
                "milestone": t["milestone"],
                "status": status,
                "tested_sha": rec.get("tested_sha"),
                "dirty": bool(rec.get("dirty", False)),
            })
        except (UsageError, ValueError):
            malformed_receipts.append(f"receipts/tasks/{tid}.json")
            task_statuses.append({"id": tid, "milestone": t["milestone"], "status": "malformed", "tested_sha": None, "dirty": False})

    milestone_statuses: list[dict[str, Any]] = []
    for m in data["milestones"]:
        mid = m["id"]
        if mid not in milestone_receipt_raw:
            milestone_statuses.append({
                "id": mid,
                "title": m["title"],
                "status": "open",
                "stale": False,
                "tested_sha": None,
                "pending_checks": [c["id"] for c in m["required_checks"]],
                "failed_checks": [],
            })
            continue
        try:
            rec = _loads_strict_json(milestone_receipt_raw[mid], f"receipts/milestones/{mid}.json")
            if (
                not isinstance(rec, dict)
                or rec.get("kind") != "milestone"
                or rec.get("milestone_id") != mid
            ):
                raise ValueError("receipt header mismatch")
            member_task_ids = {t["id"] for t in data["tasks"] if t["milestone"] == mid}
            status, pending_checks, failed_checks = _validated_milestone_receipt_status(
                rec,
                m,
                member_task_ids,
                valid_task_receipt_shas,
                repo_root=repo_root,
                plan_rel=plan_rel,
                plan_data=data,
            )
            tested_sha = rec.get("tested_sha")
            stale = False
            if (
                compare_sha is not None
                and repo_root is not None
                and isinstance(tested_sha, str)
                and SHA_RE.match(tested_sha)
            ):
                stale = not _is_code_tree_equivalent(repo_root, plan_rel, data, tested_sha, compare_sha)
            milestone_statuses.append({
                "id": mid,
                "title": m["title"],
                "status": status,
                "stale": stale,
                "tested_sha": tested_sha,
                "pending_checks": pending_checks,
                "failed_checks": failed_checks,
            })
        except (UsageError, ValueError):
            malformed_receipts.append(f"receipts/milestones/{mid}.json")
            milestone_statuses.append({
                "id": mid,
                "title": m["title"],
                "status": "malformed",
                "stale": False,
                "tested_sha": None,
                "pending_checks": [],
                "failed_checks": [],
            })

    summary = {
        "slug": data["slug"],
        "title": data["title"],
        "plan_dir": plan_rel,
        "rev": resolved_rev,
        "git_head": compare_sha,
        "milestones": milestone_statuses,
        "tasks": task_statuses,
        "orphaned_receipts": sorted(orphaned_receipts),
        "malformed_receipts": sorted(malformed_receipts),
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"ExecPlan: {data['title']} ({data['slug']})")
        print("Milestones:")
        for ms in milestone_statuses:
            flags: list[str] = []
            if ms["stale"]:
                flags.append("STALE")
            if ms["pending_checks"]:
                flags.append(f"pending={','.join(ms['pending_checks'])}")
            if ms["failed_checks"]:
                flags.append(f"failed={','.join(ms['failed_checks'])}")
            suffix = f" ({'; '.join(flags)})" if flags else ""
            print(f"  - [{ms['status']}] {ms['id']}: {ms['title']}{suffix}")
        print("Tasks:")
        for ts in task_statuses:
            extra = " (dirty)" if ts["dirty"] else ""
            print(f"  - [{ts['status']}] {ts['id']} ({ts['milestone']}){extra}")
        if orphaned_receipts:
            print(f"Orphaned receipts: {', '.join(sorted(orphaned_receipts))}")
        if malformed_receipts:
            print(f"Malformed receipts: {', '.join(sorted(malformed_receipts))}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="execplan.py",
        description="Author, validate, and inspect ExecPlan v1 directories.",
        epilog=(
            "Output formats:\n"
            "  Human-readable text on stdout by default; pass --json for a single JSON\n"
            "  object on stdout (exits 0 and 1). Diagnostics for exit 2 go to stderr.\n\n"
            "Exit statuses:\n"
            "  0    Command succeeded\n"
            "  1    Validation/domain failure or broken pipe\n"
            "  2    CLI usage error, malformed/duplicate-key JSON, unknown schema_version, or Git error\n"
            "  130  Interrupted by SIGINT\n"
            "  143  Terminated by SIGTERM"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold a new ExecPlan directory.", allow_abbrev=False)
    p_init.add_argument("plan_dir", help="Target plan directory path.")
    p_init.add_argument("--title", required=True, help="Action-oriented plan title.")
    p_init.add_argument("--slug", default=None, help="Optional plan slug.")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing plan.md and plan.json.")
    p_init.set_defaults(func=cmd_init)

    p_val = sub.add_parser("validate", help="Validate plan.json and authoring references.", allow_abbrev=False)
    p_val.add_argument("plan_dir", help="Plan directory path.")
    p_val.add_argument("--rev", default=None, help="Git revision to validate instead of working tree.")
    p_val.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    p_val.set_defaults(func=cmd_validate)

    p_stat = sub.add_parser("status", help="Derive progress from plan.json and receipts.", allow_abbrev=False)
    p_stat.add_argument("plan_dir", help="Plan directory path.")
    p_stat.add_argument("--rev", default=None, help="Git revision to inspect instead of working tree.")
    p_stat.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    p_stat.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    _install_signal_handlers()
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
        return args.func(args)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except OSError:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
