# Todos

<!-- next-id: 59 -->
<!-- Merge collision: origin/main keeps IDs 33/34; topic IDs 33/34 from c7a6261a are now 36/37. -->
<!-- Stash reconciliation: earliest 46-49 retained (49 completed); unpublished refreshed 46-49 allocated 50-53; concurrent stash 3-6 item 46 allocated 54-57. -->
<!-- completed todos live in archive/todos.md -->
<!-- completed plans live in archive/plans/ -->

## Repository maintenance

8. [ ] Set an acceptable maximum feedback runtime for `.github/workflows/hooks-posix.yml`, then refactor the workflow to meet it while preserving required coverage; some runs currently take nearly 30 minutes.

41. [ ] Example self-updating AGENTS.md file: "## Maintaining this file

- Keep durable project requirements and reusable lessons here; active status and next authorization belong in `handoff.md`.
- Rewrite or prune rather than append duplicates. Link authoritative files or commands instead of copying their facts; keep entries concise and useful across sessions."

45. [ ] Add Antigravity CLI support.

## Investigations

46. [ ] Improve `execplan-implement` worker tracking and scheduling. An orchestrator dispatched a worker without recording a bounded assignment timeout, despite the skill requiring one, and serialized whole independent tasks when only their checks needed exclusive access to shared build assets. Add an explicit pre-dispatch tracking/check-in step with task ID, worker handle, pinned SHA, write scope and deadline, plus a procedure for coordinating exclusive test slots while allowing non-overlapping preparation in parallel. Validate that stalled workers get one status/ETA check and are confirmed stopped before takeover or cleanup.

47. [ ] Improve `subagent-model-router` handling of model-family requests and unavailable routes. When a user requested Luna subagents without naming an exact model, the orchestrator guessed `gpt-5.6-luna`, and routing a security-sensitive assignment returned `model: null`, `fallback: none` because the task required Premium. The user had to explicitly override routing and specify `gpt-6-luna`, which the router also could not place at that floor. Clarify how to resolve a family-only request without guessing, communicate floor-versus-constraint conflicts, and handle an explicit override without silently lowering security requirements. Add an evaluation covering this sequence and host model availability.

48. [ ] Improve `execplan-implement` handback for checks requiring disposable fixtures and cleanup evidence. A task ran its required check against a live disposable database, handed back successfully, then committed evidence that the fixture was actually stopped and secrets cleared. Merge rejected the evidence commit as `post_tested_tamper`, although recording cleanup before handback would not prove cleanup after the repeated check. Provide an integrity-preserving way to run required checks, execute and verify cleanup, and include the actual cleanup evidence in the final receipt before merge. Add an end-to-end evaluation covering successful and failed checks, cleanup failure, evidence changes, and tamper detection.

50. [ ] Improve the `commit` skill's message-file handoff. A commit message passed validation, but the subsequent `git commit -F` used a mistyped copy of the long absolute path and failed, leaving the intended changes staged. Recommend assigning the message path once and reusing that exact value for validation and commit in the same shell, while retaining the existing validation, attribution, and staging safeguards. Add an evaluation that detects a path mismatch and confirms recovery does not commit unrelated staged files.

51. [ ] Improve `execplan-implement` integration fork-point selection for an existing branch. When execution reused a branch with prior unrelated history, the reported fork point preceded the committed plan baseline; a required review from that point included 1,039 files and over 200,000 deleted lines unrelated to the requested work. Detect and surface the difference between the branch fork point and the plan's actual execution baseline before dispatch or review. Provide a safe, explicitly recorded resolution that preserves review coverage and never silently discards in-scope changes. Add an evaluation with a reused branch containing substantial pre-plan changes.

52. [ ] Improve `code-review-biaxis` review-artifact handling. A pinned diff and commit list were captured successfully, but a mistyped repetition of the long artifact path made the subsequent size check fail. Provide a short, reusable procedure or helper that captures both artifacts, reports their exact paths and sizes, and passes those same paths to both reviewers without retyping them. Verify it preserves the complete pinned diff and handles large review ranges without truncation.

53. [ ] Clarify `dotnet` skill activation for read-only subagents. A source-reading worker was told to activate the mandatory global skill but looked only in the project skill directory, found no file, and continued without it, while other workers could access the global skill. Document and evaluate the supported way for parent agents to provide the global skill and for read-only workers to load it, including what to do when their tool profile cannot activate skills. Do not silently treat an unloaded skill as active.

54. [ ] Improve `subagent-model-router` and `execplan-implement` guidance for an explicit human instruction to use a named model despite a routing floor mismatch. The router can return no model and no effort for a security-review assignment, while its dispatch rules require both a floor-eligible model and explicit effort; a user-approved override leaves the orchestrator without a defined way to honor the model choice or select an effort without inventing one. Specify how to record and apply an informed override, what to do when effort is unavailable, and when to stop instead; test this case separately from unsupported-model handling.

55. [ ] Extend `execplan-implement` guidance for a non-promotable experiment that must start from a deployed branch different from the integration branch. `worktree create` pins tasks to integration HEAD and normal handback expects a merge, so neither preserves the deployed baseline nor prevents unrelated branch history from entering the experiment. Define a safe, auditable workflow for an independently pinned experiment, its separate approval and evidence, and its relationship to the original plan without falsely merging or reusing its receipt.

56. [ ] Improve `execplan-implement` and `exec-plans` for evidence produced after an exact-revision external scan. Current code-tree equivalence treats an ordinary committed evidence document as code, but `verify-milestone` requires a clean integration tree and a code-tree-equivalent tested SHA. A plan that requires both a committed post-scan report and the original scan SHA can therefore invalidate its own scan receipt. Define and test an auditable ordering or explicitly classified post-scan evidence mechanism that preserves exact scanned-revision provenance without requiring a second scan or treating changed production code as equivalent.

57. [ ] Make `execplan-implement` and `exec-plans` handle a merged task whose external verification later reports unresolved findings. Provide a safe, lightweight way to add and dispatch a narrowly scoped follow-up without invalidating historical receipts or requiring a full architecture-planning cycle; define how fresh checks and approval apply.

2. [ ] Investigate a pre-commit hook that runs all tests and checks Markdown syntax and local links. Select existing Markdown/link tooling, and assess changed-file scoping and feedback runtime against the original full-test requirement before proposing a narrower alternative.


17. [ ] Clean up skills: remove `addy-*` skills and assess minimal bespoke replacements to reduce context usage.

19. [ ] Pull in the unslop skill from [poteto/noodle](https://github.com/poteto/noodle/tree/main/.agents/skills/unslop).


32. [ ] Update the published `commit` skill to require the committing LLM's model name and reasoning effort in commit messages. Verify with actual Codex and Copilot CLI evaluation runs covering commits made through each role's own commit workflow: Codex main agent, Codex subagent, Copilot main agent, and Copilot subagent. In each scenario, establish the agent's contribution, have that same agent perform a normal commit without prompting it to add model or effort metadata, and inspect the resulting Git commit message. Confirm it includes the actual observed model name and reasoning effort for the committing agent. Record CLI versions, selected models, selected reasoning efforts, transcripts, and actual committed messages. Do not infer metadata from host defaults; use observed session metadata. Before implementation, decide and document the message representation, how to handle unavailable model or reasoning-effort metadata, and how attribution applies when multiple agents contribute. Preserve existing commit-skill behavior and evaluate against its published source.

41. [ ] Add Microsoft Work IQ integration to the `accomplishment-report` skill. Reference: [microsoft/work-iq](https://github.com/microsoft/work-iq).

42. [ ] Research [TokenEconomizer](https://github.com/microsoft/TokenEconomizer).

58. [ ] Audit frequently used prose-heavy skills (such as `code-review`, `code-review-biaxis`, `handoff`, and `reflect`) using `extract-skill-cli` to identify repeatable, input-determined mechanics (such as diff/ref pinning, trace parsing, or file/state validation) worth moving into self-contained stdlib CLIs so `SKILL.md` keeps only engineering judgment. [ExecPlan](plans/58-skill-cli-audit/plan.md)
