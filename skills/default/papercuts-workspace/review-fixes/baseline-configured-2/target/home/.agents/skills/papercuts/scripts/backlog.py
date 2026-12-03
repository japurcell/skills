#!/usr/bin/env python3
"""Resolve the global papercuts backlog without editing it."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import stat
import sys
import tempfile


HELP = """\
Resolve the global skill-feedback backlog. This command never edits the backlog
or prompts. Python 3.9+ is required; there are no external dependencies.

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

On exit 0 or 1 stdout contains one JSON object and stderr is empty:
  resolved: {"status":"resolved","path":"...","source":"saved|discovered|provided"}
  needs_input: {"status":"needs_input","candidates":["..."]}
  unavailable: {"status":"unavailable","path":"...","message":"..."}
Exit 0 means resolved; exit 1 means user input or an unavailable resource.
Exit 2 means invalid usage, malformed settings, or an unsafe settings path:
stdout is empty and stderr contains a diagnostic. Exit 130/143 indicates
SIGINT/SIGTERM; exit 141 indicates a closed output pipe. No input is read
from stdin.

Examples:
  python3 backlog.py resolve --mode write
  python3 backlog.py resolve --mode write --set "/absolute/path/feedback.md"
  python3 backlog.py resolve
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
        return root.resolve() / "papercuts" / "settings.json"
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


def write_settings(path: Path, backlog: str, *, only_if_absent: bool = False) -> None:
    path.parent.parent.mkdir(parents=True, exist_ok=True)
    check_settings_location(path)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    check_settings_location(path)
    name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".settings-",
            delete=False,
        ) as stream:
            name = stream.name
            json.dump({"backlog": backlog}, stream, ensure_ascii=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        check_settings_location(path)
        if only_if_absent:
            os.link(name, path)
        else:
            os.replace(name, path)
            name = None
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if name is not None:
            os.unlink(name)


def run(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    if args.set is not None and args.mode != "write":
        raise UsageError("--set requires --mode write")
    path = settings_path()
    saved = read_settings(path)
    if args.set is not None:
        try:
            backlog = str(canonical_backlog(args.set))
        except (OSError, RuntimeError) as exc:
            return 1, {"status": "unavailable", "path": args.set, "message": str(exc)}
        if saved != backlog:
            write_settings(path, backlog)
        return 0, {"status": "resolved", "path": backlog, "source": "provided"}
    if saved is not None:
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
