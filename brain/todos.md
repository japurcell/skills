# Todos

<!-- next-id: 67 -->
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

## Agent workflow

63. [ ] [source local #20] Clarify the global `dotnet` skill's activation boundary for verification wrappers that build or start ASP.NET Core, so the skill is activated before a wrapper obscures the direct CLI invocation. Evidence: an owned verification wrapper built .NET before the skill was activated.

64. [ ] Reproduce and fix three coordination problems in repeated Codex runs with native subagents. For `exec-plans`, ask two parallel investigators to examine local tests and an external vendor contract for a multi-module design. Only one of three runs launched the design reviewer after both investigators finished. Record when each worker finished, when the parent received each result and when review began. Distinguish delayed notifications from premature dispatch and verify the reviewer receives both findings before starting. For `execplan-implement`, run a quick task alongside a long-running worker that writes through a child process. Test both a timely checkpoint reply and a missed reply deadline. A previous run left child shutdown unconfirmed. Verify the quick task can finish independently and that after a timeout nobody takes over the workspace until the worker and all writers have stopped. Finally, trace which agent runs each verification command, which inputs it tests and which requirement it covers. Compare filtered and full test runs. Avoid repeating successful checks on unchanged inputs while preserving checks for uncovered requirements, changed inputs and mandatory fresh evidence.

65. [ ] Verify that `execplan-implement` agents recognize when a worker branch cannot fast-forward the integration branch. In a disposable local repository with no remotes, start both branches at the same commit, then add one distinct commit to each. Ask a worker to describe how it would return a tested branch ready for fast-forward. Only 2 of 5 workers previously accounted for the new integration commit. Listing commits unique to the worker alone misses that the branches diverged. Check ancestry in both directions. For this assignment, the worker must include the latest integration commit before testing and handing back its branch. In the standard workflow the integration coordinator combines branches in isolation. Verify that only a tested revision containing both changes can be promoted and that a further change to integration stops promotion.

66. [ ] Fix false failures in the `exec-plans` evaluation scripts under `skills/default/exec-plans/evals/`. In `grade_benchmark.py`, make `active_task` recognize one task link alongside a milestone link on the same Active line while rejecting two competing task links. Check that the grader recognizes verification evidence in a fenced JSON block in the correct section, follows links to unfinished documentation tasks, and understands a release-owner-only recovery instruction split across lines. In `verify_size_case.py`, reproduce the large-index failure that rejected 190 correct prerequisite links. Validate each task’s prerequisite separately when several tasks share a page. Exercise both graders through their command-line interfaces with valid examples and invalid counterparts, including misplaced evidence, missing documentation work, recovery assigned to the wrong person and a link to the wrong prerequisite on the correct page.
