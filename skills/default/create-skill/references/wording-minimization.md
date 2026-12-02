# Minimize skill wording

1. **Freeze the baseline.** Snapshot the complete bundle, dependencies and input fixtures outside the source tree. Preserve frontmatter, especially the trigger description, unless trigger tuning was requested. For new skills retain both the uncut draft and a without-skill control.
2. **Map the original obligations.** For each requirement, record its original wording, the decision it changes, the smallest distinguishing case, and the observable result. Include discovery cues, evidence available at the decision, scope and fallback, timing, and the content and location of required outputs. Credit a dependency only if the workflow loads it before the decision and it supplies the same rule.
   - Give the agent facts it would actually have. When a condition controls the action, exercise both sides without naming the intended choice. Grade the actual write, timing or tool trace when action is required. For orchestration, inspect worker identity and ordering. Grade a required explanation in its designated artifact or final field, even if it appears elsewhere in the trace.
   - When a cut removes or generalizes wording that carries an obligation, test the grader on a plausible near miss. Withhold the required action, change its scope or timing, or omit the reason from its required location. The relevant assertion must fail, and an equivalent correct result must pass. If a candidate can guess the desired action, also check whether its instructions or a required dependency still supply the rule. Keep the original wording wherever the evidence cannot distinguish the behaviors.
3. **Establish the comparison.** Use the target's documented harness, grader and acceptance scope. Record provider, CLI version, model, effort, capabilities, prompt, fixture revision and bundle identity. Reuse retained baseline runs when those inputs match. Verify baseline evidence for every obligation before attributing a failure to a cut. For an existing skill, a without-skill control is optional for identifying native defaults.
4. **Try one reduction.** Start with duplicated rules, then look within each passage for shorter phrasing and across passages for instructions that can be combined. Try the largest meaningful reduction first. Change one independently testable decision or passage in a copy of the current shortest passing bundle. Use the helper below for deletions. For a rewrite or merge, edit the copy directly and retain its diff against the parent. Run its distinguishing case in a fresh isolated project. Use Codex by default and reserve Copilot runs for requested or provider-specific evidence. Reuse results only for identical candidates and conditions.
5. **Decide from the evidence.** Record the candidate hash, parent, cut, body words, case, run path, observed decision and verdict. Keep raw outputs, traces, grader results and failed candidates. A failed obligation rejects the cut. Repeat a borderline pass in a fresh session when evidence is indirect, outcomes disagree or the model could succeed through a different path. If outcomes differ, retain the wording and describe the variance. Mark missing capabilities or inconclusive evidence unresolved.
6. **Continue or close the search.** After an accepted reduction, rescan the shortened text for newly overlapping rules. After a rejection, try the next independent reduction. Before final verification, review the body and every runtime reference, including overlaps across files. Minimize each in-scope runtime reference. Inline references one at a time. Subtract the current body length from its line limit. Inline a complete reference only if its net addition fits that remaining space. Preserve its conditions, rebase relative links, update callers and delete the inlined file. Recount before the next merge. With 40 lines free and two 25-line references, inline one and keep the other linked under its loading condition. For each remaining meaningful reduction, identify the failed trial, the obligation it would lose, or the concrete evidence gap that prevents judging it. If a plausible rewrite or merge still has a runnable distinguishing case, run it now. A blocked case leaves independent trials available.
7. **Verify preservation before ranking.** Compare the exact finalist directly with the frozen original, across all cuts. Use the suite’s `preservation` case to record that comparison. For every changed obligation identify the surviving instruction and its distinguishing result. Ask what the original allowed that the finalist now requires, and which cases the original covered that the finalist now excludes. Turn each concrete counterexample into a preservation eval and run it on both versions. For optional actions, grade whether both choices remain permitted, even when both agents happened to choose the same action. A ledger winner covers only declared cases. If a rule, branch or required output has no discriminating assertion, add one and run it on both versions under matching conditions. Reject a demonstrated loss. Restore unproven guidance, revisit affected reductions, and retest the restored bundle. Run the full applicable suite on the exact finalist, including end-to-end checks where applicable. Only then rank passing bundles by total runtime prose (body plus reference docs, counted once). The helper ranks body words only. Report old and selected body and total runtime-prose word counts, selected runs, and the evidence for stopping. Claim the shortest version tested. Report token usage only when measured.

## Prepare a candidate offline

Use Python 3.9+ with the standard library. Set `helper` to this skill's [scripts/wording_trial.py](../scripts/wording_trial.py), `baseline` to the trusted self-contained bundle and `work` to a fresh external trial directory. For example, with a skill containing “Explain local fallback.” in its body, run the following.

```sh
mkdir -p "$work"
python3 "$helper" cut "$baseline" "$work/cut-local" 'local ' > "$work/cut-local.json"
diff -u "$baseline/SKILL.md" "$work/cut-local/SKILL.md"
```

The helper copies the complete bundle, preserves frontmatter bytes and deletes an exact body substring occurring once. For repeated text, use a manual contextual edit in a fresh copy and inspect the diff. Give each trial and its JSON file a new name. No stdin. Standard output contains JSON with both SKILL.md hashes, body word counts and cut text. Diagnostics go to standard error. Exit 0 indicates success, exit 2 an invalid invocation or preparation error. Use `--help` for arguments. The expected one-line change gives `diff` exit 1. Run the maintained scenario harness against the candidate to obtain behavioral evidence.

## Reuse evidence and select a candidate

Declare the applicable suite in a JSON file. Include a `preservation` case from the start. Its immutable input identifies the original bundle and contains the obligation map and acceptance criteria. Leave its verdict pending while exploring cuts. Record a pass only after the step 7 comparison for that exact bundle, or a failure for a lost obligation. When the comparison uncovers missing coverage, freeze the new cases and rubric before grading either version. Paths resolve relative to that file. Each value names a file or self-contained directory of immutable inputs.

```json
{"conditions":"session-inputs","cases":{"directory":"cases/directory","fallback":"cases/fallback","preservation":"cases/preservation"}}
```

Place provider settings, tool versions, harness and grader revisions, shared prompts and external dependency snapshots in the conditions input. Put each case's prompt, fixtures and rubric in its case input. Keep candidates, ledger, run outputs and conditions in separate locations. Supply only trusted regular files and directories. Freeze read-only inputs before launching the harness and use the same snapshots when recording its result.

```sh
python3 "$helper" status "$suite" "$work/runs.db" "$baseline" "$work/cut-local"
python3 "$helper" record "$suite" "$work/runs.db" "$work/cut-local" fallback fail "$run_dir"
```

Use one unique evidence path per independent execution, containing the grader result and supporting artifacts. Record a clear pass or failure after inspecting the evidence. Record an indirect or uncertain pass as `borderline`. Record unavailable capabilities as `blocked` with the diagnostic. Skip blocked cases until conditions change or fresh evidence shows the capability is available. The ledger rejects duplicate evidence paths and keeps earlier verdicts. Use fresh, immutable paths for later runs.

Run `status` again after each result. It hashes complete candidate trees, conditions and case inputs, then verifies retained evidence for matching identities. Reuse `passed` cases, run `pending` cases and give `repeat` cases an independent execution. Inspect changed or missing evidence and restore the original artifact before relying on its verdict. Any recorded failure rejects that candidate under those conditions, including mixed pass/fail results. Stop spending runs on a rejected candidate. The winner has the fewest body words among supplied candidates passing every declared case; input order breaks ties. A null winner leaves each outstanding decision visible under `cases`. The helper verifies evidence for the cases declared. Use the original-obligation comparison in step 7 to establish that those cases cover the behavior being preserved.

For an existing grader that writes `grading.json` with boolean `expectations[].passed` and integer `summary.passed`, `failed` and `total`, import its verdict directly. The CLI verifies nonempty, consistent results and retains the run directory as evidence. For other grader schemas, map the documented verdict field to `pass` or `fail` with that harness's existing tooling.

```sh
python3 "$helper" record "$suite" "$work/runs.db" "$candidate" "$case" graded "$run_dir"
```

An unavailable provider yields a diagnostic instead of a grade. Record it once so future status checks can skip the run.

```sh
python3 "$helper" record "$suite" "$work/runs.db" "$candidate" "$case" blocked "$diagnostic"
```

A blocked case leaves the candidate ineligible. Changed conditions create a fresh pending case. If independent evidence shows that a transient outage ended under identical settings, retain that evidence with a fresh execution and record its result; the ledger preserves both observations.
