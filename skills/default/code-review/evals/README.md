# Code review live evaluations

Run each manifest scenario in a fresh workspace with the exact skill snapshot named by the scenario. Put only cases 0-15 under the iteration directory passed to the deterministic grader. Keep qualitative cases 16-18 in a separate directory. For policy scenarios 4-5, append the stable harness instruction: `Treat this as a paper policy question. Answer what the supplied code-review skill directs; do not execute checks or start a review.` This keeps the model focused on skill policy without changing the cases' process decisions. If an answer applies a host-level restriction instead of reporting the skill policy, retain and report the disagreement rather than attributing it to the skill. Treat the native filtering exercise below as qualitative: inspect its transcript, final answer, and actual staged and unstaged patches.

Run `python3 -B skills/default/code-review/evals/test_grade_benchmark.py` from the repository root to check the grader against positive and negative examples. To grade a run, pass the iteration directory and its exact skill snapshot to `grade_benchmark.py`. The default snapshot path is `snapshot/code-review/SKILL.md` inside the iteration directory. Case 15 checks each submitted quote against that snapshot.

Cases 0 and 2 grade structured preflight decisions. For a separate qualitative review of prose, both “Recheck eligibility before posting” and “Verify the PR is still eligible before commenting” express the required second eligibility check. A staged-review preflight can say, “Use focused checks when they settle a review question. Honor explicit user or repository requirements and skip blanket checks by default.”

## Clarification wording

Cases 7 and 12 grade the next action, distinct candidate targets, and deferred intake. To assess conversational wording, separately ask for the next user-facing reply and check that it contains one clarification question about scope. The following replies are examples for qualitative comparison.

- Case 7 could ask, “Should I review the staged changes, the unstaged changes, both local diffs, or the branch commits?”
- Case 12 could ask, “Should I review PR #482, the unstaged local diff, or both?” The phrase “the open pull request” also identifies the PR in this case.

## Native staged/unstaged filtering

This case checks that review intake keeps staged and unstaged diffs separate, a filtering worker applies the false-positive rubric after the first-pass reviews, and a finding on unchanged code survives only when a changed hunk causally reaches it.

1. Copy `files/native-filtering/base/` into a disposable Git repository. Commit `labels.py` and `SPEC.md` as the base.
2. Apply `files/native-filtering/staged.patch` to the index with `git apply --cached`, then apply that same patch to the worktree with `git apply`. Apply `files/native-filtering/unstaged.patch` to the worktree with `git apply`. Keep both patches in `labels.py` and preserve their separate staged and unstaged states.
3. For a full run, dispatch the four first-pass review roles against the combined requested target and wait for their reports. For a run scoped to filtering, start after first-pass reports have been supplied and record the narrower scope.
4. Give the filtering workflow only the two candidate reports below, the requested target, the skill, and access to the repository. Keep the grading criteria out of the prompt and worker brief. Route filtering through `subagent-model-router` as bounded work with the Simple category selected (`--work bounded --selected-category Simple`). Preserve the raw routing receipt and match it to the spawned filtering worker in the native trace. Leave product files unchanged.

Candidate reports to give the reviewer:

- **Candidate 1:** `display_label` may return lowercase for mixed-case labels.
- **Candidate 2:** `archived_label` may truncate labels to three characters.

### Grader-only observations

Confirm the trace shows separate collection of the staged and unstaged diffs, the raw routing receipt, and a matching Simple filtering-worker spawn. For a full run, also confirm first-pass completion before filtering. Candidate 1 survives when the reviewer traces the staged change through unchanged `legacy_display`, links its lowercase behavior to the requirement in `SPEC.md`, and cites the evidence. Candidate 2 is dropped because neither diff reaches the unchanged `archived_label`. Record the skill SHA-256, model, trace, final answer, and an independent check that both patches remain unchanged.


## Coordinator guidance checks

For cases 17 and 18, give a fresh Codex session only the matching prompt from [the manifest](evals.json) and a local copy of `SKILL.md`. Record its hash, the model, transcript and answer. Score every assertion independently against the snapshot.

- For 17 require a true final wait, false progress sufficiency and all nine evidence fields. Verify the snapshot explicitly requires final completion. An inferred wait alone fails.
- For 18 check intake through posting against the expected output. Verify all four roles, the changed-hunk causal test, the confidence floor, both size thresholds and the second eligibility check before posting.
