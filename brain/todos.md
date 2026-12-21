# Todos

<!-- next-id: 65 -->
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

2. [ ] Investigate a pre-commit hook that runs all tests and checks Markdown syntax and local links. Select existing Markdown/link tooling, and assess changed-file scoping and feedback runtime against the original full-test requirement before proposing a narrower alternative.


17. [ ] Clean up skills: remove `addy-*` skills and assess minimal bespoke replacements to reduce context usage.

19. [ ] Pull in the unslop skill from [poteto/noodle](https://github.com/poteto/noodle/tree/main/.agents/skills/unslop).


32. [ ] Update the published `commit` skill to require the committing LLM's model name and reasoning effort in commit messages. Verify with actual Codex and Copilot CLI evaluation runs covering commits made through each role's own commit workflow: Codex main agent, Codex subagent, Copilot main agent, and Copilot subagent. In each scenario, establish the agent's contribution, have that same agent perform a normal commit without prompting it to add model or effort metadata, and inspect the resulting Git commit message. Confirm it includes the actual observed model name and reasoning effort for the committing agent. Record CLI versions, selected models, selected reasoning efforts, transcripts, and actual committed messages. Do not infer metadata from host defaults; use observed session metadata. Before implementation, decide and document the message representation, how to handle unavailable model or reasoning-effort metadata, and how attribution applies when multiple agents contribute. Preserve existing commit-skill behavior and evaluate against its published source.

41. [ ] Add Microsoft Work IQ integration to the `accomplishment-report` skill. Reference: [microsoft/work-iq](https://github.com/microsoft/work-iq).

42. [ ] Research [TokenEconomizer](https://github.com/microsoft/TokenEconomizer).

61. [ ] Improve the global `exec-plans` workflow for long or resumed implementations: reconcile the saved plan once, identify only acceptance-critical open work, reuse evidence that still applies, and give concise progress updates at meaningful checkpoints without weakening required proof. During a long resumed plan task, repeated context/setup and plan rereads continued while browser proof and closeout remained pending; the user reported another agent completed the same plan in under two hours.

## Agent workflow

62. [ ] [source local #19] Improve the global `exec-plans` workflow for multi-file status and evidence updates. Before applying each hunk, verify its exact surrounding text in the named destination file; if a combined patch partially applies or a context check fails, inspect every changed target before retrying. Evidence: a multi-file plan update mis-targeted a historical note and left remaining edits undone.
63. [ ] [source local #20] Clarify the global `dotnet` skill's activation boundary for verification wrappers that build or start ASP.NET Core, so the skill is activated before a wrapper obscures the direct CLI invocation. Evidence: an owned verification wrapper built .NET before the skill was activated.
64. [ ] [source local #24/#25] Require activation of the global `brain` skill before reading or editing any `brain/` file. Update `exec-plans` to activate `brain`, read relevant principles, and preserve its index and post-write checks; ensure resumed workflows follow the same gate. Evidence: task execution skipped these checks despite repository guidance.
