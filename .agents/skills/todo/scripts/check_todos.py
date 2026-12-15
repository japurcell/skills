#!/usr/bin/env python3
"""Read-only validation and lookup for the active and archived todo lists."""
from __future__ import annotations

import argparse
import errno
import json
import os
import re
import signal
import stat
import sys
from pathlib import Path
from typing import Any

_MAX_DECIMAL_DIGITS = 4000
_ACTIVE = Path("brain/todos.md")
_ARCHIVE = Path("brain/archive/todos.md")
_RECORD = re.compile(r"^(\d+)\.[ \t]+\[([ xX])\][ \t]+(\S.*)$")
_RECORD_LIKE = re.compile(r"^\d+[ \t]*[.)].*$")
_SECTION = re.compile(r"^##[ \t]+(.*?)(?:[ \t]+#+[ \t]*)?$")
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_MARKER = re.compile(r"^\s*next-id\s*:\s*([0-9]+)\s*$")


def _location(path: str, line: int | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"path": path}
    if line is not None:
        result["line"] = line
    return result


def _safe_open_available() -> bool:
    return (
        os.name == "posix"
        and hasattr(os, "O_NOFOLLOW")
        and hasattr(os, "O_DIRECTORY")
        and os.open in os.supports_dir_fd
        and os.stat in os.supports_dir_fd
        and os.stat in os.supports_follow_symlinks
    )


def _open_root_directory(root: Path) -> int:
    """Open the canonical root one component at a time without following links."""
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(os.path.sep, directory_flags)
    try:
        for component in root.parts[1:]:
            child = os.open(component, directory_flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _child_error_code(parent: int, name: str, directory: bool) -> str:
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return "missing_input"
    except OSError:
        return "inaccessible_input"
    if stat.S_ISLNK(info.st_mode):
        return "linked_input"
    if directory and not stat.S_ISDIR(info.st_mode):
        return "non_directory_parent"
    if not directory and not stat.S_ISREG(info.st_mode):
        return "non_regular_input"
    return "inaccessible_input"



class _WindowsEntryIssue(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _windows_extended_path(path: Path) -> str:
    value = os.path.abspath(os.fspath(path))
    if value.startswith("\\\\?\\"):
        return value
    if value.startswith("\\\\"):
        return "\\\\?\\UNC\\" + value[2:]
    return "\\\\?\\" + value


def _windows_open_entry(name: str, directory: bool, parent: int | None = None) -> tuple[int, Any]:
    """Open a Windows entry itself; relative opens stay bound to a pinned parent."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL

    if parent is None:
        flags = 0x00200000 | (0x02000000 if directory else 0)
        handle = kernel.CreateFileW(name, 0x80, 0x3, None, 3, flags, None)
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        handle_value = handle
    else:
        class UnicodeString(ctypes.Structure):
            _fields_ = (("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT), ("Buffer", wintypes.LPWSTR))

        class ObjectAttributes(ctypes.Structure):
            _fields_ = (
                ("Length", wintypes.ULONG),
                ("RootDirectory", wintypes.HANDLE),
                ("ObjectName", ctypes.POINTER(UnicodeString)),
                ("Attributes", wintypes.ULONG),
                ("SecurityDescriptor", wintypes.LPVOID),
                ("SecurityQualityOfService", wintypes.LPVOID),
            )

        class IoStatusBlock(ctypes.Structure):
            _fields_ = (("Status", ctypes.c_void_p), ("Information", ctypes.c_size_t))

        native = ctypes.WinDLL("ntdll")
        native.NtCreateFile.argtypes = (
            ctypes.POINTER(wintypes.HANDLE),
            wintypes.DWORD,
            ctypes.POINTER(ObjectAttributes),
            ctypes.POINTER(IoStatusBlock),
            wintypes.LPVOID,
            wintypes.ULONG,
            wintypes.ULONG,
            wintypes.ULONG,
            wintypes.ULONG,
            wintypes.LPVOID,
            wintypes.ULONG,
        )
        native.NtCreateFile.restype = wintypes.LONG
        native.RtlNtStatusToDosError.argtypes = (wintypes.LONG,)
        native.RtlNtStatusToDosError.restype = wintypes.ULONG
        encoded_name = name.encode("utf-16-le")
        text = UnicodeString(len(encoded_name), len(encoded_name) + 2, name)
        attributes = ObjectAttributes(ctypes.sizeof(ObjectAttributes), parent, ctypes.pointer(text), 0x1040, None, None)
        io_status = IoStatusBlock()
        opened = wintypes.HANDLE()
        options = 0x00204020 | (0x00000001 if directory else 0x00000040)
        result = native.NtCreateFile(
            ctypes.byref(opened),
            (0x80 if directory else 0x80000000) | 0x00100000,
            ctypes.byref(attributes),
            ctypes.byref(io_status),
            None,
            0,
            0x3,
            1,
            options,
            None,
            0,
        )
        if result < 0:
            if (result & 0xFFFFFFFF) == 0xC00000BA:  # STATUS_FILE_IS_A_DIRECTORY
                raise _WindowsEntryIssue("non_regular_input")
            error = native.RtlNtStatusToDosError(result)
            raise ctypes.WinError(error)
        handle_value = opened.value

    try:
        info = (ctypes.c_uint32 * 2)()
        if not kernel.GetFileInformationByHandleEx(handle_value, 9, info, ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        attributes = info[0]
        if attributes & 0x400:
            raise _WindowsEntryIssue("linked_input")
        if bool(attributes & 0x10) != directory:
            raise _WindowsEntryIssue("non_directory_parent" if directory else "non_regular_input")
        return int(handle_value), kernel.CloseHandle
    except BaseException:
        kernel.CloseHandle(handle_value)
        raise


def _windows_error_code(error: OSError, parent: bool) -> str:
    if error.errno == errno.ENOENT or getattr(error, "winerror", None) in (2, 3):
        return "missing_input"
    if getattr(error, "winerror", None) == 267:
        return "non_directory_parent" if parent else "non_regular_input"
    return "inaccessible_input"


def _read_windows_input(root: Path, relative: Path, optional: bool) -> tuple[str | None, list[dict[str, Any]], bool]:
    path_text = relative.as_posix()
    handles: list[tuple[int, Any]] = []
    try:
        root_path = Path(os.path.abspath(os.fspath(root)))
        parts = root_path.parts
        if not root_path.anchor:
            raise OSError("project root is not absolute")
        handle, close = _windows_open_entry(_windows_extended_path(Path(root_path.anchor)), True)
        handles.append((handle, close))
        for component in parts[1:]:
            handle, close = _windows_open_entry(component, True, parent=handles[-1][0])
            handles.append((handle, close))

        for component in relative.parts[:-1]:
            try:
                handle, close = _windows_open_entry(component, True, parent=handles[-1][0])
            except _WindowsEntryIssue as exc:
                return None, [{"code": exc.code, "locations": [_location(path_text)]}], False
            except OSError as exc:
                code = _windows_error_code(exc, True)
                if optional and code == "missing_input":
                    return None, [], True
                return None, [{"code": code, "locations": [_location(path_text)]}], False
            handles.append((handle, close))

        try:
            file_handle, close_file = _windows_open_entry(relative.parts[-1], False, parent=handles[-1][0])
        except _WindowsEntryIssue as exc:
            return None, [{"code": exc.code, "locations": [_location(path_text)]}], False
        except OSError as exc:
            code = _windows_error_code(exc, False)
            if optional and code == "missing_input":
                return None, [], True
            return None, [{"code": code, "locations": [_location(path_text)]}], False

        import msvcrt
        descriptor = None
        try:
            descriptor = msvcrt.open_osfhandle(file_handle, os.O_RDONLY | os.O_BINARY)
            file_handle = None
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                return None, [{"code": "non_regular_input", "locations": [_location(path_text)]}], False
            with os.fdopen(descriptor, "rb", closefd=True) as stream:
                descriptor = None
                raw = stream.read()
        finally:
            if descriptor is not None:
                os.close(descriptor)
            if file_handle is not None:
                close_file(file_handle)
        try:
            return raw.decode("utf-8", errors="strict"), [], True
        except UnicodeDecodeError:
            return None, [{"code": "invalid_utf8", "locations": [_location(path_text)]}], False
    except _WindowsEntryIssue as exc:
        code = "linked_root" if exc.code == "linked_input" else "invalid_root"
        return None, [{"code": code, "locations": [_location(path_text)]}], False
    except (OSError, RuntimeError, ValueError):
        return None, [{"code": "inaccessible_root", "locations": [_location(path_text)]}], False
    finally:
        for handle, close in reversed(handles):
            close(handle)

def _read_at_root(root_descriptor: int, relative: Path, optional: bool) -> tuple[bytes | None, str | None]:
    """Read a fixed relative file through no-follow directory descriptors."""
    parent = os.dup(root_descriptor)
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        for component in relative.parts[:-1]:
            try:
                child = os.open(component, directory_flags, dir_fd=parent)
            except OSError as exc:
                code = _child_error_code(parent, component, True)
                if optional and exc.errno == errno.ENOENT:
                    return None, None
                return None, code
            os.close(parent)
            parent = child

        leaf = relative.parts[-1]
        try:
            descriptor = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except OSError as exc:
            code = _child_error_code(parent, leaf, False)
            if optional and exc.errno == errno.ENOENT:
                return None, None
            return None, code
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                return None, "non_regular_input"
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                return stream.read(), None
        finally:
            os.close(descriptor)
    finally:
        os.close(parent)


def _read_input(root: Path, relative: Path, optional: bool) -> tuple[str | None, list[dict[str, Any]], bool]:
    """Read one fixed relative input without following linked components."""
    if os.name == "nt":
        return _read_windows_input(root, relative, optional)
    path_text = relative.as_posix()
    if not _safe_open_available():
        return None, [{"code": "safe_open_unavailable", "locations": [_location(path_text)]}], False
    try:
        if root.is_symlink():
            return None, [{"code": "linked_root", "locations": [_location(path_text)]}], False
        root_path = root.resolve(strict=True)
        if not root_path.is_dir():
            return None, [{"code": "invalid_root", "locations": [_location(path_text)]}], False
        root_descriptor = _open_root_directory(root_path)
    except (OSError, RuntimeError, ValueError):
        return None, [{"code": "inaccessible_root", "locations": [_location(path_text)]}], False

    try:
        raw, error_code = _read_at_root(root_descriptor, relative, optional)
    finally:
        os.close(root_descriptor)
    if error_code is not None:
        return None, [{"code": error_code, "locations": [_location(path_text)]}], False
    if raw is None:
        return None, [], True
    try:
        return raw.decode("utf-8", errors="strict"), [], True
    except UnicodeDecodeError:
        return None, [{"code": "invalid_utf8", "locations": [_location(path_text)]}], False


def _strip_comments(line: str, line_number: int, comment_state: dict[str, Any], comments: list[dict[str, Any]]) -> str:
    """Remove HTML comments while retaining line boundaries and marker contents."""
    output: list[str] = []
    position = 0
    if comment_state.get("open"):
        close = line.find("-->")
        if close < 0:
            comment_state["content"].append(line)
            return " " * len(line)
        comment_state["content"].append(line[:close])
        comments.append({"content": "\n".join(comment_state["content"]), "line": comment_state["line"]})
        comment_state.clear()
        output.append(" " * (close + 3))
        position = close + 3

    while position < len(line):
        opening = line.find("<!--", position)
        if opening < 0:
            output.append(line[position:])
            break
        output.append(line[position:opening])
        close = line.find("-->", opening + 4)
        if close < 0:
            comment_state.update({"open": True, "line": line_number, "content": [line[opening + 4:] ]})
            output.append(" " * (len(line) - opening))
            break
        comments.append({"content": line[opening + 4:close], "line": line_number})
        output.append(" " * (close + 3 - opening))
        position = close + 3
    return "".join(output)


def _fence_close(line: str, fence_char: str, fence_length: int) -> bool:
    return re.match(r"^ {0,3}" + re.escape(fence_char) + r"{" + str(fence_length) + r",}[ \t]*$", line) is not None


def _scan_text(path: str, text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool, list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    comments: list[dict[str, Any]] = []
    comment_state: dict[str, Any] = {}
    fence: tuple[str, int, int] | None = None
    section: str | None = None
    complete = True

    for line_number, raw_line in enumerate(text.splitlines(), 1):
        if fence is not None:
            char, length, _start = fence
            if _fence_close(raw_line, char, length):
                fence = None
            continue

        # An opening fence is syntax only outside HTML comments.
        opening_fence = None if comment_state.get("open") else _FENCE_OPEN.match(raw_line)
        if opening_fence:
            marker = opening_fence.group(1)
            if marker[0] != "`" or "`" not in opening_fence.group(2):
                fence = (marker[0], len(marker), line_number)
                continue

        line = _strip_comments(raw_line, line_number, comment_state, comments)
        section_match = _SECTION.match(line)
        if section_match:
            section = section_match.group(1).strip() or None
            continue

        record_match = _RECORD.match(line)
        if record_match:
            identifier_text = record_match.group(1)
            identifier = int(identifier_text) if len(identifier_text) <= _MAX_DECIMAL_DIGITS else 0
            if identifier > 0:
                records.append({
                    "path": path,
                    "section": section,
                    "line": line_number,
                    "id": identifier,
                    "checked": record_match.group(2).lower() == "x",
                })
                continue
        if _RECORD_LIKE.match(line):
            issues.append({"code": "malformed_record", "locations": [_location(path, line_number)]})
            complete = False

    if comment_state.get("open"):
        issues.append({"code": "unterminated_comment", "locations": [_location(path, comment_state["line"])]})
        complete = False
    if fence is not None:
        issues.append({"code": "unterminated_fence", "locations": [_location(path, fence[2])]})
        complete = False
    return records, comments, complete, issues


def _positive_decimal(value: str) -> int:
    if not re.fullmatch(r"[0-9]+", value) or len(value) > _MAX_DECIMAL_DIGITS:
        raise argparse.ArgumentTypeError("must be a positive decimal integer")
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive decimal integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive decimal integer")
    return number


def _build_result(root_value: str, requested_id: int | None) -> tuple[dict[str, Any], bool]:
    root = Path(root_value)
    issues: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    comments_by_path: dict[str, list[dict[str, Any]]] = {}
    complete = True

    for relative, optional in ((_ACTIVE, False), (_ARCHIVE, True)):
        path = relative.as_posix()
        text, read_issues, read_complete = _read_input(root, relative, optional)
        issues.extend(read_issues)
        if not read_complete:
            complete = False
            continue
        if text is None:
            comments_by_path[path] = []
            continue
        file_records, comments, file_complete, file_issues = _scan_text(path, text)
        records.extend(file_records)
        comments_by_path[path] = comments
        issues.extend(file_issues)
        complete = complete and file_complete

    grouped: dict[int, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(record["id"], []).append(record)
    for identifier, occurrences in grouped.items():
        if len(occurrences) > 1:
            issues.append({
                "code": "duplicate_id",
                "id": identifier,
                "locations": [_location(item["path"], item["line"]) for item in occurrences],
            })

    max_id = max((record["id"] for record in records), default=None)
    marker_comments = []
    for comment in comments_by_path.get(_ACTIVE.as_posix(), []):
        if re.match(r"^\s*next-id\b", comment["content"]):
            marker_comments.append(comment)

    next_id: int | None = None
    if not marker_comments:
        issues.append({"code": "missing_marker", "locations": [_location(_ACTIVE.as_posix())]})
    elif len(marker_comments) != 1:
        issues.append({
            "code": "marker_count",
            "count": len(marker_comments),
            "locations": [_location(_ACTIVE.as_posix(), item["line"]) for item in marker_comments],
        })
    else:
        match = _MARKER.fullmatch(marker_comments[0]["content"])
        marker_text = match.group(1) if match else ""
        if not match or len(marker_text) > _MAX_DECIMAL_DIGITS or int(marker_text) <= 0:
            issues.append({"code": "invalid_marker", "locations": [_location(_ACTIVE.as_posix(), marker_comments[0]["line"])]})
        else:
            next_id = int(match.group(1))
            if max_id is not None and next_id <= max_id:
                issues.append({
                    "code": "stale_marker",
                    "next_id": next_id,
                    "max_id": max_id,
                    "locations": [_location(_ACTIVE.as_posix(), marker_comments[0]["line"])],
                })

    lookup: str | None = None
    matches = records
    if requested_id is not None:
        matches = [record for record in records if record["id"] == requested_id]
        if not complete:
            lookup = "unknown"
        elif len(matches) == 1:
            lookup = "unique"
        elif len(matches) == 0:
            lookup = "missing"
        else:
            lookup = "ambiguous"

    result = {
        "complete": complete,
        "next_id": next_id,
        "max_id": max_id,
        "issues": issues,
        "lookup": lookup,
        "matches": matches,
    }
    if requested_id is not None:
        result["id"] = requested_id
    return result, complete


def _emit(result: dict[str, Any]) -> int:
    payload = (json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    try:
        sys.stdout.buffer.write(payload)
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except OSError:
            pass
        return 1
    return 0


def _exit_on_signal(signum: int, _frame: Any) -> None:
    raise SystemExit(128 + signum)


def main(argv: list[str] | None = None) -> int:
    signal.signal(signal.SIGINT, _exit_on_signal)
    signal.signal(signal.SIGTERM, _exit_on_signal)
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--root", required=True, metavar="PROJECT", help="project root containing brain/todos.md")
    parser.add_argument("--id", type=_positive_decimal, metavar="N", help="look up one positive todo ID")
    args = parser.parse_args(argv)

    result, complete = _build_result(args.root, args.id)
    output_status = _emit(result)
    if output_status:
        return output_status
    if args.id is not None:
        return 0 if result["lookup"] == "unique" else 1
    return 0 if not result["issues"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
