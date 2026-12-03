# Safe publication contract for t2-settings and t3-publication

## Goal and Non-Goals

Publish agent-authored text without losing a participating writer's changes.
The helper does not interpret Markdown, choose sections or allocate todo IDs.
It is not a general editor, distributed lock or synchronization mechanism for
other todo skills.

## Interfaces

Extend `skills/default/papercuts/scripts/backlog.py`; keep it self-contained
and Python 3.9+ standard library only. Keep `allow_abbrev=False` on parsers.

- `snapshot --path PATH`: no writes, reads an existing regular UTF-8 backlog.
  Exit 0 JSON: `{"status":"snapshot","path":"/canonical/path","sha256":"<64 lowercase hex>","text":"..."}`.
  Hash the exact file bytes, not newline-normalized text. Decode and encode
  without altering CRLF or BOM. Return unavailable on non-UTF-8 content.
- `apply --path PATH --expected-sha256 HASH --replacement FILE --mode write`:
  `FILE` is an existing UTF-8 proposal in authorized scratch. No implicit stdin
  reads. The mode defaults to read-only; attempting apply without explicit
  write mode is a usage error. Malformed hashes and relative target paths are
  also usage errors.
- Successful apply returns `{"status":"written","path":"...","sha256":"..."}`.
  If current bytes already equal the proposal, return status `unchanged`.
  This makes a retry after lost output safe. A changed target returns exit 1
  `{"status":"conflict","path":"...","sha256":"<current hash>"}` without publishing.
  Read errors, lock timeout or unsafe filesystem resources return exit 1
  `unavailable` with path and actionable message. Exit 2 remains stderr-only
  for malformed input/mode; preserve signal and pipe behavior.
- Root and subcommand `--help` must describe every option, defaults, required
  arguments, JSON fields, exit codes, stream behavior, sidecar writes,
  conflict/uncertain-result recovery and the cooperating-writer limitation.
  Include resolve/snapshot/apply examples. Help must work outside a repository
  without reading settings, creating files, or requiring optional packages.
- Private helper `locked_target(path: Path, timeout_seconds: float = 5.0)`
  is a context manager yielding no value while its stable lock is held.
  It raises `OSError` on unavailable/unsupported locks and `UsageError` for
  invalid caller input. It never keeps a lock across agent tool calls.
- Private helper `publish_bytes(path: Path, content: bytes, mode: int) -> None`
  is called only under that target's lock. It validates/reclaims only the
  target's fixed pending file, writes and fsyncs complete bytes, replaces the
  destination, and fsyncs the parent where supported. It preserves the target's
  permission bits and raises `OSError` on failure.
- `write_settings(path: Path, backlog: str, *, only_if_absent: bool = False) -> None`
  keeps its existing caller contract but moves the read/recheck/write decision
  under the same settings lock. Reread settings after lock acquisition so a
  discovery result cannot overwrite a concurrently saved explicit choice.
- Implemented private safety helpers shared by settings and backlog writes:
  `sidecar(path: Path, kind: str) -> Path` derives the lock/pending path;
  `safe_file(info: os.stat_result, path: Path, *, private: bool = True) -> None`
  validates a file's type, ownership, links and permissions;
  `safe_parent(path: Path) -> None` validates its directory;
  `discard_pending(path: Path) -> None` removes only a validated fixed stage
  under the held lock. Validation and filesystem failures raise `OSError`.
- Implemented private command helpers:
  `read_backlog(path: Path) -> tuple[bytes, int]` returns exact bytes and mode;
  `read_proposal(path: Path) -> bytes` validates and reads the proposal;
  `publication(args: argparse.Namespace) -> tuple[int, dict[str, object]]`
  dispatches snapshot/apply and returns the exit code and JSON result.
  File validation raises `OSError`; malformed caller input raises `UsageError`.

Every new helper added during implementation must have its exact name,
inputs and result recorded here before its task is handed off.

## Authorization and safety

The agent determines authorization from the user task and applicable project
instructions before CLI mutation. The CLI enforces explicit mutation mode,
path type/ownership and locking; it cannot infer a user's intent.
Companion lock/pending files and the proposal scratch file are necessary
writes and must fall within the operation's permitted paths. If authorization
is missing, show the intended entry instead; never bypass the helper.

Validate the original absolute path and each existing component for symlinks
before canonicalizing; resolving first would erase the evidence. Reject
non-regular files, multiply-linked targets, unexpected owner, and unsafe
lock/stage directories.
Use no-follow opens where available, validate opened descriptors, and hold a
stable parent directory during publication on platforms that support it.
Do not claim protection against a hostile process replacing a writable parent;
refuse unsafe parents. Hardlink refusal avoids silently breaking shared-inode
semantics when replacement publishes a new inode.

## Locking and crash recovery

Use `.NAME.papercuts.lock` and `.NAME.papercuts.pending` next to the backlog.
Settings use `settings.lock` and `settings.pending` in their private config
directory. A lock file remains permanently; only its kernel lock is released.
All participating writes and pending-file recovery use that lock.

After acquiring it, a fixed pending file can no longer belong to an active
participating writer. Validate regular-file type, owner, link count and safe
parent first. Remove only that exact verified stage, then reread the published
target. Incomplete or complete pending bytes are never promoted.
An unsafe stage is a refusal, not a cleanup candidate. Report historical
random `.settings-*` names without deleting them or blocking otherwise valid
published settings solely because those older files exist.

If publication happened but directory fsync or output delivery failed, return
an actionable uncertain-result message when possible. A fresh snapshot decides
whether the desired replacement is already present. Do not restore an older
backlog over newer content. Before publication the old file stays authoritative.

## Verification

Extend the public-process tests in
`skills/default/papercuts/evals/test_backlog.py`; use temporary directories and
test-only subprocess barriers, not sleeps as the correctness oracle.

- Two same-base writers: exactly one `written`, one `conflict`; regenerating
  the second preserves both additions and unique IDs/updated next-ID marker.
- Repeat the identical apply: `unchanged`, with no content or mode drift.
- SIGKILL before and after settings/backlog replacement: retry derives from
  complete published state, safely reclaims the stage and releases dead locks.
- A live writer's stage is never removed; lock timeout returns within its bound.
- Symlink/hardlink/owner/permission cases refuse without touching unrelated data.
- Malformed UTF-8, invalid hash, read-only apply, missing proposal and unsafe
  paths produce the documented streams/statuses.
- Existing resolve, missing/stale settings, duplicate JSON key, signal, help
  and broken-pipe tests continue to pass.

Run `settings-cli` after t2 and `publication-cli` after t3 from `plan.json`.
Native Windows locking remains an explicit unverified branch until exercised
on Windows; fail closed if the platform cannot supply the specified lock.
