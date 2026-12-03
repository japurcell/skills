# ExecPlan Prose Outline (`plan.md` and `tasks/<task-id>.md`)

Keep `plan.md` focused on engineering judgment, context, architecture rationale, and decisions. Put the task graph, write scopes, outputs, checks, and replacement slots in `plan.json`, and derive progress on demand with `execplan.py status` rather than maintaining checkboxes or `STATUS.md`.

## `plan.md` Template

```markdown
# <Action-oriented title>

Plan directory: `brain/plans/<slug>/`

## Purpose / Big Picture

State the user benefit, observable outcomes, scope boundaries, and non-goals.

## Context and Orientation

Explain the current codebase state for a reader with no prior session context.
Name key files, symbols, and invariants by repository-relative path. Define
non-obvious terms and external constraints.

## Architecture and Design Alternatives

Summarize the 2-3 alternatives considered, the fresh `codebase-design` critique,
and why the chosen design won.

## Decision Log

Anchor every decision referenced by `plan.json` (`decision_refs`) using either
an ATX heading (`### DEC-01: ...`) or a list label (`- DEC-01: ...`).

- DEC-01: <choice> - <rationale, alternatives rejected, and date/author>

## Interfaces and Recovery

Document stable interfaces, contracts, failure modes, and rollback or recovery
steps that implementers need beyond `plan.json`.

## Outcomes and Durable Lessons

Compare final results against Purpose, distinguish completed work from pending
owner or CI actions, and link reusable lessons moved into durable guidance
before archiving this plan.
```

## Optional `tasks/<task-id>.md` Briefs

Create `tasks/<task-id>.md` (referenced via `brief_file: "tasks/<task-id>.md"` in `plan.json`) only when a task needs deeper context than its `plan.json` entry and `plan.md` decisions provide:

```markdown
# <task-id>: <Concrete task title>

## Goal and Non-Goals

What this task delivers and what it must leave untouched.

## Implementation Notes

Specific edge cases, interfaces, fixtures, or invariants to preserve.

## Verification

Exact checks declared in `plan.json` and what passing proves.
```
