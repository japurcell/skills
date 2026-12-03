---
name: papercuts
description: Records actionable skill improvements as soon as friction occurs. Use immediately when a global or repository skill causes friction, frustration, an error, or a user correction during a work session; unrelated tool or environment failures do not qualify.
---

# Papercuts

1. Pause the current work and identify whether the affected skill is global or repository-owned. For repository skills, use `docs/todo.md` in the current repository. For global skills, run `python3 <papercuts-skill-directory>/scripts/backlog.py resolve --mode write`.
   - On `resolved`, use the returned `path`. The resolver saves a unique discovery and reuses a saved path.
   - On `needs_input`, ask the user for the existing global backlog path, offering any returned candidates. Save their choice with `python3 <papercuts-skill-directory>/scripts/backlog.py resolve --mode write --set <path>` and use the returned path. If they decline or cannot provide one, report the blocker and intended entry, then continue the original work.
   - On `unavailable` or a CLI error, report the blocker, the affected path when available, and the intended entry, then continue the original work. Do not silently select a different backlog. Use the script's `--help` for its settings and output contract.
2. Read the appropriate backlog. Immediately add a todo naming the skill, explaining the problem in generic, self-contained terms, and suggesting a concrete improvement. Preserve existing entries and follow the file's format and ID convention. For global skills, do not assume the owner knows the current repository. Exclude secrets, private data, and unnecessary repository-specific context.
3. After the backlog edit completes, send a chat message summarizing the recorded todo. Only then resume the original work. Do not include original-work edits in the backlog edit, or defer logging until the session ends.

If the backlog cannot be accessed or updated, report the blocker and the intended entry instead of claiming it was recorded. Do not create a substitute file without authorization; then continue the original work.
