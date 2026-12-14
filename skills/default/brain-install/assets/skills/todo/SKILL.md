---
name: todo
description: Add, complete, or view items in the brain/todos.md backlog. Use when you discover work outside your current task scope or the user says "todo", "add a todo", "mark done", "what's on the backlog", "show todos", "list tasks", "check off", or wants to manage their task list.
---

# Todo

Manage the project backlog at `brain/todos.md`. Edit the file directly with available file-editing tools.

## File Format

```markdown
# Todos

<!-- next-id: 26 -->

## Section Name

1. [x] Completed item description
2. [ ] Open item description [Plan](plans/02-some-plan/overview.md)
```

- Items are numbered markdown checkboxes: `N. [ ] description` or `N. [x] description`
- Sections are `## Heading` groups
- `<!-- next-id: N -->` tracks the next available ID

## Operations

### Check the backlog before an ID-based edit

Run the read-only checker before relying on the next-id marker or selecting a task by ID:

```sh
python3 .agents/skills/todo/scripts/check_todos.py --root .
```

The JSON `complete` field tells you whether both files were fully read and parsed. Inspect `issues`, `next_id`, and `max_id`; a full scan exits 1 when it finds defects. An unrelated historical duplicate can remain visible while a complete scan still proves a different ID unique.

For an ID-based edit, run a lookup:

```sh
python3 .agents/skills/todo/scripts/check_todos.py --root . --id N
```

Replace `N` with the requested positive decimal ID. Use the JSON `lookup` value:

- `unique`: inspect the returned path, section, line, and checked state. Immediately before editing, reread both todo files and confirm the target still has the same location and description. If either file changed since the scan, rerun the scan and lookup.
- `ambiguous`: do not edit. Ask which matching task the user means, identifying each candidate by file, section, and line.
- `missing`: report that the ID is not present.
- `unknown`: do not claim uniqueness or edit. Resolve the incomplete read or syntax flagged by `issues`, then rerun the check.

A unique lookup exits 0 even when unrelated defects appear in `issues`. Do not hide or repair those defects as part of another task.

### Add an item

1. Run the full scan. Before adding, require `complete` to be `true`, exactly one positive `next_id`, and `next_id` greater than `max_id` (or any ID when `max_id` is null). Do not infer a reusable ID from a gap.
2. Run a lookup for that `next_id` and require JSON `lookup` to be `missing`. A full scan may report unrelated historical duplicates; preserve them.
3. Immediately before editing, reread both todo files and check that the marker and records still match the scan. If either changed, rerun the full scan and lookup.
4. Append `N. [ ] description` to the target section, using the verified `next_id` N, then increment the marker by one.

If the marker is missing, malformed, duplicated, or stale, or the scan is incomplete, stop without adding or repairing IDs. Explain the reported issue and ask the user to resolve the backlog first.

### Mark done

1. Look up the task by ID and follow the ambiguity procedure above.
2. Change `[ ]` to `[x]` and update the description with a reason:

```markdown
2. [x] Old description - superseded by #75 channel UI redesign
```

3. Then move the done item from `brain/todos.md` to `brain/archive/todos.md` (create the file if it doesn't exist). Remove empty sections left behind.

### Edit description

Look up the task by ID before editing. Replace its description and preserve existing Markdown links unless intentionally removing them. Recheck the target immediately before writing as described above.

## Rules

- IDs are permanent. Never renumber or reuse them.
- Always increment `<!-- next-id -->` when adding items.
- Keep items in their section - don't move between sections without being asked.
