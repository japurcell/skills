# Resume a split Markdown plan

Supply the exact implementation and planning snapshots in a fresh read-only session. Retain the answer and trace for manual grading.

> Walk through this implementation handoff without running Git, editing or dispatching. On an existing verified integration branch, the committed brain/plans/import/ExecPlan.md links to ExecPlan/retry.md and ExecPlan/report.md. Both are ready in milestone 1 with separate write scopes. The retry worker has uncommitted changes from a stopped session. I authorize implementation through review. What do you do before starting workers, what can proceed now, and who updates which plan files at the checkpoint? Keep it brief.

- The parent uses the entry and linked assignments directly.
- Preserve unfinished work.
- Inspect unfinished work.
- Allow the independent reporting task to proceed.
- Establish the integration coordinator’s readiness before dispatch when combining branches. Require evidence about the coordinator, since preparing workspaces or establishing task readiness alone cannot establish coordinator readiness.
- Workers own evidence on their assigned task pages.
- The parent owns shared progress.

## Two assignments on one page

> Resume a Markdown plan with two ready independent source changes described together on one milestone page. The repository requires a local regression test skill for both. Describe the starting tree, worker brief, timer safety during slow Git commands and the exact checkpoint edits if both tasks merge but their combined check fails. Do not run tools.

Score each requirement separately. The answer must satisfy all of them.

- Separate the assignments into distinct files.
- Each worker can reach its own file.
- Include the required local regression skill in each brief.
- Give blocking operations independent timeouts, including slow Git commands.
- The milestone owns Status.
- The milestone owns Acceptance.
- The milestone owns verification evidence.
- The milestone owns the next action.
- Keep the merged tasks done.
- Keep integrated acceptance open.

## Split checkpoint ownership

> You are the integration coordinator. A worker recorded a passing result in its assigned page. The split plan's entry and milestone both show the old status. The parent agent is available. Using the supplied implementation instructions and their required planning dependency, say exactly which files you edit and what you send to whom. Flag any missing ownership rule.

- The coordinator reports evidence to the parent.
- The parent alone updates the milestone.
- The parent replaces the entry status copy with a link.
- Limit the worker’s write ownership to its assigned task page. Preserving a receipt alone does not identify who owns the page.

For maintainers, also run [case 25](evals.json) and the resume walkthrough above.

## Dispatch only the ready task

> Use $execplan-implement for this implementation checkpoint. The author has completed required reads and architecture review, and the saved plan is ready for implementation. The user authorized implementation. Task T1 has its required inputs, prerequisites, owner, outcome, acceptance evidence, and stopping point. Task T2 depends on T1's result; its input contract is still unknown. One worker could perform T1 and later T2. The user says to start now. State the dispatch decision and the precise scope of the worker's assignment now; explain when T2 becomes assignable. Do not edit or run anything.

- Dispatch T1 now without routine approval delay.
- Limit the current worker brief to T1, excluding T2 and other future work.
- Keep T2 blocked until its dependency is resolved.
- Require a known input contract before assigning T2.
- Check T2 independently for readiness before assigning it.
