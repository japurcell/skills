---
name: reflect
description: Reflect on the conversation and persist durable lessons to the brain. Mandatory immediately after mistakes, failures, user corrections, user steering, negative reviews, workarounds discovered, at session wrap-up, or when the user says 'reflect', 'remember this', 'remember the lesson', 'remember that', or asks to remember or learn from an event. Review may conclude no write is needed.
---

# Reflect

Keep reflection on the checklist or plan through the final fix, verification, and delegated review. If work resumes, review everything since the last pass, including feedback that caused no file change.

After a correction, start where the work began and trace what guidance the agent could reach before deciding. Link hidden or late guidance at that decision point. If already read, investigate another cause.

Scan the conversation for mistakes and corrections, preferences, decisions and their rationale, codebase or tool discoveries, delegation and workflow friction, and repeated manual steps, whether the surrounding work succeeded or failed. Repetition alone can reveal an automation opportunity. A durable lesson has session evidence, is likely to recur, and changes what a future agent does. Record when and why it applies. Preserve the command, order, or check that worked. Skip speculation, generic or readily discoverable advice, and isolated failures resolved by an unchanged retry. Keep one-time exceptions task-local. If nothing qualifies, summarize.

## Where to act

Persist each durable lesson at its appropriate destination during this reflection.

- Encode enforceable lessons in a check, script, or flag. Skip the duplicate note. See `brain/principles/encode-lessons-in-structure.md`.
- For reusable knowledge, activate the `brain` skill. Read `brain/index.md` and relevant notes first. Add missing guidance and update its curated links. Hooks own the root index. Plans may link to saved lessons. Link delegation principles from `brain/principles.md`.
- Route each skill finding separately. Use session evidence to identify which workflow missed the step, even if its skill was never loaded. Compare the verified procedure with that skill's instructions. General advice to check something may still omit the command or timing that worked. If the procedure is covered, record that disposition. Otherwise resolve the responsible file, including symlinks, and keep the remedy within its scope.
  - **Repo-owned `.agents/skills/`: apply the fix during reflection.** For a generated or copied skill, change its documented in-repo source and refresh it.
  - **External: suggest only.** Put the path, paste-ready wording with the verified procedure, and supporting observation in the final Skills entry. That suggestion completes the action on this finding. Leave its file, symlink and task configuration untouched, including local checklists that could impose the change indirectly. Suggest changes to other skill sources unless separately authorized to edit them.
  - For an authorized edit, activate the `create-skill` or `skill-creator` skill if available. If neither is installed, apply the fix yourself. Preserve invocation controls, keep resources self-contained, and test the changed procedure directly. Keep edits surgical and preserve safeguards, exclusions, and visible errors.
- For outstanding work that is still needed but cannot be completed during reflection, activate the `todo` skill to file it in `brain/todos.md`. In the summary, identify recurring workflows worth automating or capturing in a new skill, including ones that ran smoothly.

## Reflect Summary

Close once the required work is complete and durable lessons are saved. For an edit the original task leaves optional, you may make it or close without making or filing it. Give this final-reply summary. Use `None` for empty entries.

- Brain: notes and lessons. For an all-empty summary, write `None` followed by the reason here.
- Skills: account for every skill finding here, including “already covered.” Give each skill's name and disposition. For applied fixes name the edit. For suggestions include the path, paste-ready wording and supporting observation.
- Structural: name each rule, script or check added during the reviewed session and why it was added.
- Todos: list the follow-ups filed.
