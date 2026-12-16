#!/usr/bin/env python3
"""Self-contained stateless-over-Git ExecPlan v1 implementation CLI."""

from __future__ import annotations

import argparse
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import fnmatch
from functools import lru_cache
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
from time import sleep
from typing import Any, Callable, Iterator, NamedTuple
import unicodedata


ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
DEC_RE = re.compile(r"^DEC-[0-9]{2,4}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REBIND_KEYS = {
    "schema_version", "branch", "plan_path", "slug", "sequence", "fork_sha",
    "baseline_sha", "baseline_record_sha256", "original_contract_blob_ids",
    "previous_proof_sha256", "previous_target_sha", "previous_contract_blob_ids",
    "previous_contract_sha256", "target_sha", "target_contract_blob_ids",
    "target_contract_sha256", "recorded_at", "proof_sha256",
}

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
RECORD_JSON_REQUIRED_KEYS = {"id", "outcome", "tested_sha", "ref"}
_INCLUDE_SUBMODULE_CHANGES = "--ignore-submodules=none"
_CHANGED_PATH_OPTIONS = ("--name-only", "-z", "--no-renames", _INCLUDE_SUBMODULE_CHANGES)
_PRIMARY_BRANCHES = {"main", "master"}


class UsageError(Exception):
    """Raised for exit-2 CLI, malformed JSON, schema_version, Git, or mode errors."""


def _install_signal_handlers() -> None:
    def _handle(signum: int, _frame: Any) -> None:
        sys.exit(128 + signum)

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _emit(payload: dict[str, Any], exit_code: int) -> int:
    print(json.dumps(payload, indent=2))
    return exit_code


def _emit_invalid_plan(plan_rel: str, errors: list[str]) -> int:
    return _emit({"status": "invalid_plan", "plan": plan_rel, "errors": errors}, 1)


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


def _is_full_sha(value: Any) -> bool:
    return isinstance(value, str) and SHA_RE.fullmatch(value) is not None


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_normalized_posix_path(path: Any, *, allow_dot: bool = False) -> bool:
    if not isinstance(path, str) or not path:
        return False
    if allow_dot and path == ".":
        return True
    if "\\" in path or path.startswith("/") or path.endswith("/"):
        return False
    for seg in path.split("/"):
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


def _check_cycles_and_reachability(
    prereqs: dict[str, list[str]],
) -> tuple[list[str], dict[str, set[str]]]:
    errors: list[str] = []
    indegree = {n: 0 for n in prereqs}
    dependents: dict[str, list[str]] = {n: [] for n in prereqs}
    for node in prereqs:
        for pre in prereqs[node]:
            if pre in indegree:
                indegree[node] += 1
                dependents[pre].append(node)
    queue = deque(n for n in prereqs if indegree[n] == 0)
    topo: list[str] = []
    while queue:
        cur = queue.popleft()
        topo.append(cur)
        for nxt in dependents[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    if len(topo) != len(prereqs):
        cyclic = sorted(set(prereqs) - set(topo))
        errors.append(f"dependency cycle detected involving: {', '.join(cyclic)}")
        return errors, {}
    trans: dict[str, set[str]] = {}
    for node in topo:
        anc: set[str] = set()
        for pre in prereqs[node]:
            if pre in trans:
                anc.add(pre)
                anc.update(trans[pre])
        trans[node] = anc
    return errors, trans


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


def validate_plan_data(data: Any, *, plan_rel: str) -> list[str]:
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

    m_cycle_errs, m_trans = _check_cycles_and_reachability(milestone_prereqs)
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

    t_cycle_errs, t_trans = _check_cycles_and_reachability(task_prereqs)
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

    def read_paths(paths: Any, field: str) -> list[str]:
        if not isinstance(paths, list) or not paths:
            errors.append(f"{field} must be a non-empty list of paths")
            return []
        valid_paths: list[str] = []
        for path in paths:
            if _is_normalized_posix_path(path, allow_dot=False):
                valid_paths.append(path)
            else:
                errors.append(f"{field}: invalid path {path!r}")
        return valid_paths

    def read_task(role: str, allowed_keys: set[str]) -> tuple[dict[str, Any] | None, str | None]:
        field = f"replacement.{role}"
        entry = rep.get(role)
        if not isinstance(entry, dict):
            errors.append(f"{field} must be an object")
            return None, None
        unknown = sorted(entry.keys() - allowed_keys)
        if unknown:
            errors.append(f"{field}: unknown keys: {', '.join(unknown)}")
        task_id = entry.get("task_id")
        if not isinstance(task_id, str) or task_id not in tasks_by_id:
            errors.append(f"{field}.task_id: unknown task {task_id!r}")
            return entry, None
        return entry, task_id

    valid_original = read_paths(rep.get("original"), "replacement.original")
    candidate, cand_tid = read_task("candidate", CANDIDATE_KEYS)
    cand_paths = read_paths(candidate.get("paths"), "replacement.candidate.paths") if candidate is not None else []
    _, comp_tid = read_task("comparison", COMPARISON_KEYS)
    promotion, prom_tid = read_task("promotion", PROMOTION_KEYS)
    approval_cid: str | None = None
    if promotion is not None:
        acid = promotion.get("approval_check_id")
        if acid is not None:
            if not isinstance(acid, str) or not ID_RE.match(acid):
                errors.append(f"replacement.promotion.approval_check_id: invalid id {acid!r}")
            else:
                approval_cid = acid

    named_ids = list(valid_probes)
    for x in (cand_tid, comp_tid, prom_tid):
        if x is not None:
            named_ids.append(x)
    if len(named_ids) != len(set(named_ids)):
        errors.append("replacement task IDs (probes, candidate, comparison, promotion) must be distinct")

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

    if cand_tid is not None:
        ctask = tasks_by_id[cand_tid]
        scopes = ctask.get("write_scope")
        outputs = ctask.get("outputs")
        c_scopes = [p for p in scopes if _is_valid_glob_pattern(p)] if isinstance(scopes, list) else []
        c_outputs = (
            {path for path in outputs if _is_normalized_posix_path(path)}
            if isinstance(outputs, list) else set()
        )
        for cpath in cand_paths:
            if not any(glob_match(pat, cpath) for pat in c_scopes):
                errors.append(
                    f"replacement.candidate.paths entry {cpath!r} is not matched by candidate task {cand_tid} write_scope"
                )
            if cpath not in c_outputs:
                errors.append(
                    f"replacement.candidate.paths entry {cpath!r} is missing from candidate task {cand_tid} outputs"
                )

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


# --- Git & OS Helpers ---


def _git(args: list[str], *, cwd: Path, check: bool = False) -> subprocess.CompletedProcess[bytes]:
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


def _resolve_main_repo_root(start_dir: Path) -> Path:
    proc = _git(["worktree", "list", "--porcelain", "-z"], cwd=start_dir)
    if proc.returncode != 0:
        raise UsageError("not inside a Git repository")
    tokens = proc.stdout.split(b"\0")
    first_wt: str | None = None
    in_first = False
    for tok in tokens:
        if not tok:
            if in_first:
                break
            continue
        text = tok.decode("utf-8", errors="replace")
        if text.startswith("worktree "):
            if first_wt is None:
                first_wt = text[len("worktree "):]
                in_first = True
            else:
                break
        elif in_first and text == "bare":
            raise UsageError("bare Git repositories are not supported")
    if first_wt is None:
        raise UsageError("failed to resolve main Git repository root")
    return Path(first_wt).resolve()


def _git_directory(root: Path, option: str) -> Path:
    proc = _git(["rev-parse", option], cwd=root, check=True)
    path = Path(proc.stdout.decode("utf-8", errors="replace").strip())
    return (root / path).resolve()


def _git_common_dir(repo_root: Path) -> Path:
    return _git_directory(repo_root, "--git-common-dir")


def _git_dir(worktree_root: Path) -> Path:
    return _git_directory(worktree_root, "--git-dir")


def _has_complete_history(repo: Path) -> bool:
    proc = _git(["rev-parse", "--is-shallow-repository"], cwd=repo)
    return proc.returncode == 0 and proc.stdout.strip() != b"true"


def _require_host_write(path: Path, purpose: str, *, remedy: str = "") -> None:
    directory = path
    try:
        while True:
            try:
                directory.stat()
                break
            except FileNotFoundError:
                if directory.parent == directory:
                    raise
                directory = directory.parent
        with tempfile.TemporaryFile(prefix=".execplan-probe-", dir=directory):
            pass
    except OSError as exc:
        raise UsageError(f"host write access required for {purpose} at {directory}: {exc.strerror}.{remedy}") from exc


def _require_git_reflog_write(path: Path, enabled: bool) -> None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        if enabled:
            _require_host_write(path.parent, "Git reflog")
        return
    except OSError as exc:
        raise UsageError(f"host write access required for Git reflog at {path}: {exc.strerror}") from exc
    # Git appends to existing reflogs even when automatic creation is disabled.
    if not stat.S_ISREG(mode):
        raise UsageError(f"Git reflog path must be a regular file: {path}")
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_APPEND))
    except OSError as exc:
        raise UsageError(f"host write access required for Git reflog at {path}: {exc.strerror}") from exc


@contextmanager
def _integration_lock(repo_root: Path) -> Iterator[None]:
    # Every plan integrates through the same main checkout and index.
    common = _git_common_dir(repo_root)
    _require_host_write(common, "shared Git metadata")
    lock_path = common / "execplan-integration.lock"
    if lock_path.is_symlink():
        raise UsageError(f"integration lock must not be a symlink: {lock_path}")
    try:
        lock = lock_path.open("a+b")
    except OSError as exc:
        raise UsageError(f"host write access required for shared Git metadata at {lock_path}: {exc.strerror}") from exc
    with lock as fh:
        if os.name == "nt":
            import msvcrt  # type: ignore

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield


def _normalize_plan_arg(raw_plan: str) -> str:
    p = raw_plan.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = p.rstrip("/")
    if not _is_normalized_posix_path(p, allow_dot=False):
        raise UsageError(f"invalid --plan repo-relative path: {raw_plan!r}")
    return p


def _git_head_sha(cwd: Path) -> str:
    proc = _git(["rev-parse", "--verify", "HEAD^{commit}"], cwd=cwd, check=True)
    return proc.stdout.decode("utf-8", errors="replace").strip()


def _git_current_branch(cwd: Path) -> str | None:
    proc = _git(["symbolic-ref", "--quiet", "HEAD"], cwd=cwd)
    if proc.returncode != 0 or not proc.stdout.startswith(b"refs/heads/"):
        return None
    return os.fsdecode(proc.stdout.removeprefix(b"refs/heads/").removesuffix(b"\n"))


def _git_show_text(cwd: Path, rev: str, rel_path: str) -> str | None:
    content = _git_show_bytes(cwd, f"{rev}:{rel_path}")
    return content.decode("utf-8", errors="replace") if content is not None else None


def _git_show_bytes(cwd: Path, spec: str) -> bytes | None:
    proc = _git(["show", spec], cwd=cwd)
    if proc.returncode != 0:
        return None
    return proc.stdout


def _git_object_type(cwd: Path, sha: str) -> bytes:
    return _git(["cat-file", "-t", sha], cwd=cwd).stdout.strip()


def _git_is_ancestor(cwd: Path, anc: str, desc: str) -> bool:
    proc = _git(["merge-base", "--is-ancestor", anc, desc], cwd=cwd)
    return proc.returncode == 0


def _git_ahead_count(cwd: Path, base: str, tip: str) -> int:
    proc = _git(["rev-list", "--count", f"{base}..{tip}"], cwd=cwd)
    return int(proc.stdout.decode().strip()) if proc.returncode == 0 else 0


def _git_is_clean(cwd: Path, *, include_untracked: bool = True) -> bool:
    args = [
        "--no-optional-locks", "status", "--porcelain", "-z", _INCLUDE_SUBMODULE_CHANGES,
        "--untracked-files=all" if include_untracked else "--untracked-files=no",
    ]
    proc = _git(args, cwd=cwd, check=True)
    return len(proc.stdout) == 0


def _git_has_merge_head(cwd: Path) -> bool:
    return (_git_dir(cwd) / "MERGE_HEAD").exists()


def _git_operation_in_progress(cwd: Path) -> str | None:
    git_dir = _git_dir(cwd)
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "BISECT_LOG"):
        if (git_dir / marker).exists():
            return marker
    for marker in ("rebase-apply", "rebase-merge", "sequencer"):
        if (git_dir / marker).exists():
            return marker
    return None


def _decode_git_paths(output: bytes) -> list[str]:
    return [os.fsdecode(path) for path in output.split(b"\0") if path]


def _git_paths(cwd: Path, *args: str) -> list[str]:
    return _decode_git_paths(_git(list(args), cwd=cwd, check=True).stdout)


def _git_diff_names(cwd: Path, rev_a: str, rev_b: str) -> list[str]:
    return _git_paths(cwd, "diff", *_CHANGED_PATH_OPTIONS, rev_a, rev_b)


def _git_path_exists_at_rev(cwd: Path, rev: str, rel_path: str) -> bool:
    proc = _git(["cat-file", "-e", f"{rev}:{rel_path}"], cwd=cwd)
    return proc.returncode == 0


def _missing_task_outputs(cwd: Path, rev: str, task: dict[str, Any]) -> list[str]:
    return [output for output in task["outputs"] if not _git_path_exists_at_rev(cwd, rev, output)]


def _git_config_get(cwd: Path, key: str) -> str | None:
    proc = _git(["config", "--get", key], cwd=cwd)
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", errors="replace").strip() or None


def _git_config_get_all(cwd: Path, key: str) -> tuple[list[str], str | None]:
    proc = _git(["config", "--local", "--null", "--get-all", key], cwd=cwd)
    if proc.returncode == 1:
        return [], None
    if proc.returncode != 0:
        return [], proc.stderr.decode("utf-8", errors="replace").strip() or "git config failed"
    values = os.fsdecode(proc.stdout).split("\0")
    if values and values[-1] == "":
        values.pop()
    return values, None


def _find_dec_anchors(plan_md: str) -> set[str]:
    anchors: set[str] = set()
    heading_re = re.compile(r"^\s{0,3}#{1,6}\s+(DEC-[0-9]{2,4})\b")
    list_re = re.compile(r"^\s*[-*+]\s+(DEC-[0-9]{2,4}):")
    for line in plan_md.splitlines():
        match = heading_re.match(line) or list_re.match(line)
        if match:
            anchors.add(match.group(1))
    return anchors


def _contract_blob_ids(repo: Path, rev: str, plan_rel: str, plan: dict[str, Any]) -> dict[str, str] | None:
    prefix = _plan_path_prefix(plan_rel)
    proc = _git(["--literal-pathspecs", "ls-tree", "-r", "-t", "-z", rev, "--",
                 prefix + "plan.json", prefix + "plan.md", prefix + "tasks"], cwd=repo)
    if proc.returncode:
        return None
    entries = _decode_tree_entries(proc.stdout)
    result = {}
    for name in ("plan.json", "plan.md"):
        path = prefix + name
        if path not in entries or entries[path][0] not in (b"100644", b"100755"):
            return None
        result[path] = entries[path][1]

    refs = {ref for task in plan["tasks"] for ref in task["decision_refs"]}
    if refs:
        text = _git_show_text(repo, rev, prefix + "plan.md")
        if text is None:
            return None
        if not refs <= _find_dec_anchors(text):
            return None

    # Resolve from tasks/ so even a temporary escape through '..' is invalid.
    root = prefix + "tasks/"
    briefs = {path[len(root):]: entry for path, entry in entries.items() if path.startswith(root)}
    aliases = _checkout_paths_by_alias(briefs)
    targets: dict[str, str] = {}
    for task in plan["tasks"]:
        brief = task.get("brief_file")
        if not brief:
            continue
        resolved, error, missing = _resolve_tree_symlink(
            repo, briefs, aliases, brief.removeprefix("tasks/"), targets, portable=True
        )
        if error or missing or resolved not in briefs or briefs[resolved][0] not in (b"100644", b"100755"):
            return None
        result[prefix + brief] = briefs[resolved][1]
    return result


def _milestone_ancestry(plan: dict[str, Any]) -> dict[str, set[str]]:
    """Validated milestones in topological order, with all upstream stages."""
    graph = {m["id"]: m["prerequisites"] for m in plan["milestones"]}
    return _check_cycles_and_reachability(graph)[1]


def _replacement_inputs(plan: dict[str, Any]) -> dict[str, Any]:
    replacement = plan.get("replacement")
    if not replacement:
        return {}
    inputs = {tid: ("probe", replacement["original"]) for tid in replacement["probes"]}
    for role in ("candidate", "comparison", "promotion"):
        policy = replacement[role]
        inputs[policy["task_id"]] = (role, policy, replacement["original"])
    approval = replacement["promotion"].get("approval_check_id")
    if approval:
        checks = [(m["id"], check) for m in plan["milestones"] for check in m["required_checks"]
                  if check["id"] == approval and check["runner"] == "manual"]
        tid = replacement["promotion"]["task_id"]
        inputs[tid] = (*inputs[tid], checks)
    return inputs


@lru_cache(maxsize=128)
def _revision_tasks(repo: Path, rev: str, plan_rel: str) -> dict[str, Any]:
    """Index immutable commits once per CLI invocation, even for shared prerequisites."""
    if not _is_full_sha(rev):
        return {}
    try:
        plan, errors = _load_plan_from_rev(repo, rev, plan_rel)
        blobs = None if errors else _contract_blob_ids(repo, rev, plan_rel, plan)
    except UsageError:
        return {}
    if not blobs:
        return {}
    prefix = _plan_path_prefix(plan_rel)
    tasks = {task["id"]: task for task in plan["tasks"]}
    members = {m["id"]: set() for m in plan["milestones"]}
    for tid, task in tasks.items():
        members[task["milestone"]].add(tid)
    dependencies = {tid: set(task["prerequisites"]) for tid, task in tasks.items()}
    stages = _milestone_ancestry(plan)
    for mid, ancestors in stages.items():
        for tid in members[mid]:
            for prerequisite in ancestors:
                dependencies[tid].update(members[prerequisite])

    # A dependent handback certifies the upstream contracts and receipts it
    # actually saw. Hash in topological order to avoid expanding shared paths.
    errors, ancestry = _check_cycles_and_reachability({k: sorted(v) for k, v in dependencies.items()})
    if errors:
        return {}
    proc = _git(["--literal-pathspecs", "ls-tree", "-r", "-z", rev, "--",
                 prefix + "receipts/tasks"], cwd=repo)
    if proc.returncode:
        return {}
    receipts = {path: oid.decode("ascii") for path, _, _, oid in _git_entry_records(proc.stdout)}
    replacement = _replacement_inputs(plan)
    fingerprints = {}
    for tid in ancestry:
        task = tasks[tid]
        inputs = {pre: (fingerprints[pre], receipts.get(_task_receipt_rel(plan_rel, pre)))
                  for pre in dependencies[tid]}
        fingerprints[tid] = _json_sha256([
            plan["slug"], task, blobs[prefix + "plan.md"],
            blobs.get(prefix + (task.get("brief_file") or "")), inputs, replacement.get(tid),
        ])
    return fingerprints


def _task_contract_matches(repo: Path, plan_rel: str, task_id: str, tested: str, head: str) -> bool:
    old = _revision_tasks(repo, tested, plan_rel).get(task_id)
    return old is not None and old == _revision_tasks(repo, head, plan_rel).get(task_id)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _json_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _contract_blob_ids_at_rev(
    repo: Path,
    rev: str,
    plan_rel: str,
    *,
    expected_slug: str,
) -> dict[str, str] | None:
    try:
        historical_plan, errors = _load_plan_from_rev(repo, rev, plan_rel)
    except (UsageError, OSError):
        return None
    if errors or historical_plan.get("slug") != expected_slug:
        return None
    return _contract_blob_ids(repo, rev, plan_rel, historical_plan)


def _verified_commit(repo: Path, sha: Any) -> bool:
    if not _is_full_sha(sha):
        return False
    proc = _git(["rev-parse", "--verify", f"{sha}^{{commit}}"], cwd=repo)
    return proc.returncode == 0 and proc.stdout.decode("ascii", errors="replace").strip() == sha


class _RangeKeys(NamedTuple):
    baseline: str
    fork: str
    proofs: str
    checkpoints: str

    def read_for_rebind(self, repo: Path) -> tuple[list[str], list[str], list[str], list[str]]:
        baselines, berr = _git_config_get_all(repo, self.baseline)
        forks, ferr = _git_config_get_all(repo, self.fork)
        proofs, perr = _git_config_get_all(repo, self.proofs)
        return baselines, forks, proofs, [e for e in (berr, ferr, perr) if e]


def _range_keys(branch: str, slug: str) -> _RangeKeys:
    return _RangeKeys(
        f"branch.{branch}.execplanBaseline-{slug}",
        f"branch.{branch}.execplanForkPoint",
        f"branch.{branch}.execplanRebind-{slug}",
        f"branch.{branch}.execplanRebindTip-{slug}",
    )


def _evidence_sha256(baselines: list[str], proofs: list[str]) -> str:
    return _json_sha256({"baselines": baselines, "proofs": proofs})


class _RebindHistory(NamedTuple):
    baseline: dict[str, Any]
    original: dict[str, str]
    proofs: list[dict[str, Any]]
    checkpoints: list[str]

    @property
    def latest(self) -> dict[str, Any] | None:
        return self.proofs[-1] if self.proofs else None

    @property
    def accepted(self) -> dict[str, str]:
        return self.latest["target_contract_blob_ids"] if self.latest else self.original

    @property
    def target(self) -> str:
        return self.latest["target_sha"] if self.latest else self.baseline["initial_sha"]

    def identity(self, fork: str) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "branch": self.baseline["branch"],
            "plan_path": self.baseline["plan_path"],
            "slug": self.baseline["slug"],
            "sequence": self.latest["sequence"] + 1 if self.latest else 1,
            "fork_sha": fork,
            "baseline_sha": self.baseline["initial_sha"],
            "baseline_record_sha256": _json_sha256(self.baseline),
            "original_contract_blob_ids": self.original,
        }

    def predecessor(self) -> dict[str, Any]:
        return {
            "previous_proof_sha256": self.latest["proof_sha256"] if self.latest else None,
            "previous_target_sha": self.target,
            "previous_contract_blob_ids": self.accepted,
            "previous_contract_sha256": _json_sha256(self.accepted),
        }

    def next_proof(self, fork: str, head: str, contract: dict[str, str]) -> dict[str, Any]:
        proof = {
            **self.identity(fork),
            **self.predecessor(),
            "target_sha": head,
            "target_contract_blob_ids": contract,
            "target_contract_sha256": _json_sha256(contract),
            "recorded_at": _utc_now(),
        }
        return {**proof, "proof_sha256": _json_sha256(proof)}


def _legacy_blob_ids(repo: Path, rev: str, contract: dict[str, str]) -> dict[str, str] | None:
    # Older baselines recorded the link blob. Only try those exact paths
    # after validating their resolved content at the original commit.
    result = {}
    for path in contract:
        proc = _git(["rev-parse", "--verify", f"{rev}:{path}"], cwd=repo)
        if proc.returncode:
            return None
        result[path] = proc.stdout.decode("ascii").strip()
    return result


def _verify_rebind_history(
    repo: Path,
    branch: str,
    plan_rel: str,
    plan: dict[str, Any],
    baseline_values: list[str],
    fork_values: list[str],
    rebind_values: list[str],
    *, allow_uncheckpointed: bool = False,
) -> tuple[_RebindHistory | None, list[str]]:
    if len(baseline_values) != 1:
        return None, ["original baseline configuration is missing or ambiguous"]
    try:
        baseline = _loads_strict_json(baseline_values[0], "execplan baseline")
    except UsageError as exc:
        return None, [str(exc)]
    required_baseline_keys = {"branch", "plan_path", "slug", "initial_sha", "blob_ids"}
    if not isinstance(baseline, dict) or not required_baseline_keys <= set(baseline):
        return None, ["original baseline record is malformed"]
    if (baseline.get("branch") != branch or baseline.get("plan_path") != plan_rel
            or baseline.get("slug") != plan.get("slug")
            or not _verified_commit(repo, baseline.get("initial_sha"))):
        return None, ["original baseline identity or commit is invalid"]
    baseline_sha = baseline["initial_sha"]
    baseline_contract = _contract_blob_ids_at_rev(
        repo, baseline_sha, plan_rel, expected_slug=baseline["slug"]
    )
    if (not baseline_contract or not isinstance(baseline["blob_ids"], dict)
            or (baseline["blob_ids"] != baseline_contract
                and baseline["blob_ids"] != _legacy_blob_ids(repo, baseline_sha, baseline_contract))):
        return None, ["original baseline contract evidence is not authentic"]
    if len(fork_values) != 1 or not _verified_commit(repo, fork_values[0]):
        return None, ["original fork configuration is missing, ambiguous, or unavailable"]
    fork_sha = fork_values[0]
    tips, error = _git_config_get_all(repo, _range_keys(branch, plan["slug"]).checkpoints)
    if error or (len(tips) != len(rebind_values) and (tips or not allow_uncheckpointed)):
        return None, ["rebind history length differs from its checkpoints"]
    if (rebind_values and not _git_is_ancestor(repo, fork_sha, baseline_sha)
            and not _git_is_ancestor(repo, baseline_sha, fork_sha)):
        return None, ["original fork and baseline have diverged histories"]

    history = _RebindHistory(baseline, baseline_contract, [], tips)
    for sequence, raw in enumerate(rebind_values, start=1):
        try:
            proof = _loads_strict_json(raw, f"execplan rebind proof {sequence}")
        except UsageError as exc:
            return None, [str(exc)]
        if (not isinstance(proof, dict) or set(proof) != REBIND_KEYS
                or raw != _canonical_json(proof)):
            return None, [f"rebind proof {sequence} is malformed or noncanonical"]
        unsigned = dict(proof)
        recorded_hash = unsigned.pop("proof_sha256")
        if not isinstance(recorded_hash, str) or not SHA256_RE.fullmatch(recorded_hash) or _json_sha256(unsigned) != recorded_hash:
            return None, [f"rebind proof {sequence} integrity hash is invalid"]
        # Python equates booleans and integers. Check types before equality.
        if (not _is_int(proof["schema_version"]) or not _is_int(proof["sequence"])
                or any(proof[key] != value for key, value in history.identity(fork_sha).items())):
            return None, [f"rebind proof {sequence} does not match the immutable baseline identity"]
        if any(proof[key] != value for key, value in history.predecessor().items()):
            return None, [f"rebind proof {sequence} does not continue the verified history"]
        target_sha = proof.get("target_sha")
        target_contract = proof.get("target_contract_blob_ids")
        if (not _verified_commit(repo, target_sha)
                or not _git_is_ancestor(repo, history.target, target_sha)
                or not _git_is_ancestor(repo, baseline_sha, target_sha)
                or not _git_is_ancestor(repo, fork_sha, target_sha)):
            return None, [f"rebind proof {sequence} target is unavailable or outside the original full range"]
        actual_contract = _contract_blob_ids_at_rev(
            repo, target_sha, plan_rel, expected_slug=plan["slug"]
        )
        if (actual_contract is None or target_contract != actual_contract
                or proof.get("target_contract_sha256") != _json_sha256(actual_contract)
                or target_contract == history.accepted):
            return None, [f"rebind proof {sequence} target contract or transition is invalid"]
        if not isinstance(proof.get("recorded_at"), str) or not proof["recorded_at"]:
            return None, [f"rebind proof {sequence} timestamp is invalid"]
        if tips and tips[sequence - 1] != recorded_hash:
            return None, [f"rebind proof {sequence} differs from its checkpoint"]
        history.proofs.append(proof)
    return history, []


def _review_range(repo: Path, branch: str | None, head: str, plan_rel: str,
                  plan: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "branch": branch, "head": head, "fork": None, "baseline": None,
        "relationship": "unknown", "extra_range": None,
        "changed_file_count": None, "contract_sha256": None, "rebind": None,
        "rebind_errors": [], "reason": "branch or range evidence is unavailable",
    }
    if not branch:
        return result
    current_contract = _contract_blob_ids(repo, head, plan_rel, plan)
    if current_contract is not None:
        result["contract_sha256"] = _json_sha256(current_contract)
    keys = _range_keys(branch, plan["slug"])
    forks, ferr = _git_config_get_all(repo, keys.fork)
    baselines, berr = _git_config_get_all(repo, keys.baseline)
    if ferr or berr:
        result["reason"] = ferr or berr
        return result
    fork = forks[0] if len(forks) == 1 and _is_full_sha(forks[0]) else None
    rebinds, rerr = _git_config_get_all(repo, keys.proofs)
    if rerr:
        result["reason"] = rerr
        return result
    result["evidence_sha256"] = _evidence_sha256(baselines, rebinds)
    history, history_errors = _verify_rebind_history(
        repo, branch, plan_rel, plan, baselines, forks, rebinds, allow_uncheckpointed=True
    )
    if history is None:
        result["rebind_errors"] = history_errors
        if rebinds:
            result.update({"fork": fork, "rebind_errors": history_errors,
                           "reason": "rebind history is corrupt, conflicting, or unauthenticated"})
        else:
            result.update({"fork": fork,
                           "reason": "fork or original baseline evidence is missing, conflicting, stale, or unavailable"})
        return result
    baseline = history.baseline["initial_sha"]
    latest = history.latest
    if latest is not None and not history.checkpoints:
        result.update(fork=fork, baseline=baseline,
                      rebind_errors=["rebind history length differs from its checkpoints"],
                      reason="Missing checkpoints may indicate tampering. Local hashes are unsigned.")
        if (current_contract and _has_complete_history(repo)
                and _git_is_ancestor(repo, history.target, head)):
            result["legacy_preview"] = {
                "range": f"{fork}..{head}",
                "baseline": history.baseline,
                "proofs": history.proofs,
            }
        return result
    if latest is not None:
        if not _git_is_ancestor(repo, latest["target_sha"], head):
            result.update({"fork": fork, "baseline": baseline,
                           "reason": "latest rebind target is not an ancestor of HEAD"})
            return result
        result["rebind"] = {
            "status": "verified",
            "sequence": latest["sequence"],
            "target_sha": latest["target_sha"],
            "proof_sha256": latest["proof_sha256"],
        }
    if current_contract is None or current_contract != history.accepted:
        result.update({"fork": fork, "baseline": baseline,
                       "reason": "current plan contract differs from the original baseline or latest verified rebind"})
        return result
    result.update({"fork": fork, "baseline": baseline, "reason": "range evidence verified"})
    if not _has_complete_history(repo):
        result.update({"relationship": "unknown", "reason": "shallow repository history"})
        return result
    if _git(["cat-file", "-e", f"{fork}^{{commit}}"], cwd=repo).returncode != 0:
        result.update({"relationship": "unknown", "reason": "fork commit object is unavailable"})
        return result
    if not _git_is_ancestor(repo, baseline, head):
        result.update({"relationship": "unknown", "reason": "baseline is no longer an ancestor of HEAD"})
    elif fork == baseline:
        result.update({"relationship": "equal", "extra_range": None, "changed_file_count": 0})
    elif _git_is_ancestor(repo, fork, baseline):
        result["relationship"] = "older_fork"
        result["extra_range"] = f"{fork}..{baseline}"
        result["changed_file_count"] = len(set(_git_diff_names(repo, fork, baseline)))
    elif _git_is_ancestor(repo, baseline, fork) and (
        _git_is_ancestor(repo, fork, head) or _git_is_ancestor(repo, head, fork)
    ):
        result["relationship"] = "newer_fork"
    else:
        result["relationship"] = "divergent"
        result["reason"] = "fork diverges from the baseline or HEAD"
    return result


def _git_config_set(cwd: Path, key: str, value: str, *, append: bool = False) -> None:
    options = ["--local", "--add"] if append else []
    _git(["config", *options, key, value], cwd=cwd, check=True)


def _atomic_write_json(path: Path, payload: dict[str, Any], *, root: Path) -> None:
    root_resolved = root.resolve()
    try:
        rel_parts = path.relative_to(root).parts
    except ValueError as exc:
        raise UsageError(f"refusing to write outside root {root}: {path}") from exc
    cur = root
    for part in rel_parts[:-1]:
        cur = cur / part
        if cur.is_symlink():
            raise UsageError(f"refusing to traverse symlink directory {cur}")
        if not cur.exists():
            cur.mkdir()
    if path.is_symlink():
        raise UsageError(f"refusing to overwrite symlink {path}")
    resolved_parent = path.parent.resolve()
    try:
        resolved_parent.relative_to(root_resolved)
    except ValueError as exc:
        raise UsageError(f"destination parent escapes root {root_resolved}: {resolved_parent}") from exc

    raw = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(resolved_parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, resolved_parent / path.name)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _write_private_log(work_root: Path, slug: str, stem: str, content: bytes) -> str:
    worktrees = _git(["worktree", "list", "--porcelain", "-z"], cwd=work_root, check=True)
    excluded = [
        Path(os.fsdecode(field[len(b"worktree "):])).resolve()
        for field in worktrees.stdout.split(b"\0")
        if field.startswith(b"worktree ")
    ]
    excluded.append(_git_common_dir(work_root))
    candidates = [os.environ.get(name) for name in ("TMPDIR", "TEMP", "TMP")]
    if os.name == "nt":
        system_root = os.environ.get("SystemRoot")
        if system_root:
            candidates.append(str(Path(system_root) / "Temp"))
    else:
        candidates.extend(("/tmp", "/var/tmp", "/usr/tmp"))
    for candidate in candidates:
        if not candidate:
            continue
        try:
            parent = Path(candidate).resolve(strict=True)
            if any(parent.is_relative_to(root) for root in excluded):
                continue
            log_root = Path(tempfile.mkdtemp(prefix=f"execplan-logs-{slug}-", dir=parent))
            break
        except (OSError, RuntimeError):
            continue
    else:
        raise UsageError("no writable temporary directory outside the repository and its worktrees")
    fd, filename = tempfile.mkstemp(prefix=f"{stem}-", suffix=".log", dir=log_root)
    with os.fdopen(fd, "wb") as log:
        log.write(content)
    return filename


class _WindowsCheckJob:
    """Keep the check tree in an unnamed, non-inherited Windows Job Object."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD), ("minimum_working_set", ctypes.c_size_t),
                ("maximum_working_set", ctypes.c_size_t), ("process_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD),
            ]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("basic", BasicLimits), ("io_counters", ctypes.c_uint64 * 6),
                ("process_memory_limit", ctypes.c_size_t), ("job_memory_limit", ctypes.c_size_t),
                ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
            ]

        api = ctypes.WinDLL("kernel32.dll", use_last_error=True)
        handle, uint, ptr = wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p
        for name, result, arguments in (
            ("CreateJobObjectW", handle, [ptr, wintypes.LPCWSTR]),
            ("SetInformationJobObject", wintypes.BOOL, [handle, ctypes.c_int, ptr, uint]),
            ("OpenProcess", handle, [uint, wintypes.BOOL, uint]),
            ("AssignProcessToJobObject", wintypes.BOOL, [handle, handle]),
            ("CloseHandle", wintypes.BOOL, [handle]),
        ):
            function = getattr(api, name)
            function.restype = result
            function.argtypes = arguments
        self._api = api
        self._error = ctypes.WinError
        self._handle = api.CreateJobObjectW(None, None)
        if not self._handle:
            raise self._error()
        limits = ExtendedLimits()
        limits.basic.flags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        extended_limit_information = 9  # JobObjectExtendedLimitInformation
        if not api.SetInformationJobObject(
            self._handle, extended_limit_information, ctypes.byref(limits), ctypes.sizeof(limits),
        ):
            error = self._error()
            self.close()
            raise error

    def assign(self, pid: int) -> None:
        process = self._api.OpenProcess(0x0101, False, pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if not process:
            raise self._error()
        try:
            if not self._api.AssignProcessToJobObject(self._handle, process):
                raise self._error()
        finally:
            self._api.CloseHandle(process)

    def close(self) -> None:
        if self._handle:
            if not self._api.CloseHandle(self._handle):
                raise self._error()
            self._handle = None


_WINDOWS_CHECK_WRAPPER = """
import subprocess
import sys

if sys.stdin.buffer.read(1) != b"1":
    sys.exit(125)
try:
    sys.exit(subprocess.call(sys.argv[2:], cwd=sys.argv[1], stdin=subprocess.DEVNULL))
except OSError as exc:
    print(f"Could not start check: {exc}", file=sys.stderr)
    sys.exit(127)
"""


def _start_windows_check(cmd: list[str], cwd: Path, job: _WindowsCheckJob) -> subprocess.Popen[bytes]:
    # Hold the wrapper at its private pipe until it joins the job. Inherit the
    # launcher's cwd so Windows searches for executables as it would directly.
    proc = subprocess.Popen(
        [sys.executable, "-I", "-S", "-c", _WINDOWS_CHECK_WRAPPER, str(cwd), *cmd],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    assert proc.stdin is not None
    try:
        job.assign(proc.pid)
    except BaseException:
        try:
            proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
        raise
    return proc


def _finish_timed_out_check(
    proc: subprocess.Popen[bytes], job: _WindowsCheckJob | None,
) -> bytes:
    if job is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        else:
            # Keep the leader unreaped during the grace period. A descendant
            # can outlive the leader without keeping its output pipes open.
            sleep(2)
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    else:
        try:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        except OSError:
            pass
        try:
            output, _ = proc.communicate(timeout=2)
            return output
        except subprocess.TimeoutExpired:
            job.close()
    try:
        output, _ = proc.communicate(timeout=2)
    except subprocess.TimeoutExpired as exc:
        output = (exc.output or b"") + b"\nTimed-out check did not close its output pipes.\n"
    return output


def _run_local_check(
    chk: dict[str, Any],
    *,
    work_root: Path,
    slug: str,
    owner_id: str,
    expected_head: str | None = None,
) -> dict[str, Any]:
    cwd_rel = chk.get("cwd", ".")
    timeout = chk.get("timeout_seconds", 300)
    cmd = chk["cmd"]

    timed_out = False
    start_error = None
    job = None
    try:
        run_cwd = (work_root / cwd_rel).resolve(strict=True)
        if not run_cwd.is_relative_to(work_root.resolve(strict=True)):
            raise ValueError(f"check cwd {cwd_rel!r} resolves outside its worktree")
        if os.name == "nt":
            job = _WindowsCheckJob()
            proc = _start_windows_check(cmd, run_cwd, job)
        else:
            proc = subprocess.Popen(
                cmd,
                cwd=str(run_cwd),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        try:
            # Supplying the token here releases the Windows wrapper only after
            # job assignment has completed.
            out_bytes, _ = proc.communicate(input=b"1" if job is not None else None, timeout=timeout)
            exit_code = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            out_bytes = _finish_timed_out_check(proc, job)
            exit_code = 124
    except (OSError, RuntimeError, ValueError) as exc:
        start_error = f"Could not start check: {exc}" if not timed_out else f"Timed-out check cleanup failed: {exc}"
        out_bytes = start_error.encode("utf-8", errors="replace")
        exit_code = 124 if timed_out else 127
    finally:
        if job is not None:
            job.close()

    passed = (not timed_out) and exit_code == 0
    checkout_changed = passed and expected_head is not None and (
        _git_head_sha(work_root) != expected_head or not _git_is_clean(work_root)
    )
    if checkout_changed:
        out_bytes += b"\nCheck changed the checkout; restore a clean tested tree before retrying.\n"
    text = out_bytes.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if passed and not checkout_changed:
        summary = next((line.strip()[:200] for line in reversed(lines) if line.strip()), "check passed")
        return {
            "id": chk["id"],
            "runner": "local",
            "cmd": cmd,
            "exit_code": 0,
            "timed_out": False,
            "outcome": "pass",
            "summary": summary,
            "log_path": None,
        }

    log_path = _write_private_log(work_root, slug, f"{owner_id}-{chk['id']}", out_bytes)
    tail = "\n".join(lines[-40:])
    if checkout_changed:
        summary = lines[-1]
    elif timed_out:
        summary = f"timed out after {timeout}s"
    else:
        summary = start_error or f"failed with exit code {exit_code}"
    return {
        "id": chk["id"],
        "runner": "local",
        "cmd": cmd,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "outcome": "fail",
        "summary": summary,
        "log_path": log_path,
        "tail": tail,
    }


def _load_plan_from_rev(repo_root: Path, rev: str, plan_rel: str) -> tuple[dict[str, Any], list[str]]:
    raw = _git_show_text(repo_root, rev, f"{plan_rel}/plan.json")
    if raw is None:
        raise UsageError(f"{plan_rel}/plan.json not found at {rev}")
    data = _loads_strict_json(raw, f"{rev}:{plan_rel}/plan.json")
    errors = validate_plan_data(data, plan_rel=plan_rel)
    return data, errors


def _load_integration_plan(plan_arg: str) -> tuple[Path, str, str, dict[str, Any], list[str]]:
    repo_root = _resolve_main_repo_root(Path.cwd())
    plan_rel = _normalize_plan_arg(plan_arg)
    head_sha = _git_head_sha(repo_root)
    plan, errors = _load_plan_from_rev(repo_root, head_sha, plan_rel)
    return repo_root, plan_rel, head_sha, plan, errors


def _plan_changed(repo_root: Path, plan_rel: str, before: str, after: str) -> bool:
    path = f"{plan_rel}/plan.json"
    return before != after and _git_show_bytes(repo_root, f"{before}:{path}") != _git_show_bytes(
        repo_root, f"{after}:{path}"
    )


def _head_with_unchanged_plan(repo_root: Path, plan_rel: str, before: str) -> str | None:
    current = _git_head_sha(repo_root)
    return None if _plan_changed(repo_root, plan_rel, before, current) else current


def _find_by_id(rows: list[dict[str, Any]], item_id: str) -> dict[str, Any] | None:
    return next((row for row in rows if row["id"] == item_id), None)


def _task_receipt_rel(plan_rel: str, task_id: str) -> str:
    return f"{plan_rel}/receipts/tasks/{task_id}.json"


def _milestone_receipt_rel(plan_rel: str, milestone_id: str) -> str:
    return f"{plan_rel}/receipts/milestones/{milestone_id}.json"


_WORKER_BRANCH_PREFIX = "execplan/tasks/"


def _worker_branch_prefix(slug: str) -> str:
    return f"{_WORKER_BRANCH_PREFIX}{slug}/"


def _worker_branch_name(slug: str, task_id: str) -> str:
    return _worker_branch_prefix(slug) + task_id


def _worktree_root_key(slug: str) -> str:
    return f"execplan.{slug}.worktreeRoot"


def _published_worktree_root_key(slug: str) -> str:
    return f"execplan.{slug}.publishedWorktreeRoot"


def _worker_root_records(repo: Path, slug: str) -> tuple[list[str], list[str], str | None]:
    # Git normalizes the section and variable, preserving the subsection case.
    prefix = f"execplan.{slug}."
    roots: list[str] = []
    published: list[str] = []
    values_by_key = {f"{prefix}worktreeroot": roots, f"{prefix}publishedworktreeroot": published}
    names = "|".join(key.replace(".", "[.]") for key in values_by_key)
    proc = _git(["config", "--local", "--null", "--get-regexp", f"^({names})$"], cwd=repo)
    if proc.returncode == 1:
        return roots, published, None
    if proc.returncode != 0:
        error = proc.stderr.decode("utf-8", errors="replace").strip() or "git config failed"
        return roots, published, error
    # --null ends each result with NUL and uses the first LF to separate key from value.
    for record in os.fsdecode(proc.stdout).split("\0"):
        key, _, value = record.partition("\n")
        if key in values_by_key:
            values_by_key[key].append(value)
    return roots, published, None


def _worker_root_conflict(slug: str, requested: Path, records: list[str]) -> UsageError:
    return UsageError(
        f"Requested worker root {requested} conflicts with recorded worker roots {records!r}. "
        f"Inspect git config --local --get-all {_worktree_root_key(slug)} and refresh frontier. "
        "If frontier verifies execution already started, resume without --start-execution and without "
        "the root override only if the recorded location is authorized. "
        "Otherwise reconcile with the other writer before retrying."
    )


class _WorkerRegistration(NamedTuple):
    path: Path
    branch: str
    task_id: str


class _WorkerPathAccessError(UsageError):
    def __init__(self, path: Path, error: PermissionError) -> None:
        super().__init__(f"host write access required for worker worktree at {error.filename or path}: {error.strerror}.")


def _plan_worktree_registrations(repo: Path, slug: str) -> Iterator[_WorkerRegistration]:
    prefix = _worker_branch_prefix(slug)
    for path, branch in _registered_worktree_branches(repo).items():
        if branch.startswith(prefix):
            task_id = branch[len(prefix):]
            if ID_RE.fullmatch(task_id):
                yield _WorkerRegistration(path, branch, task_id)


def _configured_worktree_root(
    repo: Path, slug: str, registrations: list[_WorkerRegistration] | None = None,
) -> Path | None:
    key = _worktree_root_key(slug)
    published_key = _published_worktree_root_key(slug)
    values, published, error = _worker_root_records(repo, slug)
    try:
        if error or len(published) > 1:
            raise UsageError(error or "multiple published worker worktree roots are recorded")
        roots = list(dict.fromkeys(Path(value) for value in values))
        if registrations is None:
            registrations = list(_plan_worktree_registrations(repo, slug))
        alternate_registrations = [
            registration for registration in registrations
            if registration.path != _worker_path_candidates(repo, slug, registration.task_id, None)[0]
        ]
        published_root = Path(published[0]) if published else None
        if published_root is not None:
            if published_root not in roots:
                reason = f"published worker root {published_root} is absent from the configured root records {values!r}"
                if alternate_registrations and len(roots) <= 1:
                    registration = alternate_registrations[0]
                    configured = roots[0] if roots else None
                    expected = _worker_path_candidates(repo, slug, registration.task_id, configured)[-1]
                    reason += f". Registered worker checkout is at {registration.path}, expected {expected} for the configured root"
                raise UsageError(reason)
            root = published_root
        elif len(roots) > 1:
            proven = {
                candidate for candidate in roots
                if alternate_registrations and all(
                    registration.path == _alternate_worker_path(repo, slug, registration.task_id, candidate)
                    and _resolve_worker_location(registration.path) == registration.path
                    and _owns_worker_worktree(repo, registration.path, registration.branch)
                    for registration in alternate_registrations
                )
            }
            if len(proven) != 1:
                raise UsageError("multiple local worker worktree roots are recorded without unique checkout evidence")
            root = proven.pop()
        else:
            root = roots[0] if roots else None
        for registration in alternate_registrations:
            expected = _worker_path_candidates(repo, slug, registration.task_id, root)[-1]
            if registration.path != expected:
                raise UsageError(f"registered worker checkout is at {registration.path}, expected {expected} for the configured root")
        return _validated_worktree_root(repo, root) if root is not None else None
    except UsageError as exc:
        raise UsageError(
            f"{exc}. Inspect the records with git config --local --get-all {key} "
            f"and git config --local --get-all {published_key}. "
            "Verify the registered checkout location, restore the confirmed root record, then retry frontier."
        ) from exc


def _resolve_worker_location(path: Path) -> Path:
    try:
        return path.resolve()
    except PermissionError as exc:
        raise _WorkerPathAccessError(path, exc) from exc
    except (RuntimeError, OSError) as exc:
        raise UsageError(f"Could not resolve worker location {path}. To continue, choose a canonical path without symlinks.") from exc


def _path_at_or_below(path: Path, directory: Path) -> bool:
    if path.is_relative_to(directory):
        return True
    # Compare existing ancestors to catch aliases on case-insensitive filesystems.
    for ancestor in (path, *path.parents):
        try:
            if ancestor.samefile(directory):
                return True
        except (FileNotFoundError, NotADirectoryError):
            continue
        except PermissionError as exc:
            raise _WorkerPathAccessError(ancestor, exc) from exc
        except OSError as exc:
            raise UsageError(f"could not verify worktree path identity at {ancestor}: {exc.strerror}") from exc
    return False


def _validated_worktree_root(repo: Path, root: Path) -> Path:
    if not root.is_absolute() or ".." in root.parts or _resolve_worker_location(root) != root or root == root.parent:
        raise UsageError(f"worktree root must be an absolute, canonical path without symlinks: {root}")
    common = _git_common_dir(repo)
    if _path_at_or_below(root, common) or _path_at_or_below(root, repo):
        raise UsageError(f"worktree root must be outside the repository and shared Git metadata: {root}")
    return root


def _alternate_worker_path(repo: Path, slug: str, task_id: str, root: Path) -> Path:
    # Use separate desktop-style worktree slots even for clones with identical names.
    identity = hashlib.sha256(os.fsencode(_git_common_dir(repo))).hexdigest()[:20]
    name = hashlib.sha256(f"{slug}/{task_id}".encode()).hexdigest()[:20]
    return root / f"execplan-{identity}-{name}" / repo.name


def _legacy_worker_root(repo: Path) -> Path:
    return repo.with_name(f"{repo.name}.worktrees")


def _worker_path_candidates(repo: Path, slug: str, task_id: str, root: Path | None) -> tuple[Path, ...]:
    legacy = _legacy_worker_root(repo) / slug / task_id
    return (legacy,) if root is None else (legacy, _alternate_worker_path(repo, slug, task_id, root))


def _worker_worktree_path(
    repo: Path, slug: str, task_id: str, *, root: Path | None,
) -> Path:
    candidates = _worker_path_candidates(repo, slug, task_id, root)
    legacy, current = candidates[0], candidates[-1]
    branch = _worker_branch_name(slug, task_id)
    registrations = _registered_worktrees(repo)
    legacy_registered = registrations.get(legacy) == branch
    if legacy_registered and _resolve_worker_location(legacy) != legacy:
        raise UsageError(f"worktree path must not traverse a symlink: {legacy}")
    path = legacy if legacy_registered and legacy.is_dir() else current
    if _resolve_worker_location(path) != path:
        raise UsageError(f"worktree path must not traverse a symlink: {path}")
    for other in registrations:
        if other != path and (_path_at_or_below(path, other) or _path_at_or_below(other, path)):
            raise UsageError(f"worker worktree path overlaps a registered worktree: {other}")
    common = _git_common_dir(repo)
    if _path_at_or_below(path, common) or _path_at_or_below(common, path):
        raise UsageError(f"worker worktree path overlaps shared Git metadata: {common}")
    return path


def _registered_worktrees(repo_root: Path) -> dict[Path, str | None]:
    proc = _git(["worktree", "list", "--porcelain", "-z"], cwd=repo_root, check=True)
    entries = {}
    for record in proc.stdout.split(b"\0\0"):
        fields = dict(field.split(" ", 1) for field in os.fsdecode(record).split("\0") if " " in field)
        if "worktree" in fields:
            ref = fields.get("branch", "")
            entries[Path(fields["worktree"])] = ref.removeprefix("refs/heads/") if ref.startswith("refs/heads/") else None
    return entries


def _registered_worktree_branches(repo_root: Path) -> dict[Path, str]:
    return {path: branch for path, branch in _registered_worktrees(repo_root).items() if branch is not None}


def _owns_worker_worktree(repo_root: Path, path: Path, branch: str) -> bool:
    if _registered_worktree_branches(repo_root).get(path) != branch:
        return False
    try:
        return _git_common_dir(path) == _git_common_dir(repo_root) and _git_current_branch(path) == branch
    except UsageError:
        return False


def _is_code_tree_equivalent(
    main_repo_root: Path,
    plan_rel: str,
    plan: dict[str, Any],
    sha_a: str,
    sha_b: str,
) -> bool:
    if sha_a == sha_b:
        return True
    proc = _git(["diff", *_CHANGED_PATH_OPTIONS, sha_a, sha_b], cwd=main_repo_root)
    if proc.returncode != 0:
        return False
    changed = _decode_git_paths(proc.stdout)
    allowed: set[str] = {f"{plan_rel}/accomplishment-report.md"}
    for t in plan["tasks"]:
        allowed.add(_task_receipt_rel(plan_rel, t["id"]))
    for m in plan["milestones"]:
        allowed.add(_milestone_receipt_rel(plan_rel, m["id"]))
    return all(path in allowed for path in changed)


def _is_passing_local_check(check: dict[str, Any]) -> bool:
    return (
        check.get("outcome") == "pass"
        and check.get("runner") == "local"
        and _is_int(check.get("exit_code"))
        and check["exit_code"] == 0
        and check.get("timed_out") is False
        and isinstance(check.get("summary"), str)
        and "log_path" in check
        and check["log_path"] is None
    )


def _index_receipt_checks(checks: list[Any], errors: list[str]) -> dict[str, dict[str, Any]]:
    by_id = {}
    for check in checks:
        if not isinstance(check, dict) or not isinstance(check.get("id"), str):
            errors.append("receipt checks must be objects with string IDs")
            continue
        cid = check["id"]
        if cid in by_id:
            errors.append(f"receipt duplicate check {cid!r}")
        by_id[cid] = check
    return by_id


def _validate_task_receipt_against_plan(
    rec: Any,
    task: dict[str, Any],
    *,
    require_committed_sha: bool = True,
) -> list[str]:
    errs: list[str] = []
    if not isinstance(rec, dict):
        return ["task receipt must be a JSON object"]
    if rec.get("schema_version") != 1:
        errs.append("task receipt schema_version must be 1")
    if rec.get("kind") != "task":
        errs.append("task receipt kind must be 'task'")
    if rec.get("task_id") != task["id"]:
        errs.append(f"task receipt task_id mismatch: expected {task['id']!r}")
    if rec.get("outcome") != "pass":
        errs.append(f"task receipt outcome is {rec.get('outcome')!r}, expected 'pass'")
    if rec.get("outputs") != task["outputs"]:
        errs.append("task receipt outputs do not match plan.json")
    base_sha = rec.get("base_sha")
    if not isinstance(base_sha, str) or not SHA_RE.match(base_sha):
        errs.append("task receipt base_sha must be a 40-char SHA")
    tested_sha = rec.get("tested_sha")
    if require_committed_sha:
        if not isinstance(tested_sha, str) or not SHA_RE.match(tested_sha):
            errs.append("task receipt tested_sha must be a 40-char SHA")
        if rec.get("dirty") is not False:
            errs.append("task receipt dirty must be false")

    rec_checks = rec.get("checks")
    if not isinstance(rec_checks, list):
        errs.append("task receipt checks must be a list")
        return errs
    by_id = _index_receipt_checks(rec_checks, errs)
    for decl in task["required_checks"]:
        cid = decl["id"]
        rc = by_id.get(cid)
        if rc is None:
            errs.append(f"task receipt missing required check {cid!r}")
        elif not _is_passing_local_check(rc):
            errs.append(f"task receipt check {cid!r} is not a valid passing local check")
        elif rc.get("cmd") != decl["cmd"]:
            errs.append(f"task receipt check {cid!r} cmd does not match plan.json")
    return errs


class _MissingReceipt(Exception):
    pass


def _read_receipt(repo: Path, rev: str, path: str) -> Any:
    raw = _git_show_text(repo, rev, path)
    if raw is None:
        raise _MissingReceipt(path)
    return _loads_strict_json(raw, f"{rev}:{path}")


def _load_merged_task_receipt(
    main_repo_root: Path,
    rev: str,
    plan_rel: str,
    task: dict[str, Any],
    *, stale_tasks: set[str] | None = None,
) -> tuple[dict[str, Any] | None, list[str]]:
    rel = _task_receipt_rel(plan_rel, task["id"])
    try:
        rec = _read_receipt(main_repo_root, rev, rel)
    except _MissingReceipt:
        return None, [f"missing merged receipt for task {task['id']}"]
    except UsageError as exc:
        return None, [str(exc)]
    errs = _validate_task_receipt_against_plan(rec, task, require_committed_sha=True)
    if (isinstance(rec, dict) and _is_full_sha(rec.get("tested_sha"))
            and not _task_contract_matches(main_repo_root, plan_rel, task["id"], rec["tested_sha"], rev)):
        if stale_tasks is not None:
            stale_tasks.add(task["id"])
        errs.append("task contract changed since handback")
    if errs:
        return None, errs
    missing_outputs = _missing_task_outputs(main_repo_root, rec["tested_sha"], task)
    if missing_outputs:
        return None, [f"task receipt tested revision is missing outputs: {missing_outputs!r}"]
    return rec, []


def _allows_pre_promotion_record(
    plan: dict[str, Any], milestone: dict[str, Any], missing_tasks: list[str], external_ids: set[str]
) -> bool:
    replacement = plan.get("replacement")
    if not replacement or not missing_tasks:
        return False
    promotion = replacement["promotion"]
    promotion_task = next(task for task in plan["tasks"] if task["id"] == promotion["task_id"])
    if promotion_task["milestone"] != milestone["id"]:
        return False
    manual_ids = {check["id"] for check in milestone["required_checks"] if check["runner"] == "manual"}
    if promotion.get("approval_check_id") not in external_ids or not external_ids <= manual_ids:
        return False
    _, ancestry = _check_cycles_and_reachability({t["id"]: t["prerequisites"] for t in plan["tasks"]})
    return all(tid == promotion_task["id"] or promotion_task["id"] in ancestry[tid] for tid in missing_tasks)


def _milestone_check_ids(milestone: dict[str, Any], by_id: dict[str, dict[str, Any]],
                         outcomes: tuple[str, ...]) -> list[str]:
    return [check["id"] for check in milestone["required_checks"]
            if by_id.get(check["id"], {}).get("outcome") in outcomes]


def _load_milestone_receipt(
    main_repo_root: Path,
    rev: str,
    plan_rel: str,
    plan: dict[str, Any],
    milestone: dict[str, Any],
    *,
    require_complete_tasks: bool = True,
) -> tuple[dict[str, Any] | None, list[str]]:
    mid = milestone["id"]
    rel = _milestone_receipt_rel(plan_rel, mid)
    try:
        rec = _read_receipt(main_repo_root, rev, rel)
    except _MissingReceipt:
        return None, [f"missing milestone receipt for {mid}"]
    except UsageError as exc:
        return None, [str(exc)]
    errs: list[str] = []
    if not isinstance(rec, dict):
        return None, ["milestone receipt must be a JSON object"]
    version = rec.get("schema_version")
    if not _is_int(version) or version != 1 or rec.get("kind") != "milestone" or rec.get("milestone_id") != mid:
        errs.append(f"milestone receipt header mismatch for {mid}")
    if not _is_nonempty_str(rec.get("recorded_at")):
        errs.append(f"milestone {mid} receipt missing recorded_at")
    tested_sha = rec.get("tested_sha")
    valid_sha = _is_full_sha(tested_sha)
    if not valid_sha or _git_object_type(main_repo_root, tested_sha) != b"commit":
        errs.append(f"milestone {mid} receipt tested_sha must identify a commit")

    member_tasks = {t["id"]: t for t in plan["tasks"] if t["milestone"] == mid}
    tr = rec.get("task_receipts")
    if not isinstance(tr, dict):
        errs.append(f"milestone {mid} receipt task_receipts must be an object")
        tr = {}
    if require_complete_tasks:
        for tid in sorted(member_tasks.keys() - tr.keys()):
            errs.append(f"milestone {mid} receipt missing valid task_receipts entry for {tid}")
    for tid, sha in tr.items():
        if tid not in member_tasks or not _is_full_sha(sha):
            errs.append(f"milestone {mid} receipt has invalid task_receipts entry for {tid}")
            continue
        trec, terrs = _load_merged_task_receipt(main_repo_root, rev, plan_rel, member_tasks[tid])
        if trec is None:
            errs.append(f"milestone {mid}: current task receipt invalid for {tid}: {terrs[0]}")
        elif trec["tested_sha"] != sha:
            errs.append(f"milestone {mid}: task {tid} receipt SHA changed since milestone verification")

    rec_checks = rec.get("checks")
    if not isinstance(rec_checks, list):
        return None, [*errs, f"milestone {mid} receipt checks must be a list"]
    by_id = _index_receipt_checks(rec_checks, errs)
    declared_ids = {check["id"] for check in milestone["required_checks"]}
    for cid in sorted(by_id.keys() - declared_ids):
        errs.append(f"milestone {mid} receipt has undeclared check {cid!r}")
    for decl in milestone["required_checks"]:
        cid = decl["id"]
        rc = by_id.get(cid)
        if rc is None:
            errs.append(f"milestone {mid} receipt missing check {cid!r}")
            continue
        outcome = rc.get("outcome")
        if rc.get("runner") != decl["runner"]:
            errs.append(f"milestone {mid} receipt check {cid!r} runner mismatch")
        if outcome not in ("pass", "fail", "failed", "pending"):
            errs.append(f"milestone {mid} receipt check {cid!r} has invalid outcome")
        if decl["runner"] == "local":
            exit_code = rc.get("exit_code")
            timed_out = rc.get("timed_out")
            summary = rc.get("summary")
            if rc.get("cmd") != decl["cmd"] or not isinstance(timed_out, bool):
                errs.append(f"milestone {mid} receipt check {cid!r} has incomplete local evidence")
            elif outcome == "pending":
                if exit_code is not None or timed_out or summary is not None:
                    errs.append(f"milestone {mid} pending local check {cid!r} contains recorded evidence")
            elif not _is_int(exit_code) or not isinstance(summary, str):
                errs.append(f"milestone {mid} receipt check {cid!r} has incomplete completed local evidence")
            elif outcome == "pass" and not _is_passing_local_check(rc):
                errs.append(f"milestone {mid} receipt check {cid!r} is not a valid passing local check")
            elif outcome in ("fail", "failed") and exit_code == 0 and not timed_out:
                errs.append(f"milestone {mid} check {cid!r}: local check failure contradicts exit evidence")
        elif outcome == "pending":
            if any(rc.get(key) is not None for key in ("tested_sha", "ref", "summary")):
                errs.append(f"milestone {mid} pending check {cid!r} contains recorded evidence")
        else:
            external_sha = rc.get("tested_sha")
            if (not _is_full_sha(external_sha) or not valid_sha
                    or not _is_nonempty_str(rc.get("ref"))
                    or (rc.get("summary") is not None and not isinstance(rc["summary"], str))
                    or _git_object_type(main_repo_root, external_sha) != b"commit"
                    or not _is_code_tree_equivalent(main_repo_root, plan_rel, plan, external_sha, tested_sha)):
                errs.append(f"milestone {mid} receipt check {cid!r} has invalid external evidence")

    failed = _milestone_check_ids(milestone, by_id, ("fail", "failed"))
    pending = _milestone_check_ids(milestone, by_id, ("pending",))
    for key, expected in (("failed_checks", failed), ("pending_checks", pending)):
        actual = rec.get(key)
        if (not isinstance(actual, list) or not all(isinstance(cid, str) for cid in actual)
                or len(actual) != len(expected) or set(actual) != set(expected)):
            errs.append(f"milestone {mid} receipt {key} disagrees with check outcomes")
    status = "met" if not failed and not pending and tr.keys() == member_tasks.keys() else "open"
    if rec.get("status") != status:
        errs.append(f"milestone {mid} receipt status disagrees with check outcomes")

    return (None, errs) if errs else ({**rec, "failed_checks": failed, "pending_checks": pending}, [])


def _check_task_readiness(
    main_repo_root: Path,
    head_sha: str,
    plan_rel: str,
    plan: dict[str, Any],
    task_id: str,
) -> list[str]:
    tasks_by_id = {t["id"]: t for t in plan["tasks"]}
    miles_by_id = {m["id"]: m for m in plan["milestones"]}
    if task_id not in tasks_by_id:
        return [f"unknown task {task_id!r}"]
    task = tasks_by_id[task_id]
    blockers: list[str] = []

    # 1. Task prerequisites must have valid merged receipts on HEAD
    for pre_tid in task["prerequisites"]:
        rec, errs = _load_merged_task_receipt(main_repo_root, head_sha, plan_rel, tasks_by_id[pre_tid])
        if rec is None:
            blockers.append(f"prerequisite task {pre_tid} not merged/valid: {errs[0]}")

    # 2. Milestone prerequisites must be met on HEAD
    mile = miles_by_id[task["milestone"]]
    waiting_on = _unmet_milestone_prerequisite(main_repo_root, head_sha, plan_rel, plan, mile)
    if waiting_on is not None:
        blockers.append(f"prerequisite milestone {waiting_on} is not met")

    # 3. Replacement promotion manual approval check (scoped to promotion milestone + prereqs, revision-bound)
    rep = plan.get("replacement")
    if isinstance(rep, dict):
        prom = rep.get("promotion", {})
        if prom.get("task_id") == task_id and prom.get("approval_check_id"):
            acid = prom["approval_check_id"]
            m_trans = _milestone_ancestry(plan)
            allowed_miles = {task["milestone"]} | m_trans.get(task["milestone"], set())
            approved = False
            for mid in allowed_miles:
                m = miles_by_id[mid]
                if any(c["id"] == acid and c["runner"] == "manual" for c in m["required_checks"]):
                    mrec, _ = _load_milestone_receipt(
                        main_repo_root,
                        head_sha,
                        plan_rel,
                        plan,
                        m,
                        require_complete_tasks=(mid != task["milestone"]),
                    )
                    if mrec is not None:
                        for rc in mrec.get("checks", []):
                            if (
                                rc.get("id") == acid
                                and rc.get("outcome") == "pass"
                                and isinstance(rc.get("tested_sha"), str)
                                and SHA_RE.match(rc["tested_sha"])
                                and _is_code_tree_equivalent(main_repo_root, plan_rel, plan, rc["tested_sha"], head_sha)
                            ):
                                approved = True
                                break
            if not approved:
                blockers.append(
                    f"replacement promotion approval check {acid!r} has not passed on integration HEAD"
                )
    return blockers


def _list_plan_worktrees(
    main_repo_root: Path, slug: str, integration_head: str,
) -> tuple[Path | None, list[dict[str, Any]]]:
    registrations = list(_plan_worktree_registrations(main_repo_root, slug))
    selected_root = _configured_worktree_root(main_repo_root, slug, registrations)
    entries = []
    common_dir = _git_common_dir(main_repo_root)
    for wt_path, branch, task_id in registrations:
        if _resolve_worker_location(wt_path) != wt_path:
            raise UsageError(f"worktree path must not traverse a symlink: {wt_path}")
        if not wt_path.is_dir():
            continue
        if _git_common_dir(wt_path) != common_dir or _git_current_branch(wt_path) != branch:
            raise UsageError(f"worktree registration does not match checkout: {wt_path}")
        ahead_proc = _git(["rev-list", "--count", f"{integration_head}..HEAD"], cwd=wt_path)
        entries.append({
            "task_id": task_id,
            "path": str(wt_path),
            "branch": branch,
            "dirty": not _git_is_clean(wt_path),
            "ahead_count": int(ahead_proc.stdout.decode().strip()) if ahead_proc.returncode == 0 else 0,
        })
    return selected_root, entries


def _milestone_receipt_still_valid_on_head(
    main_repo_root: Path,
    head_sha: str,
    plan_rel: str,
    plan: dict[str, Any],
    milestone: dict[str, Any],
    tested_sha: str,
    *,
    is_terminal: bool,
) -> tuple[bool, str | None]:
    mid = milestone["id"]
    if not _git_is_ancestor(main_repo_root, tested_sha, head_sha):
        return False, f"milestone {mid}: tested_sha {tested_sha[:12]} is not an ancestor of HEAD"
    equiv = _is_code_tree_equivalent(main_repo_root, plan_rel, plan, tested_sha, head_sha)
    if is_terminal and not equiv:
        return False, f"terminal milestone {mid}: tested_sha {tested_sha[:12]} is not code-tree-equivalent to HEAD"
    if not equiv:
        changed = _git_diff_names(main_repo_root, tested_sha, head_sha)
        plan_json_path = f"{plan_rel}/plan.json"
        member_scopes = [
            pat
            for t in plan["tasks"]
            if t["milestone"] == mid
            for pat in t["write_scope"]
        ]
        for path in changed:
            if path == plan_json_path or any(glob_match(pat, path) for pat in member_scopes):
                return False, f"milestone {mid}: {path} changed after tested_sha {tested_sha[:12]}"
    return True, None


def _unmet_milestone_prerequisite(
    repo_root: Path, head_sha: str, plan_rel: str, plan: dict[str, Any], milestone: dict[str, Any]
) -> str | None:
    if not milestone["prerequisites"]:
        return None
    by_id = {m["id"]: m for m in plan["milestones"]}
    ancestry = _milestone_ancestry(plan)
    for mid in ancestry:
        if mid not in ancestry[milestone["id"]]:
            continue
        prerequisite = by_id[mid]
        receipt, _ = _load_milestone_receipt(repo_root, head_sha, plan_rel, plan, prerequisite)
        if receipt is None or receipt["status"] != "met":
            return mid
        valid, _ = _milestone_receipt_still_valid_on_head(
            repo_root, head_sha, plan_rel, plan, prerequisite, receipt["tested_sha"], is_terminal=False
        )
        if not valid:
            return mid
    return None


def _terminal_milestone_ids(milestones: list[dict[str, Any]]) -> set[str]:
    prerequisites = {
        prerequisite
        for milestone in milestones
        for prerequisite in milestone["prerequisites"]
    }
    return {milestone["id"] for milestone in milestones} - prerequisites


def _evaluate_closeout_blockers(
    main_repo_root: Path,
    head_sha: str,
    plan_rel: str,
    plan: dict[str, Any],
) -> list[str]:
    blockers: list[str] = []
    terminal_milestones = _terminal_milestone_ids(plan["milestones"])

    for m in plan["milestones"]:
        mid = m["id"]
        mrec, merrs = _load_milestone_receipt(main_repo_root, head_sha, plan_rel, plan, m)
        if mrec is None:
            blockers.append(f"milestone {mid}: {merrs[0]}")
            continue
        if mrec.get("status") != "met":
            blockers.append(f"milestone {mid}: status is {mrec.get('status')!r}, expected 'met'")
            continue
        ok, reason = _milestone_receipt_still_valid_on_head(
            main_repo_root,
            head_sha,
            plan_rel,
            plan,
            m,
            mrec["tested_sha"],
            is_terminal=(mid in terminal_milestones),
        )
        if not ok and reason:
            blockers.append(reason)
    return blockers


# --- Subcommand Implementations ---


def cmd_frontier(args: argparse.Namespace) -> int:
    main_repo_root = _resolve_main_repo_root(Path.cwd())
    plan_rel = _normalize_plan_arg(args.plan)
    head_sha = _git_head_sha(main_repo_root)
    branch = _git_current_branch(main_repo_root)
    plan, errs = _load_plan_from_rev(main_repo_root, head_sha, plan_rel)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    fork_point = _git_config_get(main_repo_root, f"branch.{branch}.execplanForkPoint") if branch else None
    needs_integration_branch = branch in _PRIMARY_BRANCHES

    # Unblock counts (direct dependents)
    unblock_count = {t["id"]: 0 for t in plan["tasks"]}
    for t in plan["tasks"]:
        for pre in t["prerequisites"]:
            if pre in unblock_count:
                unblock_count[pre] += 1

    # Only the committed task graph defines current obligations.
    receipt_dir = f"{plan_rel}/receipts/tasks"
    entries = _git(["--literal-pathspecs", "ls-tree", "-z", head_sha, "--", receipt_dir + "/"],
                   cwd=main_repo_root, check=True)
    historical = {}
    for path, mode, _, oid in _git_entry_records(entries.stdout):
        tid = path.removeprefix(receipt_dir + "/").removesuffix(".json")
        if (mode in (b"100644", b"100755") and path.endswith(".json")
                and ID_RE.fullmatch(tid) and tid not in unblock_count):
            historical[tid] = oid.decode("ascii")

    # Merged tasks on HEAD
    merged_tasks: set[str] = set()
    stale_tasks: set[str] = set()
    for t in plan["tasks"]:
        rec, _ = _load_merged_task_receipt(main_repo_root, head_sha, plan_rel, t, stale_tasks=stale_tasks)
        if rec is not None:
            merged_tasks.add(t["id"])

    # Active worktrees
    selected_root, active_worktrees = _list_plan_worktrees(main_repo_root, slug, head_sha)
    active_wt_tasks = set()
    for worker in active_worktrees:
        tid = worker["task_id"]
        if not worker["dirty"] and not worker["ahead_count"]:
            tip = _git_head_sha(Path(worker["path"]))
            if tip != head_sha and not _task_contract_matches(main_repo_root, plan_rel, tid, tip, head_sha):
                continue  # A clean worker on the previous contract can be refreshed.
        active_wt_tasks.add(tid)

    # Merge-ready worker branches
    merge_ready: list[dict[str, Any]] = []
    for t in plan["tasks"]:
        tid = t["id"]
        if tid in merged_tasks:
            continue
        wbranch = _worker_branch_name(slug, tid)
        tip_proc = _git(["rev-parse", "--verify", f"refs/heads/{wbranch}^{{commit}}"], cwd=main_repo_root)
        if tip_proc.returncode != 0:
            continue
        tip_sha = tip_proc.stdout.decode("utf-8", errors="replace").strip()
        try:
            rec = _read_receipt(main_repo_root, tip_sha, _task_receipt_rel(plan_rel, tid))
        except (_MissingReceipt, UsageError):
            continue
        if (not _validate_task_receipt_against_plan(rec, t, require_committed_sha=True)
                and _task_contract_matches(main_repo_root, plan_rel, tid, rec["tested_sha"], head_sha)
                and not _check_task_readiness(main_repo_root, head_sha, plan_rel, plan, tid)):
            merge_ready.append({"task_id": tid, "branch": wbranch, "worker_tip": tip_sha})
    merge_ready_ids = {entry["task_id"] for entry in merge_ready}

    # Milestone states (pass 1: compute met_milestones independent of array order)
    terminal_milestones = _terminal_milestone_ids(plan["milestones"])

    loaded_mrecs: dict[str, dict[str, Any] | None] = {}
    met_milestones: set[str] = set()
    miles_by_id = {m["id"]: m for m in plan["milestones"]}
    ancestry = _milestone_ancestry(plan)
    for mid in ancestry:
        m = miles_by_id[mid]
        mrec, _ = _load_milestone_receipt(main_repo_root, head_sha, plan_rel, plan, m)
        loaded_mrecs[mid] = mrec
        if mrec is not None and mrec.get("status") == "met" and ancestry[mid] <= met_milestones:
            still_ok, _ = _milestone_receipt_still_valid_on_head(
                main_repo_root,
                head_sha,
                plan_rel,
                plan,
                m,
                mrec["tested_sha"],
                is_terminal=(mid in terminal_milestones),
            )
            if still_ok:
                met_milestones.add(mid)

    # Pass 2: collect eligible milestones in plan order and classify readiness.
    eligible: list[str] = []
    milestone_ready: list[str] = []
    milestones_pending_external: list[dict[str, Any]] = []
    milestones_failed: list[dict[str, Any]] = []
    for m in plan["milestones"]:
        mid = m["id"]
        if mid in met_milestones or not ancestry[mid] <= met_milestones:
            continue
        eligible.append(mid)
        member_ids = [t["id"] for t in plan["tasks"] if t["milestone"] == mid]
        missing_tasks = [tid for tid in member_ids if tid not in merged_tasks]
        mrec = loaded_mrecs[mid]
        if missing_tasks:
            # Before promotion only report failures covered by the existing manual-record exception.
            early, _ = _load_milestone_receipt(
                main_repo_root, head_sha, plan_rel, plan, m, require_complete_tasks=False
            )
            if early is not None:
                recorded = {check["id"] for check in early["checks"]
                            if check["runner"] != "local" and check["outcome"] != "pending"}
                if (early["status"] == "open" and early["failed_checks"]
                        and _allows_pre_promotion_record(plan, m, missing_tasks, recorded)):
                    mrec = early
        if (mrec is not None and mrec["status"] == "open"
                and _is_code_tree_equivalent(main_repo_root, plan_rel, plan, mrec["tested_sha"], head_sha)):
            if mrec["failed_checks"]:
                milestones_failed.append({
                    "milestone_id": mid, "tested_sha": mrec["tested_sha"], "failed_checks": mrec["failed_checks"],
                })
            external_ids = {check["id"] for check in m["required_checks"] if check["runner"] != "local"}
            pending = [cid for cid in mrec["pending_checks"] if cid in external_ids]
            if pending:
                milestones_pending_external.append({"milestone_id": mid, "pending_checks": pending})
            if mrec["pending_checks"] and not missing_tasks:
                continue
        if not missing_tasks:
            milestone_ready.append(mid)

    dispatch_ready: list[dict[str, Any]] = []
    blocked_tasks: list[dict[str, Any]] = []
    for t in plan["tasks"]:
        tid = t["id"]
        if tid in merged_tasks or tid in merge_ready_ids or tid in active_wt_tasks:
            continue
        reasons = _check_task_readiness(main_repo_root, head_sha, plan_rel, plan, tid)
        if not reasons:
            dispatch_ready.append({
                "task_id": tid,
                "milestone": t["milestone"],
                "unblock_count": unblock_count[tid],
                "write_scope": t["write_scope"],
                "brief_file": t.get("brief_file"),
            })
        else:
            blocked_tasks.append({"task_id": tid, "waiting_on": reasons})

    dispatch_ready.sort(key=lambda item: (-item["unblock_count"], item["task_id"]))
    task_milestones = {t["id"]: t["milestone"] for t in plan["tasks"]}
    actionable = set(milestone_ready)
    actionable.update(t["milestone"] for t in dispatch_ready)
    actionable.update(task_milestones[w["task_id"]] for w in active_worktrees
                      if w["task_id"] in task_milestones and w["task_id"] not in merged_tasks)
    actionable.update(task_milestones[w["task_id"]] for w in merge_ready)
    active_milestone = next((mid for mid in eligible if mid in actionable), None)
    if active_milestone is None and eligible:
        active_milestone = eligible[0]
    closeout_blockers = _evaluate_closeout_blockers(main_repo_root, head_sha, plan_rel, plan)
    closeout_ready = len(closeout_blockers) == 0 and _git_is_clean(main_repo_root) and not _git_has_merge_head(main_repo_root)

    return _emit(
        {
            "status": "ok",
            "branch": branch,
            "head_sha": head_sha,
            "integration_fork_point": fork_point,
            "review_range": _review_range(main_repo_root, branch, head_sha, plan_rel, plan),
            "needs_integration_branch": needs_integration_branch,
            "active_milestone": active_milestone,
            "merge_ready": merge_ready,
            "active_worktrees": active_worktrees,
            "worktree_root": str(selected_root or _legacy_worker_root(main_repo_root)),
            "historical_task_receipts": historical,
            "stale_task_receipts": sorted(stale_tasks),
            "dispatch_ready": dispatch_ready,
            "milestone_ready": milestone_ready,
            "milestones_pending_external": milestones_pending_external,
            "milestones_failed": milestones_failed,
            "blocked_tasks": blocked_tasks,
            "closeout_ready": closeout_ready,
            "blockers": closeout_blockers,
        },
        0,
    )


def _fork_point_available(repo: Path, sha: str) -> bool:
    return _is_full_sha(sha) and _git(["cat-file", "-e", f"{sha}^{{commit}}"], cwd=repo).returncode == 0


def _publish_local_config(repo: Path, expected: dict[str, list[str]], additions: list[tuple[str, str]],
                          validate: Callable[[], None] | None) -> None:
    """Check expected local values and append under Git's config lock."""
    config = _git_common_dir(repo) / "config"
    if config.is_symlink() or not config.is_file():
        raise UsageError("local Git config must be a regular file")
    lock = config.with_name("config.lock")
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as output:
            original = config.read_bytes()
            output.write(original)
        for key, values in expected.items():
            if _git_config_get_all(repo, key) != (values, None):
                raise UsageError(f"Local Git config changed for {key}. Refresh frontier and retry.")
        for key, value in additions:
            result = _git(["config", "--file", str(lock), "--add", key, value], cwd=repo)
            if result.returncode:
                raise UsageError(result.stderr.decode("utf-8", errors="replace").strip())
        if config.read_bytes() != original:
            raise UsageError("local Git config changed before publication")
        if validate is not None:
            validate()
        with lock.open("r+b") as staged:
            os.fsync(staged.fileno())
        os.chmod(lock, stat.S_IMODE(config.stat().st_mode))
        os.replace(lock, config)
    except BaseException:
        lock.unlink(missing_ok=True)
        raise


def _publish_rebind(repo: Path, branch: str, head: str, expected: dict[str, list[str]],
                    additions: list[tuple[str, str]]) -> None:
    def validate() -> None:
        if (_git_head_sha(repo) != head or _git_current_branch(repo) != branch
                or _git_operation_in_progress(repo) or _index_hides_edits(repo) or not _git_is_clean(repo)):
            raise UsageError("integration state changed before proof append")

    _publish_local_config(repo, expected, additions, validate)


def cmd_rebind(args: argparse.Namespace) -> int:
    if args.mode not in ("no-commit", "full"):
        raise UsageError(f"rebind is blocked in --mode {args.mode}")

    def reject(reason: str, **details: Any) -> int:
        return _emit({"status": "rebind_rejected", "reason": reason, **details}, 1)

    main_repo_root = _resolve_main_repo_root(Path.cwd())
    plan_rel = _normalize_plan_arg(args.plan)
    if not args.branch:
        return reject("--branch is required and must identify the active integration branch")
    if args.branch in _PRIMARY_BRANCHES:
        return reject("rebind requires an integration branch, not the primary branch",
                      branch=args.branch)
    if _git(["check-ref-format", f"refs/heads/{args.branch}"], cwd=main_repo_root).returncode != 0:
        return reject("--branch is not a valid Git branch name", branch=args.branch)
    for label, value in (
        ("target", args.target_sha),
        ("confirmed target", args.confirm_target_sha),
        ("expected HEAD", args.expect_head_sha),
        ("expected fork", args.expect_fork_sha),
    ):
        if not _is_full_sha(value):
            return reject(f"{label} must be a full 40-character commit SHA")
    if not SHA256_RE.fullmatch(args.expect_contract_sha):
        return reject("expected contract fingerprint must be a full 64-character SHA-256")
    if args.target_sha != args.confirm_target_sha:
        return reject("confirmed target does not exactly match --target-sha",
                      target_sha=args.target_sha, confirmed_target_sha=args.confirm_target_sha)

    with _integration_lock(main_repo_root):
        branch = _git_current_branch(main_repo_root)
        head = _git_head_sha(main_repo_root)
        if branch != args.branch:
            return reject("active branch changed or does not match --branch",
                          expected_branch=args.branch, actual_branch=branch, head_sha=head)
        branch_tip = _git(
            ["rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}"], cwd=main_repo_root
        )
        if branch_tip.returncode != 0 or branch_tip.stdout.decode("ascii", errors="replace").strip() != head:
            return reject("active branch ref and HEAD do not match", branch=branch, head_sha=head)
        if head != args.expect_head_sha or head != args.target_sha:
            return reject("target or expected HEAD is stale; rebind only the confirmed current full HEAD",
                          branch=branch, expected_head_sha=args.expect_head_sha,
                          target_sha=args.target_sha, actual_head_sha=head)
        operation = _git_operation_in_progress(main_repo_root)
        if operation:
            return reject("a Git operation is in progress", operation=operation,
                          branch=branch, head_sha=head)
        if not _has_complete_history(main_repo_root):
            return reject("rebind requires complete repository history",
                          branch=branch, head_sha=head)
        if _index_hides_edits(main_repo_root):
            return reject("Git index flags can hide changes in the integration checkout")
        if not _git_is_clean(main_repo_root):
            return reject("integration checkout must be clean at the confirmed target",
                          branch=branch, head_sha=head)
        plan, plan_errors = _load_plan_from_rev(main_repo_root, head, plan_rel)
        if plan_errors:
            return _emit_invalid_plan(plan_rel, plan_errors)
        target_contract = _contract_blob_ids(main_repo_root, head, plan_rel, plan)
        if target_contract is None:
            return reject("current plan contract is incomplete at the confirmed target",
                          branch=branch, head_sha=head)
        target_contract_sha = _json_sha256(target_contract)
        if target_contract_sha != args.expect_contract_sha:
            return reject("current plan contract fingerprint is stale",
                          branch=branch, head_sha=head,
                          expected_contract_sha256=args.expect_contract_sha,
                          actual_contract_sha256=target_contract_sha)

        slug = plan["slug"]
        try:
            _, active_worktrees = _list_plan_worktrees(main_repo_root, slug, head)
        except UsageError as exc:
            return reject("registered plan worktree state is invalid", detail=str(exc))
        plan_prefix = _plan_path_prefix(plan_rel)
        receipt_tree = _git(
            ["ls-tree", "-r", "--name-only", "-z", head, "--", plan_prefix + "receipts"],
            cwd=main_repo_root,
        )
        if receipt_tree.returncode != 0:
            return reject("could not verify existing receipt state", branch=branch, head_sha=head)
        preserved = {
            "receipt_paths": _decode_git_paths(receipt_tree.stdout),
            "worktrees": active_worktrees,
        }
        keys = _range_keys(branch, slug)
        baseline_values, fork_values, rebind_values, errors = keys.read_for_rebind(main_repo_root)
        if errors:
            return reject("could not read original baseline, fork, or rebind evidence", errors=errors)
        if len(fork_values) != 1 or fork_values[0] != args.expect_fork_sha:
            return reject("original fork value is stale, missing, or ambiguous",
                          expected_fork_sha=args.expect_fork_sha, fork_values=fork_values)
        history, history_errors = _verify_rebind_history(
            main_repo_root, branch, plan_rel, plan, baseline_values, fork_values, rebind_values,
            allow_uncheckpointed=args.accept_unsigned_history,
        )
        if history is None:
            return reject("original baseline or append-only rebind history failed verification",
                          errors=history_errors, branch=branch, head_sha=head)
        baseline = history.baseline
        latest = history.latest
        baseline_sha = baseline["initial_sha"]
        fork_sha = fork_values[0]
        if (not _git_is_ancestor(main_repo_root, baseline_sha, head)
                or not _git_is_ancestor(main_repo_root, fork_sha, head)
                or (not _git_is_ancestor(main_repo_root, fork_sha, baseline_sha)
                    and not _git_is_ancestor(main_repo_root, baseline_sha, fork_sha))):
            return reject("original fork and baseline must be comparable ancestors of the confirmed target",
                          branch=branch, baseline_sha=baseline_sha,
                          fork_sha=fork_sha, target_sha=head)
        if latest is not None and not _git_is_ancestor(main_repo_root, latest["target_sha"], head):
            return reject("latest verified rebind target is not an ancestor of the confirmed target",
                          branch=branch, prior_target_sha=latest["target_sha"], target_sha=head)

        # Two callers may have confirmed the same transition. Only an exact
        # replay of its predecessor may succeed with an older snapshot.
        if args.expect_evidence_sha != _evidence_sha256(baseline_values, rebind_values):
            if (args.accept_unsigned_history or latest is None or latest["target_sha"] != head
                    or args.expect_evidence_sha != _evidence_sha256(baseline_values, rebind_values[:-1])):
                return reject("baseline or rebind history changed since frontier", branch=branch)

        def success(status: str, proof: dict[str, Any]) -> int:
            return _emit({
                "status": status,
                "branch": branch,
                "plan": plan_rel,
                "head_sha": head,
                "contract_sha256": target_contract_sha,
                "proof": proof,
                "preserved": preserved,
                "review_range": _review_range(main_repo_root, branch, head, plan_rel, plan),
            }, 0)

        expected_proofs = rebind_values
        if args.accept_unsigned_history:
            if latest is None:
                return reject("no rebind history to recover")
            if history.checkpoints:
                return success("already_checkpointed", latest)
            # Migration never accepts a new contract, even if HEAD has advanced.
            proof = latest
            additions = [(keys.checkpoints, record["proof_sha256"]) for record in history.proofs]
            status = "checkpointed"
        else:
            if target_contract == history.accepted:
                if latest is None:
                    return reject("current contract matches the original baseline; no rebind is needed",
                                  branch=branch, head_sha=head)
                return success("already_rebound", latest)
            proof = history.next_proof(fork_sha, head, target_contract)
            encoded_proof = _canonical_json(proof)
            expected_proofs = [*rebind_values, encoded_proof]
            additions = [(keys.proofs, encoded_proof), (keys.checkpoints, proof["proof_sha256"])]
            status = "rebound"

        try:
            _publish_rebind(
                main_repo_root, branch, head,
                {keys.baseline: baseline_values, keys.fork: fork_values, keys.proofs: rebind_values,
                 keys.checkpoints: history.checkpoints},
                additions,
            )
        except FileExistsError as exc:
            return reject("Git config is locked. Wait for writers to finish. Only remove a lock "
                          "confirmed stale by its owner, then refresh frontier.", lock=exc.filename)
        except (UsageError, OSError) as exc:
            return reject("could not append rebind proof", detail=str(exc))

        final_head = _git_head_sha(main_repo_root)
        final_branch = _git_current_branch(main_repo_root)
        final_baselines, final_forks, final_rebinds, read_errors = keys.read_for_rebind(main_repo_root)
        verified, final_errors = _verify_rebind_history(
            main_repo_root, branch, plan_rel, plan, final_baselines, final_forks, final_rebinds
        )
        if (final_head != head or final_branch != branch or read_errors
                or final_baselines != baseline_values
                or final_forks != fork_values or final_rebinds != expected_proofs
                or verified is None or verified.latest != proof):
            return _emit(
                {
                    "status": "rebind_interrupted",
                    "reason": "evidence was published but concurrent state changed; inspect frontier before continuing",
                    "branch": final_branch,
                    "head_sha": final_head,
                    "proof_sha256": proof["proof_sha256"],
                    "history_errors": final_errors,
                },
                1,
            )
        return success(status, proof)


def cmd_worktree_create(args: argparse.Namespace) -> int:
    if args.mode == "read-only":
        raise UsageError("worktree create is blocked in --mode read-only")
    main_repo_root, plan_rel, head_sha, plan, errs = _load_integration_plan(args.plan)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    task_id = args.task_id
    source_contract = _contract_blob_ids(main_repo_root, head_sha, plan_rel, plan)
    with _integration_lock(main_repo_root):
        branch = _git_current_branch(main_repo_root)
        if branch is None:
            return _emit({"status": "detached_head", "message": "cannot create worktree from detached HEAD"}, 1)
        if _git_has_merge_head(main_repo_root):
            return _emit({"status": "pending_merge", "task_id": task_id}, 1)

        head_sha = _head_with_unchanged_plan(main_repo_root, plan_rel, head_sha)
        if head_sha is None:
            return _emit({"status": "plan_changed", "plan": plan_rel}, 1)

        # Select the integration branch before evaluating task readiness.
        if args.branch in _PRIMARY_BRANCHES:
            return _emit({"status": "wrong_integration_branch", "actual": args.branch}, 1)
        is_primary_branch = branch in _PRIMARY_BRANCHES
        target_int_branch = args.branch or (f"execplan/integration/{slug}" if is_primary_branch else branch)
        keys = _range_keys(target_int_branch, slug)
        baseline_key, fork_key = keys.baseline, keys.fork
        start_record: dict[str, Any] | None = None
        preflight_fork_values: list[str] | None = None
        if args.start_execution is not None:
            expected = args.start_execution
            if not _is_full_sha(expected):
                return _emit({"status": "start_rejected", "reason": "expected SHA must be a full 40-character commit ID"}, 1)
            ref = f"refs/heads/{target_int_branch}"
            exists_proc = _git(["rev-parse", "--verify", f"{ref}^{{commit}}"], cwd=main_repo_root)
            intended_tip = exists_proc.stdout.decode("ascii", errors="replace").strip() if exists_proc.returncode == 0 else head_sha
            if intended_tip != expected:
                return _emit({"status": "start_rejected", "reason": "intended branch tip does not match expected SHA",
                              "branch": target_int_branch, "expected_sha": expected, "actual_sha": intended_tip}, 1)
            source_plan, source_errs = _load_plan_from_rev(main_repo_root, expected, plan_rel)
            target_contract = _contract_blob_ids(main_repo_root, expected, plan_rel, source_plan) if not source_errs else None
            if source_errs or source_plan.get("slug") != slug or target_contract is None or target_contract != source_contract:
                return _emit({"status": "start_rejected", "reason": "intended branch plan contract differs from source contract",
                              "branch": target_int_branch, "expected_sha": expected}, 1)
            plan_prefix = _plan_path_prefix(plan_rel)
            receipt_revisions = sorted({expected, head_sha})
            receipt_results = [
                _git(["ls-tree", "-r", "--name-only", rev, "--", plan_prefix + "receipts"], cwd=main_repo_root)
                for rev in receipt_revisions
            ]
            worker_prefix = f"refs/heads/{_worker_branch_prefix(slug)}"
            worker_refs = _git(["for-each-ref", "--format=%(refname)", worker_prefix], cwd=main_repo_root)
            active_workers = [b for b in _registered_worktree_branches(main_repo_root).values()
                              if b.startswith(worker_prefix.removeprefix("refs/heads/"))]
            if any(receipt.returncode != 0 for receipt in receipt_results) or worker_refs.returncode != 0:
                return _emit({"status": "start_rejected", "reason": "could not verify prior receipts or worker refs",
                              "branch": target_int_branch, "expected_sha": expected}, 1)
            if any(receipt.stdout.strip() for receipt in receipt_results) or worker_refs.stdout.strip() or active_workers:
                return _emit({"status": "start_rejected", "reason": "prior receipts, worker branches, or registered worktrees prove this is a resume",
                              "branch": target_int_branch, "expected_sha": expected}, 1)
            existing, config_error = _git_config_get_all(main_repo_root, baseline_key)
            fork_values, fork_error = _git_config_get_all(main_repo_root, fork_key)
            if config_error or fork_error or len(existing) > 1 or len(fork_values) > 1:
                return _emit({"status": "start_rejected", "reason": "baseline configuration is unreadable or conflicting",
                              "branch": target_int_branch}, 1)
            if fork_values and not _fork_point_available(main_repo_root, fork_values[0]):
                return _emit({"status": "start_rejected", "reason": "fork point is malformed or unavailable",
                              "branch": target_int_branch}, 1)
            preflight_fork_values = fork_values
            start_record = {"branch": target_int_branch, "plan_path": plan_rel, "slug": slug,
                            "initial_sha": expected, "blob_ids": target_contract}
            encoded_record = json.dumps(start_record, sort_keys=True, separators=(",", ":"))
            if existing and existing[0] != encoded_record:
                return _emit({"status": "start_rejected", "reason": "a different baseline is already recorded",
                              "branch": target_int_branch}, 1)
            readiness = _check_task_readiness(main_repo_root, expected, plan_rel, source_plan, task_id)
            if readiness:
                return _emit({"status": "start_rejected", "reason": "task is not ready at the confirmed start",
                              "branch": target_int_branch, "blockers": readiness}, 1)
        selected_root = _configured_worktree_root(main_repo_root, slug)
        requested_root = Path.home() / ".codex/worktrees" if args.desktop_worktrees else args.worktree_root
        remedy = " Grant host write access to this location."
        if selected_root is None:
            remedy += " To use a writable location, retry with --worktree-root or --desktop-worktrees."
        if not ID_RE.fullmatch(task_id):
            return _emit({"status": "not_ready", "task_id": task_id, "blockers": [f"unknown task {task_id!r}"]}, 1)
        _git(["check-ref-format", f"refs/heads/{target_int_branch}"], cwd=main_repo_root, check=True)
        wbranch = _worker_branch_name(slug, task_id)
        try:
            if requested_root is not None:
                requested_root = _validated_worktree_root(main_repo_root, requested_root)
                if selected_root is not None and selected_root != requested_root:
                    raise _worker_root_conflict(slug, requested_root, [str(selected_root)])
            wt_path = _worker_worktree_path(main_repo_root, slug, task_id, root=requested_root or selected_root)
            worker_exists = wt_path.exists()
        except _WorkerPathAccessError as exc:
            raise UsageError(f"{exc}{remedy}") from exc
        except PermissionError as exc:
            failure = _WorkerPathAccessError(requested_root or _legacy_worker_root(main_repo_root), exc)
            raise UsageError(f"{failure}{remedy}") from exc
        if worker_exists and not _owns_worker_worktree(main_repo_root, wt_path, wbranch):
            return _emit({"status": "worktree_path_conflict", "path": str(wt_path), "task_id": task_id}, 1)
        _require_host_write(wt_path if worker_exists else wt_path.parent, "worker worktree", remedy=remedy)
        if worker_exists and requested_root is not None and selected_root is None:
            # A registered legacy worker can be reused while the new root is recorded for future checkouts.
            _require_host_write(requested_root, "worker worktree", remedy=remedy)
        common = _git_common_dir(main_repo_root)
        integration_git_dir = _git_dir(main_repo_root)
        _require_host_write(integration_git_dir, "Git metadata")
        if not worker_exists:
            _require_host_write(common / "worktrees", "Git metadata")
        if args.mode == "full":
            _require_host_write(common / "objects", "Git metadata")
        selecting_branch = is_primary_branch or target_int_branch != branch
        integration_exists = selecting_branch and _git(
            ["show-ref", "--verify", "--quiet", f"refs/heads/{target_int_branch}"], cwd=main_repo_root
        ).returncode == 0
        prospective_head = _git_head_sha(main_repo_root)
        if integration_exists:
            prospective_head = _git(
                ["rev-parse", "--verify", f"refs/heads/{target_int_branch}"], cwd=main_repo_root, check=True
            ).stdout.decode().strip()
        worker_ref = f"refs/heads/{wbranch}"
        worker_tip = _git(["rev-parse", "--verify", worker_ref], cwd=main_repo_root)
        worker_sha = worker_tip.stdout.decode().strip() if worker_tip.returncode == 0 else None
        worker_dirty = worker_exists and not _git_is_clean(wt_path)
        worker_moves = worker_sha is not None and prospective_head != worker_sha and (
            args.reset or _git_is_ancestor(main_repo_root, worker_sha, prospective_head)
        ) and (args.reset or not worker_dirty)
        worker_resets = args.reset and worker_dirty
        writes_worker_ref = worker_sha is None or worker_moves or worker_resets
        file_refs = _git_config_get(main_repo_root, "extensions.refStorage") != "reftable"
        if file_refs:
            reflogs = _git(["config", "--type=bool", "--get", "core.logAllRefUpdates"], cwd=main_repo_root)
            # Git also accepts "always" for this setting.
            enabled = reflogs.stdout.strip() != b"false"
            if writes_worker_ref:
                _require_host_write((common / worker_ref).parent, "Git metadata")
                _require_git_reflog_write(common / "logs/refs/heads" / wbranch, enabled)
            if selecting_branch:
                _require_git_reflog_write(integration_git_dir / "logs/HEAD", enabled)
                if not integration_exists:
                    _require_host_write((common / "refs/heads" / target_int_branch).parent, "Git metadata")
                    _require_git_reflog_write(common / "logs/refs/heads" / target_int_branch, enabled)
        else:
            reftable_writes = set()
            if writes_worker_ref or (selecting_branch and not integration_exists):
                reftable_writes.add(common / "reftable")
            if selecting_branch:
                reftable_writes.add(integration_git_dir / "reftable")
            for directory in sorted(reftable_writes):
                _require_host_write(directory, "Git metadata", remedy=" Grant host write access to this location.")
        if worker_exists:
            worker_git_dir = _git_dir(wt_path)
            _require_host_write(worker_git_dir, "worker Git metadata")
            if worker_moves or worker_resets:
                if file_refs:
                    _require_git_reflog_write(worker_git_dir / "logs/HEAD", enabled)
                else:
                    _require_host_write(worker_git_dir / "reftable", "worker Git metadata",
                                        remedy=" Grant host write access to this location.")
        if _configured_worktree_root(main_repo_root, slug) != selected_root:
            raise UsageError("Local worker worktree root changed during preflight. Inspect the recorded location and refresh frontier.")
        if selecting_branch:
            if integration_exists:
                _git(["checkout", "--no-overwrite-ignore", target_int_branch], cwd=main_repo_root, check=True)
            else:
                _git(["checkout", "-b", target_int_branch], cwd=main_repo_root, check=True)
                if is_primary_branch and start_record is None:
                    _git_config_set(main_repo_root, fork_key, head_sha)

        integration_head = _git_head_sha(main_repo_root)
        plan, errs = _load_plan_from_rev(main_repo_root, integration_head, plan_rel)
        if errs:
            return _emit_invalid_plan(plan_rel, errs)
        if plan["slug"] != slug:
            return _emit({"status": "plan_changed", "plan": plan_rel}, 1)
        if start_record is not None:
            actual_branch = _git_current_branch(main_repo_root)
            actual_tip = _git_head_sha(main_repo_root)
            actual_contract = _contract_blob_ids(main_repo_root, actual_tip, plan_rel, plan)
            if actual_branch != target_int_branch or actual_tip != args.start_execution or actual_contract != start_record["blob_ids"]:
                return _emit({"status": "start_rejected", "reason": "branch, tip, or plan contract changed during selection",
                              "branch": actual_branch, "head_sha": actual_tip, "expected_branch": target_int_branch,
                              "expected_sha": args.start_execution, "worktree": str(main_repo_root)}, 1)
            fork_values, fork_error = _git_config_get_all(main_repo_root, fork_key)
            if (fork_error or fork_values != preflight_fork_values or len(fork_values) > 1 or
                    (fork_values and not _fork_point_available(main_repo_root, fork_values[0]))):
                return _emit({"status": "start_rejected", "reason": "fork configuration changed or became invalid during branch selection",
                              "branch": actual_branch, "head_sha": actual_tip, "fork_values": fork_values,
                              "worktree": str(main_repo_root)}, 1)
            baseline_values, baseline_error = _git_config_get_all(main_repo_root, baseline_key)
            if baseline_error or (baseline_values and baseline_values != [encoded_record]):
                return _emit({"status": "start_rejected", "reason": "baseline changed while selecting branch",
                              "branch": target_int_branch, "head_sha": actual_tip, "worktree": str(main_repo_root)}, 1)
        readiness_blockers = _check_task_readiness(main_repo_root, integration_head, plan_rel, plan, task_id)
        if readiness_blockers:
            if start_record is not None:
                return _emit({"status": "start_rejected", "reason": "task readiness changed after branch selection",
                              "branch": _git_current_branch(main_repo_root), "head_sha": integration_head,
                              "expected_branch": target_int_branch, "expected_sha": args.start_execution,
                              "blockers": readiness_blockers, "worktree": str(main_repo_root)}, 1)
            return _emit({"status": "not_ready", "task_id": task_id, "blockers": readiness_blockers}, 1)
        if start_record is not None:
            baseline_values, baseline_error = _git_config_get_all(main_repo_root, baseline_key)
            fork_values, fork_error = _git_config_get_all(main_repo_root, fork_key)
            if (baseline_error or (baseline_values and baseline_values != [encoded_record]) or
                    fork_error or fork_values != preflight_fork_values or len(fork_values) > 1 or
                    (fork_values and not _fork_point_available(main_repo_root, fork_values[0]))):
                return _emit({"status": "start_rejected", "reason": "baseline or fork configuration changed before acceptance",
                              "branch": target_int_branch, "head_sha": integration_head,
                              "fork_values": fork_values, "baseline_values": baseline_values,
                              "worktree": str(main_repo_root)}, 1)
            try:
                if not baseline_values:
                    # Adding cannot erase a value written by a process outside the integration lock.
                    _git_config_set(main_repo_root, baseline_key, encoded_record, append=True)
                    written, write_error = _git_config_get_all(main_repo_root, baseline_key)
                    if write_error or written != [encoded_record]:
                        raise UsageError("baseline changed while recording the fresh execution")
                if not fork_values:
                    _git_config_set(main_repo_root, fork_key, args.start_execution, append=True)
            except UsageError as exc:
                baseline_after, _ = _git_config_get_all(main_repo_root, baseline_key)
                fork_after, _ = _git_config_get_all(main_repo_root, fork_key)
                return _emit({"status": "start_interrupted", "reason": str(exc),
                              "branch": _git_current_branch(main_repo_root),
                              "head_sha": _git_head_sha(main_repo_root),
                              "baseline_values": baseline_after, "fork_values": fork_after,
                              "worktree": str(main_repo_root)}, 1)
        elif not _git_config_get(main_repo_root, fork_key):
            _git_config_set(main_repo_root, fork_key, integration_head)

        accepted_fork_values, accepted_fork_error = _git_config_get_all(main_repo_root, fork_key)
        accepted_baseline_values, accepted_baseline_error = _git_config_get_all(main_repo_root, baseline_key)
        if start_record is not None and (
            accepted_fork_error or accepted_baseline_error
            or accepted_fork_values != (preflight_fork_values or [args.start_execution])
            or accepted_baseline_values != [encoded_record]
        ):
            return _emit({"status": "start_interrupted",
                          "reason": "baseline or fork changed while recording the fresh execution",
                          "branch": _git_current_branch(main_repo_root),
                          "head_sha": _git_head_sha(main_repo_root),
                          "baseline_values": accepted_baseline_values, "fork_values": accepted_fork_values,
                          "worktree": str(main_repo_root)}, 1)
        if accepted_fork_error or accepted_baseline_error:
            return _emit({"status": "start_rejected" if start_record is not None else "integration_changed",
                          "reason": "could not verify selected branch metadata before worktree creation",
                          "branch": target_int_branch, "head_sha": integration_head,
                          "worktree": str(main_repo_root)}, 1)

        if requested_root is not None and selected_root is None:
            root_key = _worktree_root_key(slug)
            try:
                published_key = _published_worktree_root_key(slug)
                _publish_local_config(
                    main_repo_root, {root_key: [], published_key: []},
                    [(root_key, str(requested_root)), (published_key, str(requested_root))], None,
                )
            except (UsageError, OSError) as exc:
                records, error = _git_config_get_all(main_repo_root, root_key)
                if not error and any(Path(record) != requested_root for record in records):
                    raise _worker_root_conflict(slug, requested_root, records) from exc
                if isinstance(exc, UsageError):
                    raise
                raise UsageError(f"could not publish local worker worktree root: {exc}") from exc
        expected_worktree_root = requested_root or selected_root
        if _configured_worktree_root(main_repo_root, slug) != expected_worktree_root:
            raise UsageError("local worker worktree root changed before creation")
        if not worker_exists:
            _git(["worktree", "prune"], cwd=main_repo_root, check=True)

        def diverged(base_sha: str, ahead: int, dirty: bool) -> int:
            return _emit(
                {
                    "status": "worktree_exists_diverged",
                    "task_id": task_id,
                    "path": str(wt_path),
                    "branch": wbranch,
                    "base_sha": base_sha,
                    "integration_head": integration_head,
                    "ahead_count": ahead,
                    "dirty": dirty,
                },
                1,
            )

        if wt_path.exists():
            if not _owns_worker_worktree(main_repo_root, wt_path, wbranch):
                return _emit(
                    {
                        "status": "worktree_path_conflict",
                        "task_id": task_id,
                        "path": str(wt_path),
                        "expected_branch": wbranch,
                    },
                    1,
                )
            dirty = not _git_is_clean(wt_path)
            ahead = _git_ahead_count(wt_path, integration_head, "HEAD")
            base_sha = _git_head_sha(wt_path)
            if not dirty and ahead == 0:
                _git(["merge", "--ff-only", "--no-overwrite-ignore", integration_head], cwd=wt_path, check=True)
                status = "reused_worktree"
            elif args.reset:
                _reset_worker_worktree(wt_path, integration_head)
                status = "reset_worktree"
            else:
                return diverged(base_sha, ahead, dirty)
        else:
            if worker_exists:
                raise UsageError(f"worker checkout disappeared at {wt_path}. Refresh frontier and retry.")
            wt_path.parent.mkdir(parents=True, exist_ok=True)
            worker_ref = f"refs/heads/{wbranch}"
            branch_exists = _git(
                ["show-ref", "--verify", "--quiet", worker_ref], cwd=main_repo_root
            ).returncode == 0
            if branch_exists:
                ahead = _git_ahead_count(main_repo_root, integration_head, worker_ref)
                branch_sha = _git(["rev-parse", worker_ref], cwd=main_repo_root, check=True).stdout.decode().strip()
                if ahead > 0 and not args.reset:
                    return diverged(branch_sha, ahead, dirty=False)
                _git(["worktree", "add", str(wt_path), wbranch], cwd=main_repo_root, check=True)
                if ahead == 0:
                    _git(["merge", "--ff-only", "--no-overwrite-ignore", integration_head], cwd=wt_path, check=True)
                else:
                    _reset_worker_worktree(wt_path, integration_head)
            else:
                _git(["worktree", "add", "-b", wbranch, str(wt_path), integration_head], cwd=main_repo_root, check=True)
            status = "created"

        _git_config_set(main_repo_root, f"branch.{wbranch}.execplanBaseBranch", target_int_branch)
        final_branch = _git_current_branch(main_repo_root)
        final_head = _git_head_sha(main_repo_root)
        final_plan, final_errors = _load_plan_from_rev(main_repo_root, final_head, plan_rel)
        final_contract = _contract_blob_ids(main_repo_root, final_head, plan_rel, final_plan) if not final_errors else None
        expected_contract = _contract_blob_ids(main_repo_root, integration_head, plan_rel, plan)
        fork_values, fork_error = _git_config_get_all(main_repo_root, fork_key)
        baseline_values, baseline_error = _git_config_get_all(main_repo_root, baseline_key)
        if _configured_worktree_root(main_repo_root, slug) != expected_worktree_root:
            raise UsageError(f"local worker worktree root changed during creation at {wt_path}")
        if (final_branch != target_int_branch or final_head != integration_head or
                final_contract != expected_contract or fork_error or baseline_error or
                fork_values != accepted_fork_values or baseline_values != accepted_baseline_values):
            return _emit({"status": "integration_changed", "reason": "branch, head, or plan contract changed during worktree creation",
                          "branch": final_branch, "head_sha": final_head,
                          "expected_branch": target_int_branch, "expected_head_sha": integration_head,
                          "fork_values": fork_values, "baseline_values": baseline_values,
                          "worktree": str(main_repo_root), "worker_worktree": str(wt_path),
                          "worker_branch": wbranch, "worktree_status": status}, 1)
        return _emit(
            {
                "status": status,
                "task_id": task_id,
                "path": str(wt_path),
                "branch": wbranch,
                "integration_branch": target_int_branch,
                "base_sha": integration_head,
                "review_range": _review_range(main_repo_root, target_int_branch, integration_head, plan_rel, plan),
            },
            0,
        )


def _cleanup_slug_worktrees(
    main_repo_root: Path,
    slug: str,
    *,
    force: bool,
) -> tuple[bool, dict[str, Any]]:
    head_sha = _git_head_sha(main_repo_root)
    selected_root, wts = _list_plan_worktrees(main_repo_root, slug, head_sha)
    refused: list[dict[str, Any]] = []

    if not force:
        for wt in wts:
            branch_sha = _git_head_sha(Path(wt["path"]))
            merged = _git_is_ancestor(main_repo_root, branch_sha, head_sha)
            if wt["dirty"] or not merged:
                refused.append({
                    "task_id": wt["task_id"],
                    "path": wt["path"],
                    "branch": wt["branch"],
                    "dirty": wt["dirty"],
                    "unmerged": not merged,
                })

    # Also check orphan worker branches without worktrees
    ref_prefix = f"refs/heads/{_worker_branch_prefix(slug)}"
    bproc = _git(["for-each-ref", "--format=%(refname:short)", ref_prefix], cwd=main_repo_root, check=True)
    worker_branches = [b.strip() for b in bproc.stdout.decode("utf-8", errors="replace").splitlines() if b.strip()]
    if not force:
        for wb in worker_branches:
            tip = _git(["rev-parse", f"refs/heads/{wb}"], cwd=main_repo_root, check=True).stdout.decode().strip()
            if not _git_is_ancestor(main_repo_root, tip, head_sha):
                if not any(r["branch"] == wb for r in refused):
                    refused.append({"branch": wb, "unmerged": True})

    if refused:
        return False, {"status": "cleanup_refused", "slug": slug, "refused": refused}

    if selected_root is not None and any(
        Path(wt["path"]) == _alternate_worker_path(main_repo_root, slug, wt["task_id"], selected_root)
        for wt in wts
    ):
        # Pin verified pre-existing alternate roots before removing the checkouts
        # that prove their location.
        key = _worktree_root_key(slug)
        published_key = _published_worktree_root_key(slug)
        values, published, error = _worker_root_records(main_repo_root, slug)
        if error or _configured_worktree_root(main_repo_root, slug) != selected_root:
            raise UsageError("local worker worktree root changed before cleanup. Refresh frontier and retry.")
        if not published:
            try:
                _publish_local_config(
                    main_repo_root, {key: values, published_key: []},
                    [(published_key, str(selected_root))], None,
                )
            except OSError as exc:
                raise UsageError(f"could not record worker worktree root before cleanup: {exc}") from exc

    if wts:
        _require_host_write(_git_common_dir(main_repo_root) / "worktrees", "Git worktree metadata")
    for wt in wts:
        path = Path(wt["path"])
        _require_host_write(path.parent, "worker worktree parent")
        _require_host_write(path, "worker worktree")
        _require_host_write(_git_dir(path), "worker Git metadata")

    removed_worktrees: list[str] = []
    for wt in wts:
        rm_args = ["worktree", "remove"]
        if force:
            rm_args.append("--force")
        rm_args.append(wt["path"])
        _git(rm_args, cwd=main_repo_root, check=True)
        removed_worktrees.append(wt["path"])

    _git(["worktree", "prune"], cwd=main_repo_root, check=True)

    deleted_branches: list[str] = []
    for wb in worker_branches:
        flag = "-D" if force else "-d"
        proc = _git(["branch", flag, wb], cwd=main_repo_root)
        if proc.returncode == 0:
            deleted_branches.append(wb)

    for directory in {Path(path).parent for path in removed_worktrees}:
        try:
            directory.rmdir()
        except OSError:
            pass

    return True, {
        "status": "cleaned",
        "slug": slug,
        "removed_worktrees": removed_worktrees,
        "deleted_branches": deleted_branches,
    }


def cmd_worktree_cleanup(args: argparse.Namespace) -> int:
    if args.mode in ("read-only", "no-commit"):
        raise UsageError(f"worktree cleanup is blocked in --mode {args.mode}")
    main_repo_root, plan_rel, head_sha, plan, errs = _load_integration_plan(args.plan)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    with _integration_lock(main_repo_root):
        if _head_with_unchanged_plan(main_repo_root, plan_rel, head_sha) is None:
            return _emit({"status": "plan_changed", "plan": plan_rel}, 1)
        ok, payload = _cleanup_slug_worktrees(main_repo_root, slug, force=bool(args.force))
        return _emit(payload, 0 if ok else 1)


def _commit_task_receipt(worktree: Path, receipt_rel: str, task_id: str) -> str:
    _git(["add", "--", receipt_rel], cwd=worktree, check=True)
    _git(
        ["commit", "-m", f"chore(execplan): record handback receipt for {task_id}", "--", receipt_rel],
        cwd=worktree,
        check=True,
    )
    return _git_head_sha(worktree)


def _task_receipt_certifies_revision(receipt: Any, task: dict[str, Any], worktree: Path, revision: str) -> bool:
    return (
        not _validate_task_receipt_against_plan(receipt, task, require_committed_sha=True)
        and receipt.get("tested_sha") == revision
        and not _missing_task_outputs(worktree, revision, task)
    )


def cmd_handback(args: argparse.Namespace) -> int:
    if args.mode == "read-only":
        raise UsageError("handback is blocked in --mode read-only")
    main_repo_root, plan_rel, integration_head, plan, errs = _load_integration_plan(args.plan)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    task_id = args.task_id
    task = _find_by_id(plan["tasks"], task_id)
    if task is None:
        return _emit({"status": "unknown_task", "task_id": task_id}, 1)

    wbranch = _worker_branch_name(slug, task_id)
    wt_root = _worker_worktree_path(main_repo_root, slug, task_id, root=_configured_worktree_root(main_repo_root, slug))
    if not wt_root.is_dir():
        return _emit({"status": "missing_worktree", "task_id": task_id, "expected_path": str(wt_root)}, 1)
    wt_branch = _git_current_branch(wt_root)
    if wt_branch != wbranch:
        return _emit(
            {
                "status": "wrong_branch",
                "task_id": task_id,
                "expected_branch": wbranch,
                "actual_branch": wt_branch,
            },
            1,
        )

    if not _owns_worker_worktree(main_repo_root, wt_root, wbranch):
        return _emit({"status": "worktree_path_conflict", "task_id": task_id, "path": str(wt_root)}, 1)

    if not _task_contract_matches(main_repo_root, plan_rel, task_id, _git_head_sha(wt_root), integration_head):
        return _emit({"status": "plan_changed", "task_id": task_id}, 1)

    int_branch = _git_config_get(main_repo_root, f"branch.{wbranch}.execplanBaseBranch") or _git_current_branch(main_repo_root) or "HEAD"
    receipt_rel = _task_receipt_rel(plan_rel, task_id)
    receipt_abs = wt_root / receipt_rel

    if args.mode == "full":
        wt_head = _git_head_sha(wt_root)
        # Idempotency Case A: clean worktree and HEAD is already a valid receipt commit
        if _git_is_clean(wt_root):
            parent_proc = _git(["rev-parse", "--verify", "HEAD~1^{commit}"], cwd=wt_root)
            if parent_proc.returncode == 0:
                parent_sha = parent_proc.stdout.decode().strip()
                diff_files = _git_diff_names(wt_root, parent_sha, wt_head)
                if diff_files == [receipt_rel]:
                    raw_rec = _git_show_text(wt_root, wt_head, receipt_rel)
                    if raw_rec is not None:
                        try:
                            rec = _loads_strict_json(raw_rec, receipt_rel)
                        except UsageError:
                            rec = None
                        if _task_receipt_certifies_revision(rec, task, wt_root, parent_sha):
                            return _emit(
                                {
                                    "status": "already_handed_back",
                                    "task_id": task_id,
                                    "tested_sha": parent_sha,
                                    "receipt_commit": wt_head,
                                    "receipt_path": receipt_rel,
                                    "committed": True,
                                },
                                0,
                            )

        # Idempotency Case B: crash recovery - ONLY receipt file is dirty/untracked and matches HEAD
        if not _git_is_clean(wt_root):
            st_proc = _git(
                ["--no-optional-locks", "status", "--porcelain", "-z", "-uall", _INCLUDE_SUBMODULE_CHANGES],
                cwd=wt_root, check=True,
            )
            dirty_paths: list[str] = []
            for entry in st_proc.stdout.split(b"\0"):
                if not entry:
                    continue
                line = entry.decode("utf-8", errors="replace")
                dirty_paths.append(line[3:])
            if dirty_paths == [receipt_rel] and receipt_abs.is_file():
                try:
                    rec = _loads_strict_json(receipt_abs.read_text(encoding="utf-8"), str(receipt_abs))
                except (UsageError, OSError):
                    rec = None
                if _task_receipt_certifies_revision(rec, task, wt_root, wt_head):
                    rec_sha = _commit_task_receipt(wt_root, receipt_rel, task_id)
                    return _emit(
                        {
                            "status": "recovered_handback",
                            "task_id": task_id,
                            "tested_sha": wt_head,
                            "receipt_commit": rec_sha,
                            "receipt_path": receipt_rel,
                            "committed": True,
                        },
                        0,
                    )
            return _emit(
                {
                    "status": "dirty_worktree",
                    "task_id": task_id,
                    "worktree": str(wt_root),
                    "dirty_paths": dirty_paths,
                },
                1,
            )

        missing_outputs = _missing_task_outputs(wt_root, wt_head, task)
        tested_sha = wt_head
    else:
        missing_outputs = [out for out in task["outputs"] if not (wt_root / out).exists()]
        tested_sha = None

    if missing_outputs:
        return _emit({"status": "missing_outputs", "task_id": task_id, "missing_outputs": missing_outputs}, 1)

    if tested_sha is None:
        wt_head = _git_head_sha(wt_root)
    mb_proc = _git(["merge-base", wt_head, int_branch], cwd=wt_root, check=True)
    base_sha = mb_proc.stdout.decode().strip()

    results = [
        _run_local_check(c, work_root=wt_root, slug=slug, owner_id=task_id, expected_head=tested_sha)
        for c in task["required_checks"]
    ]
    if any(result["outcome"] != "pass" for result in results):
        return _emit(
            {
                "status": "checks_failed",
                "task_id": task_id,
                "tested_sha": tested_sha,
                "checks": results,
                "committed": False,
            },
            1,
        )

    receipt = {
        "schema_version": 1,
        "kind": "task",
        "task_id": task_id,
        "base_sha": base_sha,
        "tested_sha": tested_sha,
        "dirty": tested_sha is None,
        "outputs": task["outputs"],
        "checks": results,
        "outcome": "pass",
        "recorded_at": _utc_now(),
    }
    _atomic_write_json(receipt_abs, receipt, root=wt_root)

    result = {
        "status": "handed_back",
        "task_id": task_id,
        "base_sha": base_sha,
        "tested_sha": tested_sha,
    }
    if tested_sha is None:
        result["dirty"] = True
    else:
        result["receipt_commit"] = _commit_task_receipt(wt_root, receipt_rel, task_id)
    result.update(receipt_path=receipt_rel, committed=tested_sha is not None, checks=results)
    return _emit(result, 0)


def _git_entry_records(raw: bytes) -> Iterator[tuple[str, bytes, bytes, bytes]]:
    """ls-tree emits mode/type/oid, ls-files --stage emits mode/oid/stage."""
    for record in raw.split(b"\0"):
        if record:
            metadata, path = record.split(b"\t", 1)
            mode, second, third = metadata.split()
            yield os.fsdecode(path), mode, second, third


def _git_tree_entries(repo_root: Path, tree: str) -> dict[str, tuple[bytes, str]]:
    proc = _git(["ls-tree", "-r", "-t", "-z", tree], cwd=repo_root, check=True)
    return _decode_tree_entries(proc.stdout)


def _decode_tree_entries(raw: bytes) -> dict[str, tuple[bytes, str]]:
    return {path: (mode, oid.decode("ascii")) for path, mode, _, oid in _git_entry_records(raw)}


def _checkout_alias_key(path: str) -> str:
    path = unicodedata.normalize("NFC", path).casefold()
    if os.name == "nt":
        path = "/".join(component.rstrip(" .") for component in path.split("/"))
    return path


def _checkout_paths_by_alias(entries: dict[str, tuple[bytes, str]]) -> dict[str, str | None]:
    aliases: dict[str, str | None] = {}
    for path in entries:
        alias = _checkout_alias_key(path)
        aliases[alias] = None if alias in aliases else path
    return aliases


def _reset_worker_worktree(worktree: Path, target: str) -> None:
    ignored = _git(["ls-files", "--others", "--ignored", "--exclude-standard", "-z"], cwd=worktree, check=True)
    if ignored.stdout:
        entries = _git_tree_entries(worktree, target)
        target_aliases = {_checkout_alias_key(path) for path in entries}
        target_files = {
            _checkout_alias_key(path) for path, (mode, _) in entries.items() if mode != b"040000"
        }
        for path in _decode_git_paths(ignored.stdout):
            candidate = _checkout_alias_key(path.rstrip("/"))
            parts = candidate.split("/")
            if candidate in target_aliases or any(
                "/".join(parts[:depth]) in target_files
                for depth in range(1, len(parts))
            ):
                raise UsageError(f"worktree reset would overwrite ignored path {path!r}")
    # Clean while the pre-reset ignore rules still protect the user's files.
    _git(["clean", "-fd"], cwd=worktree, check=True)
    _git(["reset", "--hard", target], cwd=worktree, check=True)


def _resolve_tree_symlink(
    repo_root: Path,
    entries: dict[str, tuple[bytes, str]],
    aliases: dict[str, str | None],
    link: str,
    targets: dict[str, str],
    *, portable: bool = False,
) -> tuple[str | None, str | None, str | None]:
    # Resolve one component at a time. A symlink must be expanded before a
    # subsequent ".." can remove a directory from the resolved path.
    resolved: list[str] = []
    pending = deque(link.split("/"))
    followed = 0
    first_missing = None
    while pending:
        component = pending.popleft()
        if component in ("", "."):
            continue
        if component == "..":
            if not resolved:
                return None, "escapes repository root", None
            if first_missing is not None:
                return None, f"uses '..' after unbound path {first_missing!r}", None
            resolved.pop()
            continue

        path = "/".join([*resolved, component])
        alias = _checkout_alias_key(path)
        if alias in aliases and aliases[alias] != path:
            return None, f"traverses ambiguous or differently spelled checkout path {path!r}", None
        entry = entries.get(path)
        if entry is None:
            if os.name == "nt" and (":" in component or component != component.rstrip(" .")):
                return None, f"traverses noncanonical unbound path {path!r}", None
            if first_missing is None:
                first_missing = path
            resolved.append(component)
            continue
        mode, oid = entry
        if mode == b"120000":
            followed += 1
            if followed > 40:
                return None, "exceeds the symlink traversal limit", None
            if oid not in targets:
                blob = _git(["cat-file", "blob", oid], cwd=repo_root, check=True).stdout
                targets[oid] = os.fsdecode(blob)
            target = targets[oid]
            if not target or "\0" in target or (portable and "\\" in target):
                return None, f"has an invalid target {target!r} at {path!r}", None
            if os.name == "nt":
                if ntpath.splitdrive(target)[0]:
                    return None, f"escapes repository root via {target!r} at {path!r}", None
                target = target.replace("\\", "/")
            if target.startswith("/"):
                return None, f"escapes repository root via {target!r} at {path!r}", None
            pending.extendleft(reversed(target.split("/")))
            continue
        if mode != b"040000" and pending:
            return None, f"traverses non-directory {path!r}", None
        resolved.append(component)
    return "/".join(resolved) or ".", None, first_missing


def _check_tree_symlinks(
    repo_root: Path,
    before: dict[str, tuple[bytes, str]],
    after: dict[str, tuple[bytes, str]],
    write_scope: list[str],
    targets: dict[str, str],
    *,
    validate_always: set[str],
    verify_checkout: bool = False,
    affected_links: dict[str, str | None] | None = None,
) -> list[str]:
    violations: list[str] = []
    aliases_before = _checkout_paths_by_alias(before)
    aliases_after = _checkout_paths_by_alias(after)
    for link, entry in after.items():
        if entry[0] != b"120000":
            continue
        resolution = _resolve_tree_symlink(repo_root, after, aliases_after, link, targets)
        if (
            link not in validate_always
            and entry == before.get(link)
            and resolution == _resolve_tree_symlink(repo_root, before, aliases_before, link, targets)
        ):
            continue
        target, error, first_missing = resolution
        if affected_links is not None:
            affected_links[link] = first_missing
        if error is not None:
            violations.append(f"symlink {link!r} {error}")
        elif not any(glob_match(pat, target) for pat in write_scope):
            violations.append(f"symlink {link!r} resolves to {target!r} outside task write_scope")
        elif verify_checkout and first_missing is not None:
            try:
                (repo_root / first_missing).lstat()
            except FileNotFoundError:
                # Descendants of the first absent component are unreachable.
                pass
            except OSError as exc:
                violations.append(f"symlink {link!r} cannot verify checkout path {first_missing!r}: {exc}")
            else:
                violations.append(f"symlink {link!r} traverses untracked checkout path {first_missing!r}")
    return violations


def _owns_integration_merge(repo_root: Path, branch: str, head: str, tip: str) -> bool:
    merge_head = _git_dir(repo_root) / "MERGE_HEAD"
    try:
        if merge_head.read_bytes() != f"{tip}\n".encode("ascii"):
            return False
    except FileNotFoundError:
        return False
    return _git_current_branch(repo_root) == branch and _git_head_sha(repo_root) == head


def _staged_index_entries(repo_root: Path) -> bytes:
    return _git(["ls-files", "--stage", "-z"], cwd=repo_root, check=True).stdout


def _path_in_task_scope(path: str, task: dict[str, Any], plan_rel: str) -> bool:
    files, directories = _reserved_plan_paths(plan_rel)
    alias = _checkout_alias_key(path)
    return (
        not any(_paths_overlap_literal(alias, _checkout_alias_key(p)) for p in [*files, *directories])
        and any(glob_match(pat, path) for pat in task["write_scope"])
    )


def _checkout_lstat(root: Path, rel: str) -> os.stat_result | None:
    """Read checkout path metadata without traversing a symlink parent."""
    path = root / rel
    for parent in reversed(path.parents):
        if parent == root or root not in parent.parents:
            continue
        try:
            mode = parent.lstat().st_mode
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(mode):
            raise ValueError(f"{rel!r} traverses a symlink at {parent.relative_to(root)}")
        if not stat.S_ISDIR(mode):
            return None
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _checkout_file_state(root: Path, rel: str) -> tuple[int, str] | None:
    """Fingerprint one path without reading through a checkout symlink."""
    before = _checkout_lstat(root, rel)
    if before is None:
        return None
    path = root / rel
    mode = before.st_mode
    if stat.S_ISLNK(mode):
        return mode, os.readlink(path)
    if stat.S_ISDIR(mode):
        return mode, ""
    if not stat.S_ISREG(mode):
        raise ValueError(f"{rel!r} has an unsupported file type")
    with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not os.path.samestat(before, opened) or not stat.S_ISREG(opened.st_mode):
            raise ValueError(f"{rel!r} changed while reading it")
        digest = hashlib.sha256()
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
        after = os.fstat(handle.fileno())
        if (after.st_mode, after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (
            before.st_mode, before.st_size, before.st_mtime_ns, before.st_ctime_ns
        ):
            raise ValueError(f"{rel!r} changed while reading it")
    return mode, digest.hexdigest()


def _with_directories(entries: dict[str, tuple[bytes, str]]) -> dict[str, tuple[bytes, str]]:
    result = {path: entry for path, entry in entries.items() if entry[0] != b"040000"}
    for path in tuple(result):
        while "/" in path:
            path = path.rsplit("/", 1)[0]
            result.setdefault(path, (b"040000", ""))
    return result


class _CorrectionGate(Exception):
    def __init__(self, status: str, **details: Any):
        self.status = status
        self.details = details


def _index_hides_edits(root: Path) -> bool:
    flags = _git(["ls-files", "-v", "-z"], cwd=root, check=True).stdout.split(b"\0")
    return any(row and (row[:1].islower() or row.startswith(b"S ")) for row in flags)


def _require_visible_checkout(root: Path) -> None:
    if _index_hides_edits(root):
        raise _CorrectionGate(
            "unsupported_index_flags", checkout=str(root), error="assume-unchanged and skip-worktree entries hide edits"
        )


def _tracked_checkout_modes(
    root: Path, entries: dict[str, tuple[bytes, str]]
) -> tuple[dict[str, int], set[str]]:
    modes = {}
    executable_changes = set()
    if os.name == "nt":
        return modes, executable_changes
    for path, (expected, _) in entries.items():
        if expected not in (b"100644", b"100755"):
            continue
        state = _checkout_lstat(root, path)
        if state is None or not stat.S_ISREG(state.st_mode):
            continue
        modes[path] = stat.S_IMODE(state.st_mode)
        if bool(state.st_mode & stat.S_IXUSR) != (expected == b"100755"):
            executable_changes.add(path)
    return modes, executable_changes


def _verify_affected_links(
    repo: Path, worktree: Path, before: dict[str, tuple[bytes, str]], affected_links: dict[str, str | None],
) -> None:
    mismatched = []
    for link in affected_links:
        state = _checkout_lstat(worktree, link)
        if state is None or not stat.S_ISLNK(state.st_mode):
            mismatched.append(link)
    if mismatched:
        raise _CorrectionGate("unsupported_symlink_materialization", paths=mismatched, checkout=str(worktree))
    setting = _git(["config", "--type=bool", "--default=true", "--get", "core.symlinks"], cwd=repo, check=True)
    if setting.stdout.strip() == b"false":
        raise _CorrectionGate("unsupported_symlink_materialization", paths=list(affected_links), checkout=str(repo))
    obstructions = [
        f"symlink {link!r} traverses integration-only checkout path {first_missing!r}"
        for link, first_missing in affected_links.items()
        if first_missing is not None and first_missing not in before and _checkout_lstat(repo, first_missing) is not None
    ]
    if obstructions:
        raise _CorrectionGate("symlink_violation", violations=obstructions)


def _correction_snapshot(
    repo: Path, worktree: Path, base: str, target: str | None, task: dict[str, Any], plan_rel: str,
    contract: dict[str, tuple[int, str] | None],
) -> dict[str, Any]:
    dirty = target is None
    head = _git_head_sha(worktree)
    if head != (base if dirty else target):
        raise _CorrectionGate("wrong_correction_head", actual=head)
    if _git_has_merge_head(worktree) or _git(["ls-files", "--unmerged", "-z"], cwd=worktree, check=True).stdout:
        raise _CorrectionGate("unresolved_correction")
    if not dirty and not _git_is_clean(worktree):
        raise _CorrectionGate("dirty_correction")
    _require_visible_checkout(worktree)

    before = _git_tree_entries(repo, base)
    index_raw = _staged_index_entries(worktree)
    index = {path: (mode, oid.decode("ascii")) for path, mode, oid, _ in _git_entry_records(index_raw)}
    tracked_modes, executable_changes = _tracked_checkout_modes(worktree, index)
    if dirty:
        staged = _git_paths(worktree, "diff", "--cached", *_CHANGED_PATH_OPTIONS, base)
        unstaged = _git_paths(worktree, "diff", *_CHANGED_PATH_OPTIONS)
        untracked = set(_git_paths(worktree, "ls-files", "--others", "--exclude-standard", "-z"))
        paths = sorted(executable_changes.union(staged, unstaged, untracked))
    else:
        if executable_changes:
            raise _CorrectionGate("dirty_correction", changed_paths=sorted(executable_changes))
        paths = sorted(_git_diff_names(repo, base, target))
    if not paths:
        raise _CorrectionGate("empty_correction")
    unauthorized = [path for path in paths if not _is_normalized_posix_path(path)
                    or not _path_in_task_scope(path, task, plan_rel)]
    if unauthorized:
        raise _CorrectionGate("scope_violation", changed_paths=paths, unauthorized_paths=unauthorized)

    states = {path: _checkout_file_state(worktree, path) for path in {*paths, *contract, *task["outputs"]}}
    for path, original in contract.items():
        state = states[path]
        if original is None or state is None or not stat.S_ISREG(state[0]) or state[1] != original[1]:
            raise _CorrectionGate("altered_contract", path=path)

    if dirty:
        staged_entries = _with_directories(index)
        active_entries = dict(index)
        for path in paths:
            state = states[path]
            if state is None or stat.S_ISDIR(state[0]) or (path not in index and path not in untracked):
                active_entries.pop(path, None)
            else:
                active_entries[path] = b"100644", ""
        layers = (staged_entries, _with_directories(active_entries))
    else:
        layers = (_git_tree_entries(repo, target),)

    affected_links: dict[str, str | None] | None = {} if not dirty else None
    for layer in layers:
        if any(layer.get(path, (None,))[0] == b"160000" or before.get(path, (None,))[0] == b"160000"
               for path in paths):
            raise _CorrectionGate("unsupported_submodule_change", changed_paths=paths)
        if dirty and any((layer.get(path, (None,))[0] == b"120000" and layer.get(path) != before.get(path))
                         or (states[path] is not None and stat.S_ISLNK(states[path][0])) for path in paths):
            raise _CorrectionGate("unsupported_dirty_symlink_change", changed_paths=paths)
        aliases = _checkout_paths_by_alias(layer)
        for path in paths:
            components = path.split("/")
            prefixes = ("/".join(components[:end]) for end in range(1, len(components) + 1))
            if any(aliases.get(_checkout_alias_key(prefix), prefix) != prefix for prefix in prefixes):
                raise _CorrectionGate("checkout_alias", path=path)
        violations = _check_tree_symlinks(
            worktree, before, layer, task["write_scope"], {}, validate_always={
                path for path in paths if layer.get(path, (None,))[0] == b"120000"
            }, verify_checkout=True, affected_links=affected_links,
        )
        if violations:
            raise _CorrectionGate("symlink_violation", violations=violations)
    if affected_links:
        _verify_affected_links(repo, worktree, before, affected_links)
    missing = ([path for path in task["outputs"] if path not in layers[-1]] if dirty
               else _missing_task_outputs(repo, target, task))
    if missing:
        raise _CorrectionGate("missing_outputs", missing_outputs=missing)
    return {"changed_paths": paths, "index": index_raw, "files": states, "tracked_modes": tracked_modes}


def cmd_verify_correction(args: argparse.Namespace) -> int:
    if args.mode == "read-only":
        raise UsageError("verify-correction executes checks and is forbidden in read-only mode")
    if not args.branch:
        raise UsageError("verify-correction requires --branch")
    if not _is_full_sha(args.base):
        raise UsageError("--base must be a full 40-character commit SHA")
    if args.mode == "full" and not _is_full_sha(args.target):
        raise UsageError("full mode requires --target with a full 40-character commit SHA")
    if args.mode == "no-commit" and args.target is not None:
        raise UsageError("--target is forbidden in no-commit mode")
    repo, plan_rel, head, plan, errors = _load_integration_plan(args.plan)
    if errors:
        return _emit_invalid_plan(plan_rel, errors)

    worktree = Path(args.worktree).absolute()
    task_id = args.task_id
    result = {"task_id": task_id, "base": args.base, "worktree": str(worktree),
              "dirty": args.mode == "no-commit", "tested_sha": None, "checks": []}
    try:
        if _git_current_branch(repo) != args.branch:
            raise _CorrectionGate("wrong_integration_branch", actual=_git_current_branch(repo))
        if head != args.base:
            raise _CorrectionGate("stale_base", actual=head)
        task = _find_by_id(plan["tasks"], task_id)
        if task is None:
            raise _CorrectionGate("unknown_task")
        receipt, errors = _load_merged_task_receipt(repo, args.base, plan_rel, task)
        if (receipt is None or _git_object_type(repo, receipt["tested_sha"]) != b"commit"
                or _git_object_type(repo, receipt["base_sha"]) != b"commit"
                or not _git_is_ancestor(repo, receipt["tested_sha"], args.base)
                or not _git_is_ancestor(repo, receipt["base_sha"], receipt["tested_sha"])
                or _plan_changed(repo, plan_rel, receipt["tested_sha"], args.base)):
            raise _CorrectionGate("invalid_merged_task_receipt", errors=errors)
        branch = _registered_worktree_branches(repo).get(worktree)
        configured_root = _configured_worktree_root(repo, plan["slug"])
        correction_root = configured_root or _legacy_worker_root(repo)
        worker_paths = {
            path for row in plan["tasks"]
            for path in _worker_path_candidates(repo, plan["slug"], row["id"], configured_root)
        }

        def require_correction_worktree() -> None:
            if (not branch or branch.startswith(_WORKER_BRANCH_PREFIX)
                    or _path_at_or_below(worktree, repo) or _path_at_or_below(repo, worktree)
                    or _resolve_worker_location(correction_root) != correction_root
                    or _resolve_worker_location(worktree) != worktree
                    or not _path_at_or_below(worktree, correction_root)
                    or _path_at_or_below(correction_root, worktree)
                    or any(_path_at_or_below(worktree, path) or _path_at_or_below(path, worktree)
                           for path in worker_paths)
                    or _git_config_get(repo, f"branch.{branch}.execplanBaseBranch") is not None
                    or not _owns_worker_worktree(repo, worktree, branch)):
                raise _CorrectionGate("invalid_correction_worktree", worktree_root=str(correction_root))

        require_correction_worktree()
        if args.target is not None and not _git_is_ancestor(repo, args.base, args.target):
            raise _CorrectionGate("invalid_target", target=args.target)

        contract_ids = _contract_blob_ids(repo, args.base, plan_rel, plan)
        if contract_ids is None:
            raise _CorrectionGate("missing_plan_contract")
        contract_paths = [*contract_ids, _task_receipt_rel(plan_rel, task_id)]
        contract = {path: _checkout_file_state(repo, path) for path in contract_paths}
        if any(state is None or not stat.S_ISREG(state[0]) for state in contract.values()):
            raise _CorrectionGate("invalid_plan_contract")

        base_entries = _git_tree_entries(repo, args.base)
        integration_modes, executable_changes = _tracked_checkout_modes(repo, base_entries)
        if executable_changes:
            raise _CorrectionGate("integration_changed", changed_paths=sorted(executable_changes))

        def snapshot() -> dict[str, Any]:
            _require_visible_checkout(repo)
            if (_git_current_branch(repo) != args.branch or _git_head_sha(repo) != args.base
                    or not _git_is_clean(repo) or _git_has_merge_head(repo)
                    or any(_checkout_file_state(repo, path) != original
                           for path, original in contract.items())):
                raise _CorrectionGate("integration_changed")
            current_modes, _ = _tracked_checkout_modes(repo, base_entries)
            changed_modes = sorted(path for path in integration_modes.keys() | current_modes.keys()
                                   if integration_modes.get(path) != current_modes.get(path))
            if changed_modes:
                raise _CorrectionGate("integration_changed", changed_paths=changed_modes)
            if _configured_worktree_root(repo, plan["slug"]) != configured_root:
                raise _CorrectionGate("invalid_correction_worktree", worktree_root=str(correction_root))
            require_correction_worktree()
            return _correction_snapshot(repo, worktree, args.base, args.target, task, plan_rel, contract)

        before = snapshot()
        result["changed_paths"] = before["changed_paths"]
        for check in task["required_checks"]:
            result["checks"].append(_run_local_check(
                check, work_root=worktree, slug=plan["slug"], owner_id=f"{task_id}-correction"
            ))
            if snapshot() != before:
                raise _CorrectionGate("correction_changed")
        if any(check["outcome"] != "pass" for check in result["checks"]):
            raise _CorrectionGate("checks_failed")
    except _CorrectionGate as exc:
        return _emit({**result, **exc.details, "status": exc.status}, 1)
    except (OSError, RuntimeError, ValueError, UsageError) as exc:
        return _emit({**result, "status": "unverifiable_correction", "error": str(exc)}, 1)
    return _emit({**result, "status": "verified", "tested_sha": args.target}, 0)


def _integration_write_error(current: str, expected: str | None) -> dict[str, str] | None:
    if current in _PRIMARY_BRANCHES:
        return {"status": "wrong_integration_branch", "actual": current}
    if expected and current != expected:
        return {"status": "wrong_integration_branch", "expected": expected, "actual": current}
    return None


def cmd_merge(args: argparse.Namespace) -> int:
    if args.mode == "read-only":
        raise UsageError("merge is blocked in --mode read-only")
    main_repo_root, plan_rel, head_sha, plan, errs = _load_integration_plan(args.plan)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    task_id = args.task_id
    task = _find_by_id(plan["tasks"], task_id)
    if task is None:
        return _emit({"status": "unknown_task", "task_id": task_id}, 1)

    with _integration_lock(main_repo_root):
        cur_branch = _git_current_branch(main_repo_root)
        if cur_branch is None:
            return _emit({"status": "detached_head", "task_id": task_id}, 1)
        branch_error = _integration_write_error(cur_branch, args.branch)
        if branch_error:
            return _emit(branch_error, 1)
        if _git_has_merge_head(main_repo_root) or not _git_is_clean(main_repo_root):
            return _emit({"status": "dirty_integration", "task_id": task_id}, 1)

        head_sha = _head_with_unchanged_plan(main_repo_root, plan_rel, head_sha)
        if head_sha is None:
            return _emit({"status": "plan_changed", "plan": plan_rel}, 1)
        wbranch = _worker_branch_name(slug, task_id)
        worker_base_branch = _git_config_get(main_repo_root, f"branch.{wbranch}.execplanBaseBranch")
        if worker_base_branch is not None and worker_base_branch != cur_branch:
            return _emit(
                {"status": "wrong_integration_branch", "expected": worker_base_branch, "actual": cur_branch},
                1,
            )
        tip_proc = _git(["rev-parse", "--verify", f"refs/heads/{wbranch}^{{commit}}"], cwd=main_repo_root)
        if tip_proc.returncode != 0:
            return _emit({"status": "missing_worker_branch", "task_id": task_id, "branch": wbranch}, 1)
        tip_sha = tip_proc.stdout.decode().strip()

        receipt_rel = _task_receipt_rel(plan_rel, task_id)
        tip_receipt_bytes = _git_show_bytes(main_repo_root, f"{tip_sha}:{receipt_rel}")

        if tip_receipt_bytes is None:
            return _emit({"status": "uncommitted_receipt", "task_id": task_id, "branch": wbranch}, 1)

        try:
            rec = _loads_strict_json(tip_receipt_bytes.decode("utf-8"), f"{tip_sha}:{receipt_rel}")
        except (UsageError, UnicodeDecodeError) as exc:
            return _emit({"status": "invalid_receipt", "task_id": task_id, "errors": [str(exc)]}, 1)

        if isinstance(rec, dict) and rec.get("tested_sha") is None:
            return _emit({"status": "uncommitted_receipt", "task_id": task_id, "branch": wbranch}, 1)

        rec_errs = _validate_task_receipt_against_plan(rec, task, require_committed_sha=True)
        if rec_errs:
            return _emit({"status": "invalid_receipt", "task_id": task_id, "errors": rec_errs}, 1)

        if not _task_contract_matches(main_repo_root, plan_rel, task_id, rec["tested_sha"], head_sha):
            return _emit({"status": "invalid_receipt", "task_id": task_id,
                          "errors": ["task contract changed since handback"]}, 1)
        base_sha = rec["base_sha"]
        tested_sha = rec["tested_sha"]
        if not (
            _git_is_ancestor(main_repo_root, base_sha, tested_sha)
            and _git_is_ancestor(main_repo_root, tested_sha, tip_sha)
            and _git_is_ancestor(main_repo_root, base_sha, head_sha)
        ):
            return _emit(
                {
                    "status": "invalid_ancestry",
                    "task_id": task_id,
                    "base_sha": base_sha,
                    "tested_sha": tested_sha,
                    "worker_tip": tip_sha,
                    "integration_head": head_sha,
                },
                1,
            )

        missing_outputs = _missing_task_outputs(main_repo_root, tested_sha, task)
        if missing_outputs:
            return _emit({"status": "missing_outputs", "task_id": task_id, "missing_outputs": missing_outputs}, 1)

        post_tested_diff = _git_diff_names(main_repo_root, tested_sha, tip_sha)
        tampered = [p for p in post_tested_diff if p != receipt_rel]
        if tampered:
            return _emit(
                {
                    "status": "post_tested_tamper",
                    "task_id": task_id,
                    "unauthorized_paths": tampered,
                },
                1,
            )

        # Idempotent already_merged check
        if _git_is_ancestor(main_repo_root, tip_sha, head_sha):
            head_receipt_bytes = _git_show_bytes(main_repo_root, f"{head_sha}:{receipt_rel}")
            if head_receipt_bytes == tip_receipt_bytes:
                return _emit(
                    {
                        "status": "already_merged",
                        "task_id": task_id,
                        "worker_tip": tip_sha,
                        "integration_head": head_sha,
                    },
                    0,
                )

        # Enforce DAG / replacement / approval readiness
        readiness_blockers = _check_task_readiness(main_repo_root, head_sha, plan_rel, plan, task_id)
        if readiness_blockers:
            return _emit({"status": "not_ready", "task_id": task_id, "blockers": readiness_blockers}, 1)

        base_entries = _git_tree_entries(main_repo_root, base_sha)
        tip_entries = _git_tree_entries(main_repo_root, tip_sha)
        worker_links = {
            path for path, entry in tip_entries.items()
            if entry[0] == b"120000" and entry != base_entries.get(path)
        }
        symlink_targets: dict[str, str] = {}
        symlink_violations = _check_tree_symlinks(
            main_repo_root, base_entries, tip_entries, task["write_scope"], symlink_targets,
            validate_always=worker_links,
        )
        if symlink_violations:
            return _emit({"status": "symlink_violation", "task_id": task_id, "violations": symlink_violations}, 1)

        keep_staged = False
        merge_index: bytes | None = None
        try:
            merge_proc = _git(
                ["-c", "merge.ff=false", "merge", "--no-ff", "--no-commit", "--no-overwrite-ignore", tip_sha],
                cwd=main_repo_root,
            )
            # Git returns 1 for merge conflicts. A fatal refusal to start a
            # merge must never trigger cleanup of another merge's state.
            if merge_proc.returncode in (0, 1) and _owns_integration_merge(
                main_repo_root, cur_branch, head_sha, tip_sha,
            ):
                merge_index = _staged_index_entries(main_repo_root)
            if merge_proc.returncode != 0:
                if merge_index is None:
                    return _emit({
                        "status": "merge_not_started", "task_id": task_id,
                        "error": merge_proc.stderr.decode("utf-8", errors="replace").strip(),
                    }, 1)
                uproc = _git(["diff", "--name-only", "--diff-filter=U", "-z"], cwd=main_repo_root, check=True)
                return _emit(
                    {
                        "status": "conflict",
                        "task_id": task_id,
                        "conflicting_files": _decode_git_paths(uproc.stdout),
                        "integration_head": head_sha,
                        "worker_tip": tip_sha,
                    },
                    1,
                )
            if not _owns_integration_merge(main_repo_root, cur_branch, head_sha, tip_sha):
                return _emit({"status": "head_moved", "task_id": task_id}, 1)

            tree_oid = _git(["write-tree"], cwd=main_repo_root, check=True).stdout.decode().strip()
            staged_paths = _git_diff_names(main_repo_root, head_sha, tree_oid)
            reserved_files, reserved_dirs = _reserved_plan_paths(plan_rel)
            unauthorized = [
                p
                for p in staged_paths
                if p != receipt_rel and (
                    p in reserved_files
                    or any(p == d or p.startswith(d + "/") for d in reserved_dirs)
                    or not any(glob_match(pat, p) for pat in task["write_scope"])
                )
            ]
            staged_receipt_bytes = _git_show_bytes(main_repo_root, f"{tree_oid}:{receipt_rel}")
            if unauthorized or staged_receipt_bytes != tip_receipt_bytes:
                if staged_receipt_bytes != tip_receipt_bytes and receipt_rel not in unauthorized:
                    unauthorized.append(receipt_rel)
                return _emit(
                    {
                        "status": "scope_violation_on_merge",
                        "task_id": task_id,
                        "unauthorized_paths": unauthorized,
                    },
                    1,
                )

            integration_entries = _git_tree_entries(main_repo_root, head_sha)
            staged_entries = _git_tree_entries(main_repo_root, tree_oid)
            symlink_violations = _check_tree_symlinks(
                main_repo_root, integration_entries, staged_entries, task["write_scope"], symlink_targets,
                validate_always=worker_links, verify_checkout=True,
            )
            if symlink_violations:
                return _emit({"status": "symlink_violation", "task_id": task_id, "violations": symlink_violations}, 1)

            def merge_problem() -> str | None:
                if not _owns_integration_merge(main_repo_root, cur_branch, head_sha, tip_sha):
                    return "head_moved"
                if merge_index != _staged_index_entries(main_repo_root):
                    return "index_changed_during_merge"
                return None

            # Recheck ownership and the certified index tree before leaving the
            # merge staged for the caller or committing it.
            problem = merge_problem()
            if problem:
                return _emit({"status": problem, "task_id": task_id}, 1)

            if args.mode == "no-commit":
                result = _emit(
                    {
                        "status": "staged_merge",
                        "task_id": task_id,
                        "parents": [head_sha, tip_sha],
                        "tree_oid": tree_oid,
                    },
                    0,
                )
                keep_staged = True
                return result

            message = f"chore(execplan): merge {task_id} into integration"
            signing = _git(["config", "--bool", "--get", "commit.gpgsign"], cwd=main_repo_root)
            if signing.returncode not in (0, 1):
                raise UsageError("could not read Git commit.gpgsign")
            sign_args = ["-S"] if signing.stdout == b"true\n" else []
            merge_sha = _git(
                ["commit-tree", tree_oid, "-p", head_sha, "-p", tip_sha, *sign_args, "-m", message],
                cwd=main_repo_root, check=True,
            ).stdout.decode("ascii").strip()
            problem = merge_problem()
            if problem:
                return _emit({"status": problem, "task_id": task_id}, 1)
            # Publish exactly the validated tree and parents. Hooks and live
            # index entries cannot change the immutable commit object.
            _git(
                ["update-ref", "-m", message, f"refs/heads/{cur_branch}", merge_sha, head_sha],
                cwd=main_repo_root, check=True,
            )
            if (
                not _owns_integration_merge(main_repo_root, cur_branch, merge_sha, tip_sha)
                or merge_index != _staged_index_entries(main_repo_root)
                or _git(["merge", "--quit"], cwd=main_repo_root).returncode != 0
            ):
                return _emit(
                    {"status": "merge_cleanup_required", "task_id": task_id, "merge_sha": merge_sha}, 1,
                )
            return _emit(
                {
                    "status": "merged",
                    "task_id": task_id,
                    "worker_tip": tip_sha,
                    "merge_sha": merge_sha,
                },
                0,
            )
        finally:
            if (
                merge_index is not None
                and not keep_staged
                and _owns_integration_merge(main_repo_root, cur_branch, head_sha, tip_sha)
                and merge_index == _staged_index_entries(main_repo_root)
            ):
                _git(["merge", "--abort"], cwd=main_repo_root, check=True)


def cmd_verify_milestone(args: argparse.Namespace) -> int:
    if args.mode == "read-only":
        raise UsageError("verify-milestone is blocked in --mode read-only")
    main_repo_root, plan_rel, head_sha, plan, errs = _load_integration_plan(args.plan)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    mid = args.milestone_id
    milestone = _find_by_id(plan["milestones"], mid)
    if milestone is None:
        return _emit({"status": "unknown_milestone", "milestone_id": mid}, 1)

    with _integration_lock(main_repo_root):
        cur_branch = _git_current_branch(main_repo_root)
        if cur_branch is None:
            return _emit({"status": "detached_head", "milestone_id": mid}, 1)
        branch_error = _integration_write_error(cur_branch, args.branch)
        if branch_error:
            return _emit(branch_error, 1)
        if _git_has_merge_head(main_repo_root):
            return _emit({"status": "pending_merge", "milestone_id": mid}, 1)
        if not _git_is_clean(main_repo_root):
            return _emit({"status": "dirty_integration", "milestone_id": mid}, 1)

        head_sha = _head_with_unchanged_plan(main_repo_root, plan_rel, head_sha)
        if head_sha is None:
            return _emit({"status": "plan_changed", "plan": plan_rel}, 1)

        # Verify prerequisite milestones are met
        waiting_on = _unmet_milestone_prerequisite(main_repo_root, head_sha, plan_rel, plan, milestone)
        if waiting_on is not None:
            return _emit(
                {
                    "status": "prerequisite_milestone_open",
                    "milestone_id": mid,
                    "waiting_on": waiting_on,
                },
                1,
            )

        # Parse and validate --record-json payloads first so pre-promotion manual approval can be detected
        decl_checks_by_id = {c["id"]: c for c in milestone["required_checks"]}
        recorded_external: dict[str, dict[str, Any]] = {}
        for raw_rec in args.record_json or []:
            obj = _loads_strict_json(raw_rec, "--record-json")
            if not isinstance(obj, dict):
                return _emit({"status": "invalid_record", "error": "--record-json must be a JSON object"}, 1)
            if not (RECORD_JSON_REQUIRED_KEYS <= obj.keys() <= RECORD_JSON_REQUIRED_KEYS | {"summary"}):
                return _emit(
                    {
                        "status": "invalid_record",
                        "error": f"--record-json requires {sorted(RECORD_JSON_REQUIRED_KEYS)} and allows summary",
                    },
                    1,
                )
            cid = obj["id"]
            if not isinstance(cid, str) or not ID_RE.fullmatch(cid):
                return _emit({"status": "invalid_record", "error": "id must be a valid check ID"}, 1)
            if cid in recorded_external:
                return _emit({"status": "invalid_record", "error": f"duplicate --record-json id {cid!r}"}, 1)
            decl = decl_checks_by_id.get(cid)
            if decl is None or decl["runner"] not in ("ci", "manual"):
                return _emit(
                    {
                        "status": "invalid_record",
                        "error": f"check {cid!r} is not a declared ci/manual check on milestone {mid}",
                    },
                    1,
                )
            if obj["outcome"] not in ("pass", "fail"):
                return _emit({"status": "invalid_record", "error": f"invalid outcome {obj['outcome']!r}"}, 1)
            if not _is_nonempty_str(obj["ref"]):
                return _emit({"status": "invalid_record", "error": "ref must be a non-empty string"}, 1)
            summary = obj.get("summary")
            if summary is not None and not isinstance(summary, str):
                return _emit({"status": "invalid_record", "error": "summary must be a string or null"}, 1)
            if not _is_full_sha(obj["tested_sha"]):
                return _emit({"status": "invalid_record", "error": "tested_sha must be a full commit SHA"}, 1)
            object_type = _git_object_type(main_repo_root, obj["tested_sha"])
            if object_type and object_type != b"commit":
                return _emit({"status": "invalid_record", "error": "tested_sha must identify a commit"}, 1)
            if not object_type or not _is_code_tree_equivalent(main_repo_root, plan_rel, plan, obj["tested_sha"], head_sha):
                return _emit(
                    {
                        "status": "stale_record_sha",
                        "milestone_id": mid,
                        "check_id": cid,
                        "record_tested_sha": obj["tested_sha"],
                        "head_sha": head_sha,
                    },
                    1,
                )
            recorded_external[cid] = {
                **obj,
                "summary": summary.strip() if summary and summary.strip() else f"external check: {obj['outcome']}",
            }

        # Verify member tasks (allow recording pre-promotion manual approval on promotion's own milestone)
        member_tasks = [t for t in plan["tasks"] if t["milestone"] == mid]
        task_receipts_map: dict[str, str] = {}
        missing_tasks: list[str] = []
        for t in member_tasks:
            trec, _ = _load_merged_task_receipt(main_repo_root, head_sha, plan_rel, t)
            if trec is None:
                missing_tasks.append(t["id"])
            else:
                task_receipts_map[t["id"]] = trec["tested_sha"]

        pre_promotion_approval = _allows_pre_promotion_record(
            plan, milestone, missing_tasks, set(recorded_external)
        )

        if missing_tasks and not pre_promotion_approval:
            return _emit(
                {
                    "status": "incomplete_tasks",
                    "milestone_id": mid,
                    "missing_tasks": missing_tasks,
                },
                1,
            )

        receipt_tested_sha = head_sha
        reused_checks = None
        if not pre_promotion_approval:
            existing_rec, _ = _load_milestone_receipt(main_repo_root, head_sha, plan_rel, plan, milestone)
            if (
                existing_rec is not None
                and not args.rerun_local
                and _is_code_tree_equivalent(main_repo_root, plan_rel, plan, existing_rec["tested_sha"], head_sha)
            ):
                existing_checks = {check["id"]: check for check in existing_rec["checks"]}
                if all(
                    existing_checks[decl["id"]].get("outcome") == "pass"
                    for decl in milestone["required_checks"]
                    if decl["runner"] == "local"
                ):
                    reused_checks = existing_checks
                    receipt_tested_sha = existing_rec["tested_sha"]

        final_checks = []
        for decl in milestone["required_checks"]:
            cid = decl["id"]
            if cid in recorded_external:
                record = recorded_external[cid]
                check = {
                    "id": cid,
                    "runner": decl["runner"],
                    "outcome": record["outcome"],
                    "tested_sha": record["tested_sha"],
                    "ref": record["ref"],
                    "summary": record["summary"],
                }
            elif reused_checks is not None:
                check = reused_checks[cid]
            elif decl["runner"] != "local":
                check = {
                    "id": cid,
                    "runner": decl["runner"],
                    "outcome": "pending",
                    "tested_sha": None,
                    "ref": None,
                    "summary": None,
                }
            elif pre_promotion_approval:
                check = {
                    "id": cid,
                    "runner": "local",
                    "cmd": decl["cmd"],
                    "outcome": "pending",
                    "exit_code": None,
                    "timed_out": False,
                    "summary": None,
                    "log_path": None,
                }
            else:
                check = _run_local_check(
                    decl, work_root=main_repo_root, slug=slug, owner_id=mid, expected_head=head_sha
                )
            final_checks.append(check)

        if any(check["runner"] == "local" and check["outcome"] == "fail" for check in final_checks):
            return _emit(
                {
                    "status": "checks_failed",
                    "milestone_id": mid,
                    "tested_sha": head_sha,
                    "checks": final_checks,
                    "committed": False,
                },
                1,
            )

        pending_checks = [c["id"] for c in final_checks if c["outcome"] == "pending"]
        failed_checks = [c["id"] for c in final_checks if c["outcome"] in ("fail", "failed")]
        m_status = "open" if pre_promotion_approval else ("met" if (not pending_checks and not failed_checks) else "open")

        receipt = {
            "schema_version": 1,
            "kind": "milestone",
            "milestone_id": mid,
            "tested_sha": receipt_tested_sha,
            "task_receipts": task_receipts_map,
            "checks": final_checks,
            "status": m_status,
            "pending_checks": pending_checks,
            "failed_checks": failed_checks,
            "recorded_at": _utc_now(),
        }

        m_rel = _milestone_receipt_rel(plan_rel, mid)
        m_abs = main_repo_root / m_rel
        if args.mode == "full" and _git_head_sha(main_repo_root) != head_sha:
            return _emit({"status": "head_moved", "milestone_id": mid}, 1)
        _atomic_write_json(m_abs, receipt, root=main_repo_root)

        committed = False
        receipt_commit: str | None = None
        if args.mode == "full":
            _git(["add", "--", m_rel], cwd=main_repo_root, check=True)
            diff_cached = _git(["diff", "--cached", "--quiet", "--", m_rel], cwd=main_repo_root)
            if diff_cached.returncode != 0:
                _git(["commit", "-m", f"chore(execplan): verify milestone {mid}", "--", m_rel], cwd=main_repo_root, check=True)
                committed = True
                receipt_commit = _git_head_sha(main_repo_root)

        exit_code = 1 if failed_checks else 0
        return _emit(
            {
                "status": m_status,
                "milestone_id": mid,
                "tested_sha": receipt_tested_sha,
                "pending_checks": pending_checks,
                "failed_checks": failed_checks,
                "receipt_path": m_rel,
                "committed": committed,
                "receipt_commit": receipt_commit,
                "reused_local": reused_checks is not None,
            },
            exit_code,
        )


def cmd_closeout(args: argparse.Namespace) -> int:
    main_repo_root, plan_rel, head_sha, plan, errs = _load_integration_plan(args.plan)
    if errs:
        return _emit_invalid_plan(plan_rel, errs)

    slug = plan["slug"]
    should_cleanup = args.mode == "full" and not args.keep_worktrees

    def _run_closeout() -> int:
        cur_branch = _git_current_branch(main_repo_root)
        if args.branch and cur_branch != args.branch:
            return _emit(
                {"status": "wrong_integration_branch", "expected": args.branch, "actual": cur_branch},
                1,
            )
        if _git_has_merge_head(main_repo_root) or not _git_is_clean(main_repo_root):
            return _emit({"status": "dirty_integration", "slug": slug}, 1)
        cur_head = _head_with_unchanged_plan(main_repo_root, plan_rel, head_sha)
        if cur_head is None:
            return _emit({"status": "plan_changed", "plan": plan_rel}, 1)
        blockers = _evaluate_closeout_blockers(main_repo_root, cur_head, plan_rel, plan)
        if blockers:
            return _emit({"status": "closeout_blocked", "slug": slug, "head_sha": cur_head, "blockers": blockers}, 1)

        remaining_worktrees: list[dict[str, Any]] = []
        if should_cleanup:
            ok, cleanup_payload = _cleanup_slug_worktrees(main_repo_root, slug, force=False)
            if not ok:
                return _emit(
                    {
                        "status": "closeout_cleanup_blocked",
                        "slug": slug,
                        "head_sha": cur_head,
                        "cleanup": cleanup_payload,
                    },
                    1,
                )
        else:
            _, remaining_worktrees = _list_plan_worktrees(main_repo_root, slug, cur_head)
            cleanup_payload = {
                "status": "skipped",
                "reason": f"mode={args.mode}" if args.mode != "full" else "keep_worktrees",
            }
        return _emit(
            {
                "status": "closed",
                "slug": slug,
                "branch": _git_current_branch(main_repo_root),
                "head_sha": cur_head,
                "cleanup": cleanup_payload,
                "remaining_worktrees": remaining_worktrees,
            },
            0,
        )

    if should_cleanup:
        with _integration_lock(main_repo_root):
            return _run_closeout()
    return _run_closeout()


def _build_parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    shared.add_argument("--plan", default=argparse.SUPPRESS, help="Repo-relative ExecPlan directory.")
    shared.add_argument(
        "--mode",
        choices=("read-only", "no-commit", "full"),
        default=argparse.SUPPRESS,
        help="Execution authorization mode (default: full).",
    )
    shared.add_argument("--branch", default=argparse.SUPPRESS, help="Optional integration branch name.")

    parser = argparse.ArgumentParser(
        prog="implement.py",
        description="Stateless-over-Git ExecPlan v1 implementation CLI.",
        epilog=(
            "Output formats:\n"
            "  Single JSON object on stdout for exits 0 and 1. Diagnostics for exit 2\n"
            "  are written to stderr with empty stdout.\n\n"
            "Exit statuses:\n"
            "  0    Command succeeded (including open milestone with pending external checks)\n"
            "  1    Domain, gate, validation, scope, conflict, or check failure\n"
            "  2    CLI usage error, malformed/duplicate-key JSON, unknown schema_version, Git or --mode error\n"
            "  130  Interrupted by SIGINT\n"
            "  143  Terminated by SIGTERM"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[shared],
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_front = sub.add_parser("frontier", parents=[shared], help="Diagnose ready tasks, merges, and milestones.", allow_abbrev=False)
    p_front.set_defaults(func=cmd_frontier)

    p_rebind = sub.add_parser(
        "rebind",
        parents=[shared],
        help="Append explicit proof accepting a revised plan contract without changing the original review range.",
        allow_abbrev=False,
    )
    p_rebind.add_argument("--target-sha", required=True, help="Full current integration HEAD SHA to accept.")
    p_rebind.add_argument("--confirm-target-sha", required=True,
                          help="Repeat the full target SHA as an explicit confirmation.")
    p_rebind.add_argument("--expect-head-sha", required=True,
                          help="Full current HEAD SHA used as a stale-state guard.")
    p_rebind.add_argument("--expect-fork-sha", required=True,
                          help="Full original fork SHA shown by frontier.")
    p_rebind.add_argument("--expect-contract-sha", required=True,
                          help="Full SHA-256 contract fingerprint shown by frontier.")
    p_rebind.add_argument("--expect-evidence-sha", required=True,
                          help="Baseline and proof history SHA-256 shown by frontier.")
    p_rebind.add_argument(
        "--accept-unsigned-history", action="store_true",
        help="Only checkpoint the reviewed history. Accept that unsigned local evidence may have been tampered with.",
    )
    p_rebind.set_defaults(func=cmd_rebind)

    p_wt = sub.add_parser("worktree", parents=[shared], help="Manage task worktrees.", allow_abbrev=False)
    wt_sub = p_wt.add_subparsers(dest="wt_command", required=True)

    p_wt_create = wt_sub.add_parser("create", parents=[shared], help="Create or reuse a task worktree.", allow_abbrev=False)
    p_wt_create.add_argument("task_id", help="Task ID to create worktree for.")
    p_wt_create.add_argument("--reset", action="store_true", help="Reset diverged/dirty worktree to integration HEAD.")
    worktree_location = p_wt_create.add_mutually_exclusive_group()
    worktree_location.add_argument("--worktree-root", type=Path, help="Persist this host-permitted absolute worker container.")
    worktree_location.add_argument("--desktop-worktrees", action="store_true", help="Persist the Codex Desktop worker container.")
    p_wt_create.add_argument("--start-execution", metavar="EXPECTED_SHA",
                             help="Confirm a verified fresh execution at this full integration commit SHA.")
    p_wt_create.set_defaults(func=cmd_worktree_create)

    p_wt_clean = wt_sub.add_parser("cleanup", parents=[shared], help="Clean up plan worker worktrees and branches.", allow_abbrev=False)
    p_wt_clean.add_argument("--force", action="store_true", help="Force removal of dirty or unmerged worktrees.")
    p_wt_clean.set_defaults(func=cmd_worktree_cleanup)

    p_hb = sub.add_parser("handback", parents=[shared], help="Run task checks and record handback receipt.", allow_abbrev=False)
    p_hb.add_argument("task_id", help="Task ID to hand back.")
    p_hb.set_defaults(func=cmd_handback)

    p_correction = sub.add_parser(
        "verify-correction", parents=[shared], help="Verify a correction without issuing a receipt.", allow_abbrev=False
    )
    p_correction.add_argument("task_id", help="Already merged task whose required checks will run.")
    p_correction.add_argument("--base", required=True, help="Full SHA of the clean integration tip.")
    p_correction.add_argument("--worktree", required=True, help="Root of the separate registered correction checkout.")
    p_correction.add_argument("--target", help="Full SHA of the committed correction in full mode.")
    p_correction.set_defaults(func=cmd_verify_correction)

    p_merge = sub.add_parser("merge", parents=[shared], help="Verify receipt, check staged write_scope, and merge task.", allow_abbrev=False)
    p_merge.add_argument("task_id", help="Task ID to merge into integration.")
    p_merge.set_defaults(func=cmd_merge)

    p_vm = sub.add_parser("verify-milestone", parents=[shared], help="Verify milestone checks and record receipt.", allow_abbrev=False)
    p_vm.add_argument("milestone_id", help="Milestone ID to verify.")
    p_vm.add_argument("--record-json", action="append", default=[], help="JSON payload recording a ci/manual check outcome.")
    p_vm.add_argument("--rerun-local", action="store_true", help="Force re-running local milestone checks.")
    p_vm.set_defaults(func=cmd_verify_milestone)

    p_close = sub.add_parser("closeout", parents=[shared], help="Verify all milestones and clean up worktrees.", allow_abbrev=False)
    p_close.add_argument("--keep-worktrees", action="store_true", help="Keep worker worktrees during closeout.")
    p_close.set_defaults(func=cmd_closeout)

    return parser


def main(argv: list[str] | None = None) -> int:
    _install_signal_handlers()
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
        if not hasattr(args, "plan") or not args.plan:
            raise UsageError("--plan is required")
        if not hasattr(args, "mode"):
            args.mode = "full"
        if not hasattr(args, "branch"):
            args.branch = None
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
