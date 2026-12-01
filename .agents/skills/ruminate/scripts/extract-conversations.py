#!/usr/bin/env python3
"""Extract user and assistant messages from Claude, Codex, and GitHub Copilot CLI conversation JSONL files.

Usage:
  extract-conversations.py <output-dir> --project PATH [options]
  extract-conversations.py <output-dir> --claude-dir DIR [--codex-dir DIR] [options]
  extract-conversations.py <output-dir> --codex-dir DIR [--claude-dir DIR] [options]
  extract-conversations.py <output-dir> --copilot-dir DIR [options]

Options:
  --claude-dir DIR   Claude project conversation directory (repeatable)
  --codex-dir DIR    Codex sessions root directory (repeatable, recursive)
  --copilot-dir DIR  GitHub Copilot CLI session-state root
  --cwd PATH         Include only conversations from this working directory
  --batches N        Requested batch count (automatic in project mode, otherwise 5)
  --from YYYY-MM-DD  Include conversations modified on or after this date
  --to YYYY-MM-DD    Include conversations modified on or before this date
  --min-size BYTES   Minimum file size in bytes (default: 500)

Date filters are composable:
  --from 2026-02-13 --to 2026-02-13   Exactly Feb 13
  --from 2026-02-13                    Feb 13 onwards
  --to 2026-02-13                      Up to and including Feb 13

Output:
  Project mode creates a private run directory and writes a single JSON object
  with accepted_count and ordered absolute manifest paths in manifests to stdout.
  Explicit-source legacy mode prints the output directory and uses this layout:
  <output-dir>/000_<provider>_<name>.txt  - extracted messages per conversation
  <output-dir>/batches/batch_0.txt ... batch_N.txt - file lists for each batch

Inputs are confined to ~/.claude/projects, ~/.codex/sessions, ~/.codex/archived_sessions,
and ~/.copilot/session-state. Output must
be below an existing private ruminate-* workspace in the platform temporary
directory. HOME, temporary configuration, and the trees must remain trusted
and stable; path checks do not prevent hostile concurrent ancestor swaps.
"""

import argparse
import json
import os
import re
import stat
import sys
import tempfile
import unicodedata
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable


class PathPolicyError(ValueError):
    pass


def literal_path(value: str) -> Path:
    if any(unicodedata.category(char) in {"Cc", "Zl", "Zp"} for char in value):
        raise PathPolicyError("paths must not contain control characters or line separators")
    path = Path(value)
    if ".." in path.parts:
        raise PathPolicyError("paths must not contain '..' components")
    return path.absolute()


def source_root(value: str, anchor: Path) -> str:
    path = literal_path(value)
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise PathPolicyError(f"input directory is unavailable: {path}") from exc
    if not resolved.is_relative_to(anchor):
        raise PathPolicyError(f"input directory must be within {anchor}")
    if not resolved.is_dir():
        raise PathPolicyError(f"input root must be a directory: {path}")
    return str(resolved)


def private_directory(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise PathPolicyError(f"output directory must be a real directory, not a symlink: {path}")
    if os.name == "nt":
        windows_private_object(path)
    elif info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PathPolicyError(f"output directory must be owned by this user and private (mode 700): {path}")


def windows_private_object(path: Path, descriptor_handle: int | None = None) -> None:
    # Windows inherits DACLs, and its stat mode bits do not describe privacy.
    # Accept only ordinary allow ACEs for the current user, SYSTEM, and local
    # administrators, and OWNER RIGHTS after verifying ownership. An
    # inherit-only CREATOR OWNER ACE is safe for new children.
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    pointer = ctypes.c_void_p
    dword = wintypes.DWORD
    advapi.GetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, dword, dword,
                                            ctypes.POINTER(pointer), pointer,
                                            ctypes.POINTER(pointer), pointer,
                                            ctypes.POINTER(pointer)]
    advapi.GetNamedSecurityInfoW.restype = dword
    advapi.GetSecurityInfo.argtypes = [pointer, dword, dword, ctypes.POINTER(pointer), pointer,
                                       ctypes.POINTER(pointer), pointer, ctypes.POINTER(pointer)]
    advapi.GetSecurityInfo.restype = dword
    advapi.OpenProcessToken.argtypes = [pointer, dword, ctypes.POINTER(pointer)]
    advapi.GetTokenInformation.argtypes = [pointer, dword, pointer, dword, ctypes.POINTER(dword)]
    advapi.EqualSid.argtypes = [pointer, pointer]
    advapi.CreateWellKnownSid.argtypes = [dword, pointer, pointer, ctypes.POINTER(dword)]
    advapi.GetAce.argtypes = [pointer, dword, ctypes.POINTER(pointer)]
    kernel.GetCurrentProcess.restype = pointer
    kernel.CloseHandle.argtypes = [pointer]
    kernel.LocalFree.argtypes = [pointer]
    kernel.LocalFree.restype = pointer

    owner, acl, descriptor, token = pointer(), pointer(), pointer(), pointer()
    if descriptor_handle is None:
        error = advapi.GetNamedSecurityInfoW(str(path), 1, 5, ctypes.byref(owner), None,
                                            ctypes.byref(acl), None, ctypes.byref(descriptor))
    else:
        error = advapi.GetSecurityInfo(descriptor_handle, 1, 5, ctypes.byref(owner), None,
                                       ctypes.byref(acl), None, ctypes.byref(descriptor))
    if error:
        raise OSError(error, "cannot inspect output security", str(path))
    try:
        if not acl or not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
            raise PathPolicyError(f"output must have a private Windows ACL: {path}")
        size = dword()
        advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
        if not size.value:
            raise ctypes.WinError(ctypes.get_last_error())
        user = ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, 1, user, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        user_sid = ctypes.cast(user, ctypes.POINTER(pointer))[0]
        if not advapi.EqualSid(owner, user_sid):
            raise PathPolicyError(f"output must be owned by this user and private: {path}")
        trusted = [user_sid]
        sid_buffers = []
        for sid_type in (22, 26, 71, 3):  # SYSTEM, Administrators, Owner Rights, Creator Owner
            sid = ctypes.create_string_buffer(68)
            sid_size = dword(len(sid))
            if not advapi.CreateWellKnownSid(sid_type, None, sid, ctypes.byref(sid_size)):
                raise ctypes.WinError(ctypes.get_last_error())
            sid_buffers.append(sid)
        trusted.extend(ctypes.cast(sid, pointer) for sid in sid_buffers[:3])
        creator = ctypes.cast(sid_buffers[3], pointer)
        # ACL header: revision, reserved, size, ACE count, reserved.
        ace_count = ctypes.c_ushort.from_address(acl.value + 4).value
        for index in range(ace_count):
            ace = pointer()
            if not advapi.GetAce(acl, index, ctypes.byref(ace)):
                raise ctypes.WinError(ctypes.get_last_error())
            ace_type = ctypes.c_ubyte.from_address(ace.value).value
            flags = ctypes.c_ubyte.from_address(ace.value + 1).value
            if ace_type == 1:  # Deny ACE cannot broaden access.
                continue
            if ace_type != 0:
                raise PathPolicyError(f"output must have a private Windows ACL: {path}")
            sid = pointer(ace.value + 8)
            if not (any(advapi.EqualSid(sid, allowed) for allowed in trusted)
                    or flags & 0x08 and advapi.EqualSid(sid, creator)):
                raise PathPolicyError(f"output must have a private Windows ACL: {path}")
    finally:
        if token:
            kernel.CloseHandle(token)
        kernel.LocalFree(descriptor)


def output_parts(path: Path, workspace: Path) -> tuple[str, ...]:
    if not path.resolve().is_relative_to(workspace):
        raise PathPolicyError(f"output path escapes workspace: {path}")
    parts = path.relative_to(workspace).parts
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetVolumePathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        kernel.GetVolumeInformationW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
                                                ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                                                ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
        volume = ctypes.create_unicode_buffer(32768)
        limit = wintypes.DWORD()
        if (not kernel.GetVolumePathNameW(str(workspace), volume, len(volume))
                or not kernel.GetVolumeInformationW(volume, None, 0, None,
                                                     ctypes.byref(limit), None, None, 0)):
            raise ctypes.WinError(ctypes.get_last_error())
        too_long = any(len(part.encode("utf-16-le")) // 2 > limit.value for part in parts)
    else:
        name_max = os.pathconf(workspace, "PC_NAME_MAX")
        too_long = name_max > 0 and any(len(os.fsencode(part)) > name_max for part in parts)
    if too_long:
        raise PathPolicyError("output component exceeds the filesystem name limit")
    return parts


def output_directory(path: Path, workspace: Path) -> None:
    current = workspace
    for part in output_parts(path, workspace):
        current /= part
        try:
            private_directory(current)
        except FileNotFoundError:
            continue


def output_root(value: str) -> tuple[Path, Path]:
    path = literal_path(value)
    temp = Path(tempfile.gettempdir())
    anchor = temp.resolve(strict=True)
    if not path.resolve().is_relative_to(anchor):
        raise PathPolicyError("output must be below a private ruminate-* workspace in the platform temporary directory")
    if path.is_relative_to(temp):
        relative = path.relative_to(temp)
    elif path.is_relative_to(anchor):
        relative = path.relative_to(anchor)
    else:
        raise PathPolicyError("output must not use a symlink to the temporary directory")
    if len(relative.parts) < 2 or not relative.parts[0].startswith("ruminate-"):
        raise PathPolicyError("output must be a strict descendant of a ruminate-* workspace")
    workspace = anchor / relative.parts[0]
    try:
        private_directory(workspace)
    except FileNotFoundError as exc:
        raise PathPolicyError("the private ruminate-* workspace must already exist") from exc
    output = anchor / relative
    output_directory(output, workspace)
    return output, workspace


def make_output_directory(path: Path, workspace: Path) -> None:
    output_directory(path, workspace)
    current = workspace
    for part in path.relative_to(workspace).parts:
        current /= part
        current.mkdir(mode=0o700, exist_ok=True)


def output_file(path: Path, workspace: Path) -> None:
    output_directory(path.parent, workspace)
    output_parts(path, workspace)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise PathPolicyError(f"output must be a regular, non-symlink file with one link: {path}")
    if os.name == "nt":
        windows_private_object(path)


def write_output(path: Path, content: str, workspace: Path) -> None:
    output_file(path, workspace)
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise PathPolicyError(f"output must be a regular file with one link: {path}")
        if os.name == "nt":
            import msvcrt
            windows_private_object(path, msvcrt.get_osfhandle(descriptor))
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = -1
            handle.truncate(0)
            handle.write(content)
    finally:
        if descriptor != -1:
            os.close(descriptor)


def file_mod_date(fpath: str) -> date:
    """Return the modification date of a file."""
    return datetime.fromtimestamp(os.path.getmtime(fpath)).date()


def _extract_texts(content: Any, accepts_type: Callable[[Any], bool]) -> list[str]:
    texts: list[str] = []
    if isinstance(content, str):
        texts.append(content)
        return texts
    if not isinstance(content, list):
        return texts

    for item in content:
        if not isinstance(item, dict):
            continue
        if accepts_type(item.get("type")) and isinstance(item.get("text"), str):
            texts.append(item["text"])
    return texts


def extract_claude_texts(content: Any) -> list[str]:
    return _extract_texts(content, lambda item_type: item_type == "text")


def extract_codex_texts(content: Any) -> list[str]:
    return _extract_texts(content, lambda item_type: item_type in {"input_text", "output_text", "text"})


def append_message(messages: list[str], role: str, text: str) -> None:
    clean = text.strip()
    if not clean or len(clean) <= 10:
        return
    if clean.startswith("<system-reminder>") and clean.endswith("</system-reminder>"):
        return
    if role == "user":
        messages.append(f"[USER]: {text[:3000]}")
        return
    if role == "assistant":
        messages.append(f"[ASSISTANT]: {text[:800]}")


def extract_messages(fpath: str, root: Path, *, copilot: bool) -> tuple[str, str, str, list[str]]:
    """Return the provider, cwd, Codex session ID (when present), and messages."""
    provider = "unknown"
    cwd = ""
    session_id = ""
    messages: list[str] = []

    checked = contained_source(Path(fpath), root)
    with open(checked, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue
            if not isinstance(entry, dict):
                continue

            entry_type = entry.get("type", "")

            if copilot:
                data = entry.get("data")
                if not isinstance(data, dict) or entry.get("agentId"):
                    continue
                if entry_type == "session.start" and not cwd:
                    context = data.get("context")
                    if isinstance(context, dict) and isinstance(context.get("cwd"), str):
                        cwd = context["cwd"]
                elif entry_type in ("user.message", "assistant.message"):
                    role = entry_type.split(".")[0]
                    content = data.get("content")
                    if role == "user" and data.get("source") not in (None, "user"):
                        continue
                    if isinstance(content, str):
                        append_message(messages, role, content)
                continue

            if isinstance(entry.get("cwd"), str) and not cwd:
                cwd = entry["cwd"]
                provider = "claude"

            if entry_type == "session_meta":
                payload = entry.get("payload")
                if isinstance(payload, dict):
                    provider = "codex"
                    if isinstance(payload.get("id"), str) and not session_id:
                        session_id = payload["id"]
                    if isinstance(payload.get("cwd"), str) and not cwd:
                        cwd = payload["cwd"]
                continue

            if entry_type in {"user", "assistant"}:
                provider = "claude"
                if entry_type == "user" and entry.get("isMeta"):
                    continue
                msg = entry.get("message")
                if not isinstance(msg, dict):
                    continue
                for text in extract_claude_texts(msg.get("content", "")):
                    append_message(messages, entry_type, text)
                continue

            if entry_type != "response_item":
                continue

            payload = entry.get("payload")
            if not isinstance(payload, dict):
                continue
            if payload.get("type") != "message":
                continue

            role = payload.get("role", "")
            if role not in {"user", "assistant"}:
                continue
            provider = "codex"
            for text in extract_codex_texts(payload.get("content", "")):
                append_message(messages, role, text)

    return "copilot" if copilot else provider, cwd, session_id, messages


def contained_source(path: Path, root: Path) -> Path:
    literal_path(str(path))
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise PathPolicyError(f"source is unavailable: {path}") from exc
    if not resolved.is_relative_to(root):
        raise PathPolicyError(f"source escapes input directory: {path}")
    literal_path(str(resolved))
    return resolved


def discover_files(claude_dirs: list[str], codex_dirs: list[str]) -> dict[str, Path]:
    files: dict[str, Path] = {}

    def visit(directory: Path, root: Path, recursive: bool) -> None:
        directories: list[Path] = []
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                path = Path(entry.path)
                resolved = contained_source(path, root)
                if resolved.is_dir():
                    if recursive and not entry.is_symlink():
                        directories.append(resolved)
                elif entry.name.endswith(".jsonl"):
                    if not resolved.is_file():
                        raise PathPolicyError(f"source must be a regular file: {path}")
                    files.setdefault(str(resolved), root)
        # Match glob's immediate-files-first order when modification times tie.
        for child in directories:
            visit(child, root, recursive)

    for roots, recursive in ((claude_dirs, False), (codex_dirs, True)):
        for root in roots:
            visit(Path(root), Path(root), recursive)
    return files


def batches(files: list[str], requested: int | None, *, project: bool) -> Iterator[list[str]]:
    if not files:
        return
    if project:
        automatic_count = min(10, max(2, (len(files) + 19) // 20))
        count = min(len(files), requested or automatic_count)
        size, remainder = divmod(len(files), count)
        start = 0
        for index in range(count):
            end = start + size + (index < remainder)
            yield files[start:end]
            start = end
    else:
        count = requested or 5
        size = (len(files) + count - 1) // count
        for start in range(0, len(files), size):
            yield files[start:start + size]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Extract messages from Claude, Codex, and GitHub Copilot CLI conversation JSONL files."
    )
    parser.add_argument(
        "output_dir", help="Output below a private ruminate-* workspace in the platform temporary directory",
    )
    parser.add_argument(
        "--claude-dir", action="append", default=[],
        help="Literal directory beneath ~/.claude/projects (nonrecursive)",
    )
    parser.add_argument(
        "--codex-dir", action="append", default=[],
        help="Literal directory within ~/.codex/sessions or ~/.codex/archived_sessions (recursive)",
    )
    parser.add_argument("--copilot-dir", help="GitHub Copilot CLI history root (~/.copilot/session-state)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--project", metavar="PATH", help="Discover this project's conversations and print JSON")
    mode.add_argument("--cwd", help="Only include conversations where detected cwd matches this path")
    parser.add_argument("--batches", type=int, help="Requested batch count (automatic with --project, otherwise 5)")
    parser.add_argument(
        "--from",
        dest="from_date",
        type=date.fromisoformat,
        help="Include conversations modified on or after this date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--to",
        dest="to_date",
        type=date.fromisoformat,
        help="Include conversations modified on or before this date (YYYY-MM-DD)",
    )
    parser.add_argument("--min-size", type=int, default=500, help="Minimum file size in bytes (default: 500)")
    args = parser.parse_args()

    if args.project is None and not args.claude_dir and not args.codex_dir and args.copilot_dir is None:
        parser.error("at least one input source is required (--claude-dir, --codex-dir, or --copilot-dir)")
    if args.batches is not None and args.batches <= 0:
        parser.error("--batches must be positive")
    if args.min_size < 0:
        parser.error("--min-size must be nonnegative")
    if args.from_date and args.to_date and args.from_date > args.to_date:
        parser.error("--from must be on or before --to")

    try:
        run(args)
    except PathPolicyError as exc:
        parser.error(str(exc))
    except OSError as exc:
        parser.exit(1, f"{parser.prog}: error: I/O failure: {exc}\n")


def run(args: argparse.Namespace) -> None:
    home = Path.home().resolve()
    claude_root = home / ".claude/projects"
    codex_root = home / ".codex/sessions"
    archive_root = home / ".codex/archived_sessions"
    copilot_root = home / ".copilot/session-state"
    claude_sources, codex_sources, copilot_source = args.claude_dir, args.codex_dir, args.copilot_dir
    if args.project is not None and not claude_sources and not codex_sources and copilot_source is None:
        project_path = Path(args.project).resolve().as_posix()
        slugs = (re.sub(r"[^a-zA-Z0-9]", "-", project_path),
                 project_path.replace("/", "-").replace(":", "-"))
        candidates = [claude_root / slug for slug in dict.fromkeys(slugs)]
        claude_sources = [str(p) for p in candidates if os.path.lexists(p)]
        codex_sources = [str(p) for p in (codex_root, archive_root) if os.path.lexists(p)]
        copilot_source = str(copilot_root) if os.path.lexists(copilot_root) else None
    claude_dirs = [source_root(root, claude_root) for root in claude_sources]
    codex_dirs = []
    for root in codex_sources:
        anchor = archive_root if literal_path(root).is_relative_to(archive_root) else codex_root
        codex_dirs.append(source_root(root, anchor))
    output, workspace = output_root(args.output_dir)
    sources = discover_files(claude_dirs, codex_dirs)

    if copilot_source is not None:
        root = Path(source_root(copilot_source, copilot_root))
        if root != copilot_root:
            raise PathPolicyError(f"expected Copilot session-state root: {copilot_root}")
        for session in root.iterdir():
            if session.name.startswith(".") or session.is_symlink() or not session.is_dir():
                continue
            history = session / "events.jsonl"
            if history.exists() or history.is_symlink():
                source = contained_source(history, root)
                if not source.is_file():
                    raise PathPolicyError(f"source must be a regular file: {history}")
                sources[str(source)] = root

    files = []
    for fpath in sources:
        if os.path.getsize(fpath) < args.min_size:
            continue
        if args.from_date or args.to_date:
            mod = file_mod_date(fpath)
            if args.from_date and mod < args.from_date:
                continue
            if args.to_date and mod > args.to_date:
                continue
        files.append(fpath)

    files.sort(key=os.path.getmtime, reverse=True)

    date_desc = ""
    if args.from_date and args.to_date:
        date_desc = f" (from {args.from_date} to {args.to_date})"
    elif args.from_date:
        date_desc = f" (from {args.from_date})"
    elif args.to_date:
        date_desc = f" (to {args.to_date})"
    print(f"Found {len(files)} candidate conversations{date_desc}", file=sys.stderr)

    project = args.project is not None
    target_cwd = args.project if project else args.cwd
    if project:
        make_output_directory(output, workspace)
        output = Path(tempfile.mkdtemp(prefix="run-", dir=output))
        private_directory(output)

    extracted: list[str] = []
    seen_codex_ids: set[str] = set()
    outputs: list[tuple[Path, str]] = []
    provider_counts: dict[str, int] = {"claude": 0, "codex": 0, "unknown": 0}

    for idx, fpath in enumerate(files):
        provider, cwd, session_id, messages = extract_messages(
            fpath, sources[fpath], copilot=sources[fpath] == copilot_root)
        if target_cwd is not None and (not cwd or os.path.realpath(cwd) != os.path.realpath(target_cwd)):
            continue
        if not messages:
            continue
        if provider == "codex" and session_id:
            if session_id in seen_codex_ids:
                continue
            seen_codex_ids.add(session_id)

        provider_counts[provider] = provider_counts.get(provider, 0) + 1
        path = Path(fpath)
        fname = path.parent.name if provider == "copilot" else path.name.replace(".jsonl", "")
        destination = output / f"{idx:03d}_{provider}_{fname}.txt"
        output_file(destination, workspace)
        content = f"[PROVIDER]: {provider}\n"
        if cwd:
            content += f"[CWD]: {cwd}\n"
        content += f"[SOURCE_FILE]: {fpath}\n\n" + "\n\n".join(messages) + "\n"
        outputs.append((destination, content))
        extracted.append(str(destination) if project else f"{args.output_dir}/{destination.name}")

    batch_dir = output / "batches"
    output_directory(batch_dir, workspace)
    manifests: list[tuple[Path, list[str]]] = []
    for b, batch_files in enumerate(batches(extracted, args.batches, project=project)):
        manifest = batch_dir / f"batch_{b}.txt"
        output_file(manifest, workspace)
        manifests.append((manifest, batch_files))

    make_output_directory(output, workspace)
    make_output_directory(batch_dir, workspace)
    for destination, content in outputs:
        write_output(destination, content, workspace)

    print(
        "Extracted "
        f"{len(extracted)} conversations with content "
        f"(claude={provider_counts.get('claude', 0)}, "
        f"codex={provider_counts.get('codex', 0)}, "
        + (f"copilot={provider_counts.get('copilot', 0)}, " if copilot_source is not None else "")
        + f"unknown={provider_counts.get('unknown', 0)})",
        file=sys.stderr,
    )

    for b, (manifest, batch_files) in enumerate(manifests):
        write_output(manifest, "\n".join(batch_files) + "\n", workspace)
        print(f"Batch {b}: {len(batch_files)} conversations", file=sys.stderr)

    if project:
        print(json.dumps({"accepted_count": len(extracted), "manifests": [str(path) for path, _ in manifests]}))
    else:
        print(args.output_dir)


if __name__ == "__main__":
    main()
