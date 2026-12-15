# Validation levels and routes

- Choose the narrowest existing maintained suite via `rtk proxy python3 scripts/test-all.py --list` and `--help`. Run `rtk proxy python3 scripts/test-all.py` for aggregate integration when warranted and prerequisites exist; formatting and live model evaluation remain separate checks.
- Run the aggregate suite from a clean local clone of the revision when workers are editing the workspace or ignored eval artifacts have accumulated. The generated-hook tests snapshot the entire checkout and briefly modify generated files. Concurrent writes can trigger a repository-wide diff and stall an otherwise passing test.
- Missing prerequisites are errors, never passing skips. Record command, OS, interpreter/provider version, exit status, and decisive result. The aggregate runner supports macOS/Linux; native Windows uses dedicated workflows.
- Label hypotheses as candidates until an artifact supports them. When stronger certainty is requested, obtain a new relevant file view, search, or validation result. Verify a removed branch with one targeted search; repeat tests only for changed source, failures, or unresolved concerns.
- Preserve failing cases and evidence; never weaken surviving tests to claim success.
- For the [test-quality checks](../principles/prove-it-works.md#code--features), run the named test against disposable copies and record the observed pass or specific failure in the audit evidence. Keep the maintained fixture pointed at the shipped code.
- For targeted skill evaluations, start with the smallest matched pilot that can answer the question on the required providers. Inspect its raw responses and artifacts directly before building custom automation or scaling repetitions; expand only when the pilot identifies a verification gap or a need for more observations.
- Keep frozen baseline snapshots and corpus manifests outside `iteration-*` directories. [Workspace cleanup](../../scripts/cleanup-skill-workspaces.sh) prunes older iterations, so a baseline stored inside one can disappear before replay.
- Before accepting committed native evidence, replay its grader from a clean Git export, not just the working directory. Nested fixture repositories can make `git add` omit files, and text conversion can alter CRLF snapshots. Verify expected paths are indexed and preserve raw bytes with a workspace-local `* -text` attribute; the [papercuts evidence contract](../../skills/default/papercuts/evals/README.md) records the verified procedure and limits.

- When a skill makes a step discretionary, isolate the reason an agent would still have to act. Use a low-risk case where judgment alone could justify skipping the step, then vary only the mandate or authorization. Grade whether the agent treats the action as required and record separately whether it chose the right action. The [performance commit cases](../../skills/default/addy-performance-optimization/evals/evals.json) illustrate the difference.

For Codex evaluations that require native workers, use persistent synthetic sessions for both sides of a comparison. In Codex CLI 0.177.4, ephemeral planning runs reported `no rollout found` during worker launch. The [matched planning runs](../archive/plans/skill-routing-and-verification/plan.md#outcomes-and-durable-lessons) completed with persistent sessions. Inspect the final saved task graph as well as the response. The original planner asked for a decision and still produced runnable tasks before receiving one.

## Select by changed area

| Changed area | Guidance |
| --- | --- |
| Shared hook runtime/registration | [Hook source checks](hook-testing.md) |
| Hook input/output, forwarding, and diagnostic audit behavior | [Hook tests](hook-testing.md) |
| Installed provider event delivery/visible messages | [Live-hook evidence](live-hook-testing.md) |
| Skills, graders, evaluation artifacts | [Repository validation commands](../../skills/default/create-skill/README.md#evaluation-and-validation-workflow) and [evaluation evidence](../../skills/default/create-skill/references/validation.md) |
| Subagent routing, deadlines and shutdown | Run the [offline controls](../../scripts/tests/orchestration/README.md). Use the [native dispatch replay](../../scripts/tests/orchestration/native-gate.md) for worker selection and the [two-worker lifecycle replay](../../scripts/tests/orchestration/native-lifecycle.md) for deadline and last-write evidence. |
| Shell/Python helper scripts | [Script validation and fixtures](script-testing.md) |
| Bash/PowerShell installers and agent conversion | [Installer validation](installer-testing.md) |
| User-facing installation and installed assets | Activate the `verify-skills` skill |
| PowerShell/native Windows behavior | [PowerShell parity and native proof](powershell-installers.md) |

Evidence: restored `.agents/instructions/testing.md` scope at `092038394a2e3bb0cc21fffdec2eb60a12cece29`; [maintained runner](../../scripts/test-all.py) and linked suites checked 2026-10-21. Recheck when suite ownership, prerequisites, platform support, or validation routes change. The table selects checks; it does not assert they passed.
