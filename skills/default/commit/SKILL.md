---
name: commit
description: Create a well-formed git commit from current changes using session history for rationale and summary. Use when asked to commit, save, or push current changes.
argument-hint: '[<issue_numbers>] [<co_author>]'
---

# Commit

## Scope gate

This skill commits whole files only. Before any write, decide whether every requested file belongs entirely to the intended change. If even one file contains another owner's edit, the result is **blocked**. Report that path and stop with HEAD, index and working files untouched. A request for just your lines does not authorize separating edits.

For example, a teammate's staged line and your unstaged line in the same file block the whole request, including other requested files. Never work around this with a temporary index or reconstructed contents. Unrelated staging in separate files is safe to leave in place.

## Inputs

- `issue_numbers`: accept `#123` or `123`; dedupe and keep order.
- `co_author`: explicit co-author attribution or user opt-out. User instructions take precedence over repository attribution rules and agent defaults.
- Documented repo-specific commit conventions override message-format defaults in this skill; retain scope, safety, and execution rules.

## Steps

1. Read the conversation for intent, scope, rationale, tests, and issues.

2. Establish the intended paths from the request or assignment. Without an explicit scope use clearly intended staging or an unambiguous change. Resolve uncertain scope before mutation. Check the branch, repository state, identity and applicable conventions. Inspect staged and working changes to each selected file, including new files. Identify unrelated staging so you can verify it remains intact.

3. Stop and report the blocker if:
   - Not in a git repo
   - Git author name or email is unset
   - No changes exist within the selected scope
   - Conflicts or unmerged paths exist
   - `HEAD` is detached and no branch will be created
   - A required command fails unexpectedly

4. Stop for additional edits in a staged-only file or unexpected generated files or secrets in scope.

5. Select exact repository-relative file paths, including both sides of a rename. Use literal pathspecs even for names containing brackets. Stage only selected changes that need staging with `git --literal-pathspecs add -- <paths>`. Preserve unrelated staging and untracked files.

6. Review the selected staged result against the intended changes. A path-limited commit takes the working contents of selected paths. Verify they match the reviewed version again immediately before committing. On drift stop and reassess without discarding edits.

7. Build the message using [commit message](references/message.md), write it to a UTF-8 file, and validate it with the bundled script before creating exactly one commit:

   ```bash
   python3 <skill-root>/scripts/validate_message.py <message-file> [options]
   git --literal-pathspecs commit --only -F <message-file> -- <paths>
   ```

   Before drafting, decide whether the current agent contributed by producing or editing changes in this session. Running Git for changes made by someone else does not establish contribution. Resolve attribution in this order: explicit user instructions, including an identity or opt-out; documented repository policy; then the verified default identity for each contributing agent in [contributor attribution](references/message.md#contributor-attribution). Preserve other reliably established contributors and deduplicate identical identities. Never guess an unknown agent's identity or treat an unknown agent as Codex. If a contributing agent's identity cannot be verified, stop and report that blocker.

   No current-agent contribution suppresses only that agent's automatic default; retain explicit and established contributors unless an applicable opt-out or policy excludes them. Add one `Co-authored-by: Name <email>` trailer for each resolved contributor and pass that identity once through `--co-author 'Name <email>'`. When the resolved set is empty, pass no `--co-author` options and add no trailers. User instructions override conflicting repository policy; repository policy overrides the defaults. Keep Git's author name and email unchanged.

   Pass `--issue <id>` for each verified issue in input order (`#123` or `123`; repeatable), and `--fixes <id>` only for each specific issue the user explicitly intends to close. Fix validation failures before committing the same file; revalidate after every edit. Exit 1 means invalid content; exit 2 means a usage or file-read error. Documented repo conventions still override default-format checks; resolve only those conflicts against the documented conventions. The checker cannot establish imperative wording, correct type, truthful content, session provenance, issue existence, closing intent, or authorship; verify those before passing options.

   Do not use escaped newlines with `-m`.

8. Verify the SHA, committed diff, and remaining staged and unstaged changes. Confirm exactly one commit contains the reviewed changes and unrelated staging and edits are intact. Report discrepancies and stop before pushing.

9. Push only if the user explicitly asked.

10. Report the branch, commit SHA, and subject, or the exact blocker and next action if stopped.
