---
name: extract-skill-cli
description: Extract repeatable, rule-based deterministic logic from a prose-heavy skill into a self-contained CLI, keeping only engineering judgment in SKILL.md to minimize token usage. Use when a skill spends tokens on rule-based work whose output is determined by its inputs (such as calculations, scoring/routing, parsing or transformation, validation, state derivation, or file/Git/API operations), or when asked to extract a CLI from a skill.
---

# Extract Skill CLI

Move deterministic mechanics out of prose into a self-contained, executable CLI under `<skill-dir>/scripts/` so `SKILL.md` stays short, cheap to load, and reserved for engineering judgment.

## 1. Triage First

Confirm a CLI earns its keep before touching any files:

- Extract when the skill contains repeatable, rule-based logic whose output is determined by its inputs (such as calculations, scoring/routing tables, parsing or transformation, graph/ordering, schema/path validation, state derivation, structured reporting, mode gating, or file/Git/API operations) that prose enforces unreliably or expensively.
- If the skill is already pure judgment, or an existing tool already handles the mechanics, recommend keeping prose (or invoking the existing tool directly) and stop. Leave files untouched.

## 2. Cut Mechanics from Judgment

Map every behavioral rule in the target `SKILL.md` into two columns before deleting any prose:

- **Mechanics -> `<skill-dir>/scripts/<cli>.py`**: any repeatable, input-determined logic (for example, calculations, decision tables, parsing/filtering/formatting, templating, schema/path validation, state derivation, check execution with timeouts, structured JSON output, authorization/mode gating, or idempotent file/Git/API operations).
- **Judgment -> `SKILL.md`**: triage, design trade-offs, clarifying questions, writing code or prose, diagnosing failures, reviewing scope/quality, and deciding when to escalate.

Design boundaries:

- **Stateless over existing truth**: derive status and readiness from existing artifacts, receipts, or Git objects rather than a shadow state file or generated `STATUS.md` that drifts.
- **Self-contained bundles**: keep sibling skills decoupled behind a versioned data contract (e.g., `schema_version: 1` + `references/schema.md`) rather than cross-skill imports or subprocess hops.

## 3. Build a Deep, Self-Contained CLI

Activate the `codebase-design` skill to compare 2-3 command shapes and prefer fewer, deeper commands over chatty wrappers.

Implement `<skill-dir>/scripts/<cli>.py` with these invariants:

Activate the `codebase-design` skill to compare 2-3 command shapes and prefer fewer, deeper commands over chatty wrappers.

Implement `<skill-dir>/scripts/<cli>.py` with these invariants:

- **Zero-install default**: use Python 3.9+ stdlib (`#!/usr/bin/env python3`, mode `0755`, `from __future__ import annotations`, `allow_abbrev=False`). Document any required external dependency and verify availability on startup.
- **Self-documenting `--help`**: document usage, options, input/output formats, and exit statuses (`0` success, `1` domain/validation failure, `2` usage/malformed-input/mode error, `130`/`143` signals) so agents run `--help` instead of loading script source into context.
- **Clean streams & strict parsing**: emit primary output (or a single JSON object when `--json` / JSON-first) on `stdout` for exits `0` and `1`; emit actionable exit-`2` diagnostics on `stderr` with empty `stdout`. Reject duplicate JSON keys and handle `BrokenPipeError` without tracebacks.
- **Structural safety**: enforce user authorization modes (e.g., `--mode read-only`, `--mode no-commit`, `--mode full`) in code (exit `2` on forbidden mutations), verify path/symlink/repo ownership before writing or resetting, write atomically (`tmp` + `fsync` + `os.replace`), keep failing logs outside tracked trees, and make mutations idempotent.

## 4. Test, Shrink `SKILL.md`, and Verify

1. **Unit tests outside `scripts/`**: add fast deterministic tests in `<skill-dir>/evals/test_<cli>.py` (never inside `scripts/`, so skill packaging excludes tests) covering happy paths, idempotency, malformed inputs, symlink/path escapes, and mode blocks. Run and pass them before rewriting prose.
2. **Eval-first rewrite**: freeze behavioral scenarios outside pruned workspace dirs, verify failing-first behavior against an immutable `old_skill` snapshot (requiring `exit_code == 0` so timeouts never pass), then shrink `SKILL.md` (~35-65 lines) to pure judgment invoking `<skill-dir>/scripts/<cli>.py` and replay the exact corpus to green.
3. **Review and packaging check**: activate the `guidance-review` skill on the rewritten `SKILL.md`. Validate the skill bundle, install or extract it into a disposable directory without the source checkout on `PATH`, confirm `evals/` and `test_*.py` do not leak, and execute the installed CLI against an external fixture.
