#!/usr/bin/env python3
"""Resolve and safely publish agent-authored papercuts backlogs."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import errno
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import stat
import sys
import time
from typing import Iterator


HELP = """\
Resolve, snapshot, or publish a skill-feedback backlog without prompting.
Python 3.9+ is required; there are no external dependencies.

Settings: $XDG_CONFIG_HOME/papercuts/settings.json, or
~/.config/papercuts/settings.json when XDG_CONFIG_HOME is unset. The file is
UTF-8 JSON with exactly one key: {"backlog": "/absolute/path/to/file"}.
XDG_CONFIG_HOME must be absolute. Settings are written atomically in a
user-owned directory that is not writable by other users.

Without settings, inspect ~/skills and directories one or two levels below
~/dev, ~/src, ~/projects, ~/code, and ~/workspace. A candidate must be a
non-symlink repository root with .git, skills/default, and brain/todos.md;
the backlog must be an existing readable and writable regular file. Discovery
does not follow symlinked directories. A unique candidate is selected; zero or
multiple candidates require user input. An existing but unavailable saved
path is never replaced by discovery.

With --set, provide a user-confirmed absolute or ~/ path to an existing readable
and writable regular file. Its canonical path is saved; --set requires
--mode write. A saved path that later resolves elsewhere is unavailable.
Read-only mode never creates or modifies settings. Write mode saves a unique
discovery or a valid --set path; an existing saved path is not rewritten
unless --set explicitly replaces it. Invalid settings are never overwritten.
Write mode uses permanent settings.lock and recoverable settings.pending files
in the settings directory. Historical .settings-* files are left untouched and
reported in the optional warnings JSON field. Writes require POSIX ownership,
permission and no-follow checks; unsupported platforms fail closed.

snapshot --path PATH reads an existing regular UTF-8 backlog without writes.
PATH must be absolute, with no symlink components or hardlinks. The text
preserves BOM and line endings; sha256 hashes the original bytes.

apply --path PATH --expected-sha256 HASH --replacement FILE --mode write
publishes the existing UTF-8 proposal FILE exactly, without interpreting
Markdown. --mode defaults to read-only; apply requires explicit write.
HASH is the 64 lowercase hexadecimal SHA-256 from snapshot. A permanent
.NAME.papercuts.lock and recoverable .NAME.papercuts.pending are written
beside the backlog; the proposal and both sidecars require authorization.
The backlog's permission bits are preserved. Unsafe paths and unsupported
locking or ownership checks fail closed. Locks time out after five seconds.
Native Windows mutation currently fails closed because safe ownership and
no-follow filesystem checks are unavailable, even though a locking branch
exists. Only cooperating writers on supported local filesystems are coordinated;
other editors can race this operation.

On exit 0 or 1 stdout contains one JSON object and stderr is empty:
  resolved: {"status":"resolved","path":"...","source":"saved|discovered|provided"}
  needs_input: {"status":"needs_input","candidates":["..."]}
  unavailable: {"status":"unavailable","path":"...","message":"..."}
  snapshot: {"status":"snapshot","path":"...","sha256":"...","text":"..."}
  written or unchanged: {"status":"written|unchanged","path":"...","sha256":"..."}
  conflict: {"status":"conflict","path":"...","sha256":"..."}
Exit 0 means resolved, snapshot, written, or unchanged; exit 1 means
conflict, user input, or an unavailable resource.
Exit 2 means invalid usage, malformed settings, or an unsafe settings path:
stdout is empty and stderr contains a diagnostic. Exit 130/143 indicates
SIGINT/SIGTERM; exit 141 indicates a closed output pipe. No input is read
from stdin.

On conflict, snapshot again and regenerate the proposal from current text.
If publication may have succeeded or output was lost, snapshot first: if the
bytes match the proposal, it was published; otherwise regenerate. Retrying
the identical proposal is safe and reports unchanged.

Examples:
  python3 backlog.py resolve --mode write
  python3 backlog.py resolve --mode write --set "/absolute/path/feedback.md"
  python3 backlog.py resolve
  python3 backlog.py snapshot --path "/absolute/path/feedback.md"
  python3 backlog.py apply --path "/absolute/path/feedback.md" --expected-sha256 HASH --replacement proposal.md --mode write
"""


class UsageError(Exception):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    resolve = commands.add_parser(
        "resolve", description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False, help="resolve or configure the global backlog",
    )
    resolve.add_argument("--mode", choices=("read-only", "write"), default="read-only",
                         help="read-only (default), or write settings when needed")
    resolve.add_argument("--set", metavar="PATH", help="save a user-confirmed backlog path")
    snapshot = commands.add_parser(
        "snapshot", description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False, help="read exact backlog text and its SHA-256",
    )
    snapshot.add_argument("--path", required=True, metavar="PATH", help="absolute backlog path")
    apply = commands.add_parser(
        "apply", description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False, help="publish a proposal if the snapshot is current",
    )
    apply.add_argument("--path", required=True, metavar="PATH", help="absolute backlog path")
    apply.add_argument("--expected-sha256", required=True, metavar="HASH",
                       help="64 lowercase hexadecimal snapshot digest")
    apply.add_argument("--replacement", required=True, metavar="FILE", help="existing UTF-8 proposal")
    apply.add_argument("--mode", choices=("read-only", "write"), default="read-only",
                       help="read-only (default); write explicitly authorizes publication")
    return parser.parse_args()


def settings_path() -> Path:
    value = os.environ.get("XDG_CONFIG_HOME")
    try:
        root = Path(value) if value else Path.home() / ".config"
    except RuntimeError as exc:
        raise UsageError(f"cannot determine home directory: {exc}") from exc
    if not root.is_absolute():
        raise UsageError("XDG_CONFIG_HOME must be an absolute path")
    try:
        return root.absolute() / "papercuts" / "settings.json"
    except RuntimeError as exc:
        raise UsageError(f"cannot resolve settings directory: {exc}") from exc


def check_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise UsageError(f"settings directory is not a real directory: {path}")
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        raise UsageError(f"settings directory is not owned by the current user: {path}")
    if os.name == "posix" and info.st_mode & 0o022:
        raise UsageError(f"settings directory is writable by other users: {path}")


def check_settings_location(path: Path) -> None:
    for component in reversed(path.parent.parents):
        if component.is_symlink():
            raise UsageError(f"settings directory is a symlink: {component}")
    for directory in (path.parent.parent, path.parent):
        try:
            info = directory.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise UsageError(f"settings directory is a symlink: {directory}")
        check_directory(directory)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode):
        raise UsageError(f"settings file is a symlink: {path}")


def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise UsageError(f"duplicate settings key: {key}")
        result[key] = value
    return result


def read_settings(path: Path) -> str | None:
    check_settings_location(path)
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise UsageError("settings file must be a regular file")
            if info.st_nlink != 1:
                raise UsageError("settings file must not have multiple links")
            if hasattr(os, "getuid") and info.st_uid != os.getuid():
                raise UsageError("settings file is not owned by the current user")
            if os.name == "posix" and info.st_mode & 0o022:
                raise UsageError("settings file is writable by other users")
            data = stream.read(65537)
        if len(data) > 65536:
            raise UsageError("settings file exceeds 64 KiB")
        settings = json.loads(data.decode("utf-8"), object_pairs_hook=unique_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise UsageError(f"invalid settings JSON: {exc}") from exc
    if (not isinstance(settings, dict) or set(settings) != {"backlog"}
            or not isinstance(settings["backlog"], str)
            or not Path(settings["backlog"]).is_absolute()
            or "\0" in settings["backlog"]):
        raise UsageError("settings must contain only an absolute string backlog path")
    return settings["backlog"]


def canonical_backlog(value: str, *, saved: bool = False) -> Path:
    if "\0" in value:
        raise UsageError("backlog path contains a null character")
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise UsageError("backlog path must be absolute or start with ~/")
    resolved = path.resolve(strict=True)
    if saved and resolved != path:
        raise OSError("saved backlog path now resolves to a different location")
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise OSError("backlog is not a regular file")
    flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(resolved, flags), "r+b") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError("backlog is not a regular file")
    return resolved


def child_directories(parent: Path) -> list[Path]:
    if parent.is_symlink() or not parent.is_dir():
        return []
    try:
        return sorted(item for item in parent.iterdir() if not item.is_symlink() and item.is_dir())
    except OSError:
        return []


def discover() -> list[str]:
    home = Path.home()
    roots = [home / "skills"]
    for name in ("dev", "src", "projects", "code", "workspace"):
        first = child_directories(home / name)
        roots.extend(first)
        for directory in first:
            roots.extend(child_directories(directory))
    found = set()
    for root in roots:
        marker = root / ".git"
        backlog = root / "brain" / "todos.md"
        if (root.is_symlink() or marker.is_symlink()
                or not (marker.is_dir() or marker.is_file())
                or not (root / "skills" / "default").is_dir()):
            continue
        try:
            path = canonical_backlog(str(backlog))
            if root.resolve() in path.parents:
                found.add(str(path))
        except (OSError, RuntimeError):
            continue
    return sorted(found)


def sidecar(path: Path, kind: str) -> Path:
    try:
        settings = settings_path()
    except UsageError:
        settings = None
    if path == settings:
        return path.with_name("settings." + kind)
    return path.with_name(f".{path.name}.papercuts.{kind}")


def safe_file(info: os.stat_result, path: Path, *, private: bool = True) -> None:
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError(errno.EINVAL, "file must be regular and have one link", str(path))
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        raise OSError(errno.EPERM, "file is not owned by the current user", str(path))
    if os.name == "posix" and info.st_mode & (0o077 if private else 0o022):
        raise OSError(errno.EPERM, "unsafe file permissions", str(path))


def safe_parent(path: Path) -> None:
    if not path.is_absolute() or path.name in ("", ".", "..") or ".." in path.parts:
        raise UsageError("target path must be absolute and normalized")
    if os.name != "posix" or not all(hasattr(os, name) for name in
                                     ("getuid", "O_NOFOLLOW", "O_DIRECTORY")):
        raise OSError(errno.ENOTSUP, "safe filesystem ownership checks are unsupported", str(path))
    for parent in (path.parent, *path.parent.parents):
        info = parent.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise OSError(errno.ELOOP, "symlink in target path", str(parent))
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.getuid()):
            raise OSError(errno.EPERM, "unsafe target ancestor", str(parent))
        if info.st_mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX):
            raise OSError(errno.EPERM, "target ancestor is writable by other users", str(parent))
    info = path.parent.stat()
    if not stat.S_ISDIR(info.st_mode):
        raise OSError(errno.ENOTDIR, "target parent is not a directory", str(path.parent))
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        raise OSError(errno.EPERM, "target parent is not owned by the current user", str(path.parent))
    if os.name == "posix" and info.st_mode & 0o022:
        raise OSError(errno.EPERM, "target parent is writable by other users", str(path.parent))


def discard_pending(path: Path) -> None:
    pending = sidecar(path, "pending")
    try:
        info = pending.lstat()
    except FileNotFoundError:
        return
    safe_file(info, pending, private=False)
    if os.name == "posix" and info.st_mode & 0o077:
        try:
            target = path.lstat()
            safe_file(target, path, private=False)
        except FileNotFoundError as exc:
            raise OSError(errno.EPERM, "unsafe pending permissions", str(pending)) from exc
        if stat.S_IMODE(info.st_mode) != stat.S_IMODE(target.st_mode):
            raise OSError(errno.EPERM, "unsafe pending permissions", str(pending))
    pending.unlink()


@contextmanager
def locked_target(path: Path, timeout_seconds: float = 5.0) -> Iterator[None]:
    if not isinstance(path, Path) or not isinstance(timeout_seconds, (int, float)):
        raise UsageError("invalid lock target or timeout")
    if not math.isfinite(timeout_seconds) or timeout_seconds < 0:
        raise UsageError("lock timeout must be a finite nonnegative number")
    safe_parent(path)
    lock = sidecar(path, "lock")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if os.name == "posix" and not hasattr(os, "O_NOFOLLOW"):
        raise OSError(errno.ENOTSUP, "safe lock opens are unsupported", str(lock))
    fd = os.open(lock, flags, 0o600)
    acquired = False
    try:
        safe_file(os.fstat(fd), lock)
        name_info = lock.lstat()
        safe_file(name_info, lock)
        if (name_info.st_dev, name_info.st_ino) != (os.fstat(fd).st_dev, os.fstat(fd).st_ino):
            raise OSError(errno.EINVAL, "lock changed during open", str(lock))
        deadline = time.monotonic() + timeout_seconds
        if os.name == "posix":
            try:
                import fcntl
            except ImportError as exc:
                raise OSError(errno.ENOTSUP, "kernel locking is unsupported", str(lock)) from exc
            def acquire():
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            def release():
                fcntl.flock(fd, fcntl.LOCK_UN)
        elif os.name == "nt":
            try:
                import msvcrt
            except ImportError as exc:
                raise OSError(errno.ENOTSUP, "kernel locking is unsupported", str(lock)) from exc
            def acquire():
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            def release():
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            raise OSError(errno.ENOTSUP, "kernel locking is unsupported", str(lock))
        while True:
            try:
                acquire()
                acquired = True
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise OSError(errno.ETIMEDOUT, "timed out waiting for lock", str(lock)) from exc
                time.sleep(min(0.05, remaining))
        safe_parent(path)
        current = lock.lstat()
        safe_file(current, lock)
        opened = os.fstat(fd)
        if (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino):
            raise OSError(errno.EINVAL, "lock changed while waiting", str(lock))
        discard_pending(path)
        yield
    finally:
        if acquired:
            release()
        os.close(fd)


def publish_bytes(path: Path, content: bytes, mode: int) -> None:
    safe_parent(path)
    pending = sidecar(path, "pending")
    directory = None
    try:
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            parent_info = os.fstat(directory)
            named_info = path.parent.lstat()
            if (parent_info.st_dev, parent_info.st_ino) != (named_info.st_dev, named_info.st_ino):
                raise OSError(errno.EINVAL, "target parent changed", str(path.parent))
        discard_pending(path)
        try:
            info = path.lstat()
        except FileNotFoundError:
            pass
        else:
            safe_file(info, path, private=False)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        if directory is not None:
            fd = os.open(pending.name, flags, 0o600, dir_fd=directory)
        else:
            fd = os.open(pending, flags, 0o600)
        published = False
        try:
            with os.fdopen(fd, "wb") as stream:
                safe_file(os.fstat(stream.fileno()), pending)
                stream.write(content)
                stream.flush()
                os.fchmod(stream.fileno(), mode) if hasattr(os, "fchmod") else os.chmod(pending, mode)
                os.fsync(stream.fileno())
            safe_file(pending.lstat(), pending, private=False)
            try:
                info = path.lstat()
            except FileNotFoundError:
                pass
            else:
                safe_file(info, path, private=False)
            if directory is not None:
                os.replace(pending.name, path.name, src_dir_fd=directory, dst_dir_fd=directory)
                published = True
                os.fsync(directory)
            else:
                os.replace(pending, path)
                published = True
        except OSError as exc:
            if published:
                raise OSError(exc.errno, f"publication may have succeeded; reread target: {exc}", str(path)) from exc
            raise
    finally:
        if directory is not None:
            os.close(directory)


def write_settings(path: Path, backlog: str, *, only_if_absent: bool = False) -> None:
    if os.name != "posix" or not all(hasattr(os, name) for name in
                                     ("getuid", "O_NOFOLLOW", "O_DIRECTORY")):
        raise OSError(errno.ENOTSUP, "safe filesystem ownership checks are unsupported", str(path))
    path.parent.parent.mkdir(parents=True, exist_ok=True)
    check_settings_location(path)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    check_settings_location(path)
    with locked_target(path):
        current = read_settings(path)
        if only_if_absent and current is not None:
            raise FileExistsError(errno.EEXIST, "settings already exist", str(path))
        if current != backlog:
            data = (json.dumps({"backlog": backlog}, ensure_ascii=True) + "\n").encode("utf-8")
            mode = stat.S_IMODE(path.stat().st_mode) if current is not None else 0o600
            publish_bytes(path, data, mode)


def read_backlog(path: Path) -> tuple[bytes, int]:
    if not path.is_absolute() or ".." in path.parts or path.name in ("", ".", ".."):
        raise UsageError("backlog path must be absolute and normalized")
    for component in (*reversed(path.parent.parents), path.parent, path):
        info = component.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise OSError(errno.ELOOP, "symlink in backlog path", str(component))
    safe_file(info, path, private=False)
    if not hasattr(os, "O_NOFOLLOW"):
        raise OSError(errno.ENOTSUP, "safe backlog opens are unsupported", str(path))
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        safe_file(opened, path, private=False)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise OSError(errno.EINVAL, "backlog changed during open", str(path))
        data = stream.read()
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OSError(errno.EINVAL, "backlog is not UTF-8", str(path)) from exc
    return data, stat.S_IMODE(opened.st_mode)


def read_proposal(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError(errno.EINVAL, "proposal must be a regular file", str(path))
        data = stream.read()
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OSError(errno.EINVAL, "proposal is not UTF-8", str(path)) from exc
    return data


def publication(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    if "\0" in args.path:
        raise UsageError("backlog path contains a null character")
    path = Path(args.path)
    if not path.is_absolute() or ".." in path.parts or path.name in ("", ".", ".."):
        raise UsageError("backlog path must be absolute and normalized")
    if args.command == "apply":
        if args.mode != "write":
            raise UsageError("apply requires --mode write")
        if not re.fullmatch(r"[0-9a-f]{64}", args.expected_sha256):
            raise UsageError("--expected-sha256 must be 64 lowercase hexadecimal characters")
        if "\0" in args.replacement:
            raise UsageError("proposal path contains a null character")
    try:
        data, mode = read_backlog(path)
        if args.command == "snapshot":
            return 0, {"status": "snapshot", "path": str(path.resolve(strict=True)),
                       "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode("utf-8")}
        proposal = read_proposal(Path(args.replacement))
        with locked_target(path):
            data, mode = read_backlog(path)
            digest = hashlib.sha256(data).hexdigest()
            canonical = str(path.resolve(strict=True))
            if data == proposal:
                return 0, {"status": "unchanged", "path": canonical, "sha256": digest}
            if digest != args.expected_sha256:
                return 1, {"status": "conflict", "path": canonical, "sha256": digest}
            publish_bytes(path, proposal, mode)
            return 0, {"status": "written", "path": canonical,
                       "sha256": hashlib.sha256(proposal).hexdigest()}
    except (OSError, RuntimeError) as exc:
        return 1, {"status": "unavailable", "path": str(path), "message": str(exc)}


def run(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    if args.command != "resolve":
        return publication(args)
    if args.set is not None and args.mode != "write":
        raise UsageError("--set requires --mode write")
    path = settings_path()
    saved = read_settings(path)
    if args.set is not None:
        try:
            backlog = str(canonical_backlog(args.set))
        except (OSError, RuntimeError) as exc:
            return 1, {"status": "unavailable", "path": args.set, "message": str(exc)}
        write_settings(path, backlog)
        return 0, {"status": "resolved", "path": backlog, "source": "provided"}
    if saved is not None:
        if args.mode == "write":
            try:
                write_settings(path, saved, only_if_absent=True)
            except FileExistsError:
                saved = read_settings(path)
                if saved is None:
                    return 1, {"status": "unavailable", "path": str(path),
                               "message": "settings changed while resolving; retry"}
        try:
            backlog = str(canonical_backlog(saved, saved=True))
        except (OSError, RuntimeError) as exc:
            return 1, {"status": "unavailable", "path": saved, "message": str(exc)}
        return 0, {"status": "resolved", "path": backlog, "source": "saved"}
    candidates = discover()
    if len(candidates) != 1:
        return 1, {"status": "needs_input", "candidates": candidates}
    if args.mode == "write":
        try:
            write_settings(path, candidates[0], only_if_absent=True)
        except FileExistsError:
            concurrent = read_settings(path)
            if concurrent is None:
                return 1, {"status": "unavailable", "path": str(path),
                           "message": "settings changed during discovery; retry"}
            try:
                backlog = str(canonical_backlog(concurrent, saved=True))
            except (OSError, RuntimeError) as exc:
                return 1, {"status": "unavailable", "path": concurrent, "message": str(exc)}
            return 0, {"status": "resolved", "path": backlog, "source": "saved"}
    return 0, {"status": "resolved", "path": candidates[0], "source": "discovered"}


def main() -> int:
    args = parse_args()
    try:
        code, result = run(args)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(json.dumps({"status": "unavailable", "path": str(exc.filename or "settings"),
                          "message": str(exc)}))
        return 1
    if args.command == "resolve":
        legacy = settings_path().parent
        try:
            names = sorted(item.name for item in legacy.iterdir() if item.name.startswith(".settings-"))
        except OSError:
            names = []
        if names:
            result["warnings"] = ["Unrecognized historical settings files left untouched: " + ", ".join(names)]
    print(json.dumps(result, ensure_ascii=True))
    return code


def terminate(_signum: int, _frame: object) -> None:
    raise SystemExit(143)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, terminate)
    try:
        try:
            status = main()
        except SystemExit as exc:
            status = exc.code
        except KeyboardInterrupt:
            status = 130
        sys.stdout.flush()
    except BrokenPipeError:
        sys.stdout = open(os.devnull, "w")
        status = 141
    sys.exit(status)
