# Todos

<!-- next-id: 61 -->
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

60. [ ] Support safe recovery of pre-checkpoint `execplan-implement` rebind histories without discarding evidence or blocking intentionally historical task receipts.

    **Reproduction:** An existing execution can contain a baseline, original fork, and multiple hash-linked `execplanRebind-<slug>` records written by the earlier rebind implementation, but no `execplanRebindTip-<slug>` checkpoints. The earlier tool accepted these records. The current [implementation](../skills/default/execplan-implement/scripts/implement.py) requires one checkpoint per record in `_verify_rebind_history`, so `frontier` reports `relationship: unknown` and `rebind history length differs from its checkpoints`; `rebind` cannot repair the history because it invokes the same verifier. Reproduce this with three prior rebind records in a disposable repository.

    **Recovery to implement:** Add a supported, explicit, operator-confirmed migration for a fully validated legacy history. Validate the original baseline and fork, canonical record format, each record's hash, sequence, predecessor, target commits and contract blobs, ancestry, and current branch and HEAD before accepting anything. Show the original full review range and the precise evidence being accepted. Guard against stale state, concurrent writers, partial writes and dirty checkouts; write any required checkpoints atomically using Git's config-lock protocol. Keep existing baseline, fork, rebind records, receipts and worktrees unchanged. Make repeated recovery safe and keep read-only mode non-mutating. Missing checkpoints can also result from tampering, so never silently treat their absence as proof of a legacy version or claim the local hashes are signed attestations. Require explicit acceptance of that limitation; fail closed on partial, conflicting, malformed or unverifiable histories.

    **Historical receipt compatibility:** A plan may deliberately retain a prior task receipt only as historical evidence while a separate task refreshes the current baseline. The current tool marks every task stale when shared `plan.md` changes and requires a fresh handback that would replace the historical receipt. Design a safe, explicit way for such a plan to retain and identify the historical receipt without presenting it as current proof or weakening checks for tasks whose current results are required. Preserve dependency and milestone invalidation for actual changes; do not make a blanket exception for changed `plan.md`.

    **Verification:** Add failing-first disposable-repository cases to [test_rebind.py](../skills/default/execplan-implement/evals/test_rebind.py) for a valid multi-record legacy history and intentionally historical receipt, then prove recovery keeps the original full range and receipt bytes while the fresh baseline task remains required. Cover altered, deleted, reordered and partially checkpointed records; invalid commits or contracts; stale confirmations; dirty or concurrent changes; read-only mode; interruption; and repeated recovery. Keep existing tamper and stale-task tests passing. Update the published skill instructions and behavioral evals, and run the focused tests and repository-required skill evaluations against an old-skill snapshot. Report the trust limitation and any unavailable live evaluation; do not rewrite real execution metadata or installed skill copies during fixture tests.

## Investigations

2. [ ] Investigate a pre-commit hook that runs all tests and checks Markdown syntax and local links. Select existing Markdown/link tooling, and assess changed-file scoping and feedback runtime against the original full-test requirement before proposing a narrower alternative.


17. [ ] Clean up skills: remove `addy-*` skills and assess minimal bespoke replacements to reduce context usage.

19. [ ] Pull in the unslop skill from [poteto/noodle](https://github.com/poteto/noodle/tree/main/.agents/skills/unslop).


32. [ ] Update the published `commit` skill to require the committing LLM's model name and reasoning effort in commit messages. Verify with actual Codex and Copilot CLI evaluation runs covering commits made through each role's own commit workflow: Codex main agent, Codex subagent, Copilot main agent, and Copilot subagent. In each scenario, establish the agent's contribution, have that same agent perform a normal commit without prompting it to add model or effort metadata, and inspect the resulting Git commit message. Confirm it includes the actual observed model name and reasoning effort for the committing agent. Record CLI versions, selected models, selected reasoning efforts, transcripts, and actual committed messages. Do not infer metadata from host defaults; use observed session metadata. Before implementation, decide and document the message representation, how to handle unavailable model or reasoning-effort metadata, and how attribution applies when multiple agents contribute. Preserve existing commit-skill behavior and evaluate against its published source.

41. [ ] Add Microsoft Work IQ integration to the `accomplishment-report` skill. Reference: [microsoft/work-iq](https://github.com/microsoft/work-iq).

42. [ ] Research [TokenEconomizer](https://github.com/microsoft/TokenEconomizer).
