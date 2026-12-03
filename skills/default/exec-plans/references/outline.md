# ExecPlan Prose Outline (`plan.md` and `tasks/<task-id>.md`)

Write for a novice developer who has just opened the repository. Explain the work in `plan.md` and link to task briefs where more detail helps. Keep task dependencies, allowed edit paths, outputs, check commands, and replacement stages in `plan.json`. Use task and check IDs to point to those details from the prose. Use `execplan.py status` to show progress on demand.

## `plan.md` Template

Name the visible result in the title. For example, "Retry a contact import
without creating duplicate contacts" tells the reader what happens on retry.
When introducing a design choice, name the data it acts on, describe what it
does, and explain what would go wrong without it. Give necessary code names
alongside that explanation where they first appear. For example, "With the
`threading.Lock` held, one worker checks whether a report exists, builds it if
needed, and saves it before another worker can check."
If the design relies on a special property, such as one call taking the same
lock twice, explain where that happens and why.

```markdown
# <What the user will be able to do or observe>

Plan directory: `brain/plans/<slug>/`

## Purpose / Big Picture

State the user benefit, observable outcomes, scope boundaries, and non-goals.

## Context and Orientation

Say where to start in a fresh checkout. List the tools, versions, and setup
commands the work needs, and say where to run them. Trace a representative
input through the current code to the result. Name each file by its path from
the repository root and name the functions or types the reader should find.
Define unfamiliar terms and explain which behavior must stay the same and why.

## Architecture and Design Alternatives

For each option, start with a concrete risk or missing evidence. Explain how
the option works, state the strongest objection, and show whether the evidence
supports it. Include the selected option's remaining risks and the findings
from the independent review that affected the choice.

## Decision Log

Anchor every decision referenced by `plan.json` (`decision_refs`) using either
an ATX heading (`### DEC-01: ...`) or a list label (`- DEC-01: ...`).

- DEC-01: <choice> - <ranking, rationale, effect of the critique, and date/author>

## How to Carry Out the Plan

Show the order in which to work and point to each task by its ID in
`plan.json`. Give each file's path from the repository root and the exact
names of the functions or types to edit or create. Explain the change, the
behavior that must stay the same, and what must be in place before starting. Put complex
steps in a linked task brief. For each check, point to its command and working
directory by check ID. Give the expected output or behavior, say what it
proves, and explain what to inspect or restore if it fails.

## Interfaces and Recovery

Write the signature of each function or method callers will use. Give its
exact name, the inputs it accepts, and what it returns. Explain what it
changes and which errors it raises. Describe what can fail partway through,
what state is left, and the steps to retry safely or restore the previous
behavior.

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

Give ordered steps with file paths, function names, inputs, expected behavior,
and examples for cases where a reader could otherwise make the wrong change.

## Verification

Point to the check IDs in `plan.json`. Explain what passing looks like,
what each check proves, and what to do if it fails.
```
