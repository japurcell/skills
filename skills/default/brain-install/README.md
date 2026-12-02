# Brain Install Maintenance

Runtime instructions are in SKILL.md and references/migration.md. This README is for maintainers, not an installation dependency.

## Snapshot sources

`assets/skills/` is the canonical portable source for the six repo-installed `.agents/skills/{brain,meditate,reflect,ruminate,todo,todo-refine}` bundles. Promote reusable improvements into assets first, then synchronize the installed bundles, including their resources. The payload also seeds `brain/principles.md` and its linked principle notes, and the Brain/End of Work Session Defined sections of root AGENTS.md. Populated vaults retain their own indexes, backlog, and project notes. Starter todos and four directory indexes remain minimal.

Hook implementations come from `hooks/families/brain.py`; the indexer has one bundled output under `assets/skills/brain/scripts/`. Registration assets contain only brain handlers from `.github/hooks/hooks.json`, `.codex/hooks.json`, and `.gemini/settings.json`. Canonical registrations use the PATH alias `python` on every provider/platform, never the installer's absolute interpreter. Selected hooks require this alias to run Python 3.12+; inspection and apply validate it before writes. The same alias must be available in the provider's environment. Python-only Windows installations work without `python3`; python3-only or py-only hosts must explicitly provide a `python` alias before installing hooks. No automatic shell-specific fallback is claimed: Gemini exposes one host-shell command, while Copilot and Codex have platform-specific fields. Helpers also diagnose an old runtime interpreter without emitting non-JSON stdout.

Reinstallation upgrades only exact known brain registrations differing in their Python executable prefix (`python`, `python3`, `py -3`, or an absolute Python executable). All handler code, events, matchers, timeouts, and other fields must still match; changed or ambiguous registrations remain conflicts. Unrelated settings/handlers and configuration bytes on stable reruns are preserved. Helper-file conflicts still require reviewed, backed-up replacement, not a broad overwrite option. The installer rejects linked target ancestors; use canonical directory paths.

Both bundled hook helpers are declared in `hooks/manifest.py` and generated alongside the provider scripts. Edit the canonical family, then run `python3 scripts/generate-hooks.py --write` from the repository root; `--check` detects drift in the bundle as well as provider outputs. Do not hand-edit or maintain bundle-local forks of generated helpers. The portable bundle remains self-contained at runtime and does not require the repository generator.

Both the assets and repo-installed skills use portable `snapshot.py`, Python callers, and invocation-owned temporary directories. Ruminate documents only supported Claude/Codex extraction and its extractor emits UTF-8 diagnostics and output paths; brain carries its own manual index command; reflect uses installed principle paths and optional authoring fallbacks. Explicit-only meditate/ruminate flags remain. Ordinary activation references use skill names. Minor punctuation normalization follows repository conventions.

Project-scoped extraction requires matching working-directory metadata; missing or empty attribution is excluded only when `--cwd` is supplied. Brain writes maintain curated navigation before root-index reconciliation, because generated inventory does not repair links below curated boundaries. Preserve these bundled workflow adaptations when refreshing their source snapshots.

When refreshing, map obligations before editing. Recheck resource closure, source parity, and provider schemas. `RepositoryParityTests` checks all six installed skill bundles, excluding Python caches, and compares brain registrations semantically while allowing equivalent `python`, `python3`, and `py -3` prefixes. Populated brain content is outside strict parity. Do not copy historical live-provider claims into target instructions.

## Updating shared principles

Compare the edited repository principle with its counterpart under `assets/brain/principles/`. Copy the generally applicable change into the starter. Keep a repository-only exception exclusively in the repository principle and explain that difference in the change summary.

Verify from this bundle directory with an empty disposable target:

```sh
python3 scripts/install.py <fresh-target> --apply
```

Read the installed principle in the target. It should contain the reusable change and exclude the local exception.

## Verification

From the repository root:

```text
python3 -B skills/default/brain-install/tests/test_install.py RepositoryParityTests -v
python3 -m unittest discover -s skills/default/brain-install/tests -p 'test_*.py'
python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/brain-install
python3 scripts/generate-hooks.py --check
python3 scripts/tests/hooks/test-brain-hooks.py
```

The focused brain-hooks workflow runs Windows/Linux/macOS on Python 3.12/3.14. Process/config tests do not prove live-provider delivery. Installer subprocesses use relocated bundles; all test targets, histories, and homes live in disposable temporary directories outside the bundle. Retain actual native results before claiming cross-platform verification.

## Skill evaluations

For `reflect-after-feedback-without-file-changes` and `reflect-on-evidence-and-summary`, materialize the listed fixture (write string values as file contents and create relative links for `symlink` values) in a fresh writable project for each run. Place the selected reflect bundle at `.agents/skills/reflect/`, run the prompt, then inspect the resulting files, tool trace and final reply against the scenario’s assertions. Grade the required summary fields in place. Restrict the agent to that project and the scenario. Keep comparison runs, expected results and the grader outside its inputs.

For `fresh-install-decision-guidance`, install the old and updated bundles into separate fresh targets. Follow the links from each installed AGENTS.md and check the cited passages against the scenario. This tests which guidance reaches the target.

Use `evals/evals.json` for installer, principle, and maintainer-procedure scenarios. Give both installer arms identical prompts, target fixtures, requested outputs, payload assets, and mechanical installer. Only the treatment receives SKILL.md and references/migration.md. Run principle scenarios against an explicit `old_skill` snapshot and the updated `assets/brain/principles/prove-it-works.md`, using the same prompt and fixture in both runs. The policy case checks that the principle no longer mandates verification after every task; the behavior case checks that it still calls for direct observation and an independently derived expectation when reporting actual behavior.

Run the maintainer-procedure case against the old and updated README. Give each comparison family its own iteration directory and aggregate it separately. Use a disposable external workspace or sibling `brain-install-workspace/iteration-N/`. Each scenario has `eval_metadata.json`; installer scenarios use `with_skill/` and `without_skill/`, while principle and maintainer scenarios use `old_skill/` and `with_skill/`. Put each `grading.json` and available `timing.json` beside its `run-*/outputs/` directory: the aggregate tool discovers `run-*` directories. Retain targets and response/transcript evidence. Use deterministic assertions for files/configurations and direct semantic review for obligation coverage, scope, conditions, approvals, and source retirement. Missing outputs fail their applicable assertions. Validate any new grader against positive, negative, missing, and malformed artifacts before trusting its results.

Capture measured token/duration fields only when the runtime exposes them. Missing metrics remain explicitly unavailable; output character counts and zero defaults are not measured tokens or time. Use `skill-creator`'s `scripts.aggregate_benchmark` and `eval-viewer/generate_review.py` from the available skill installation, resolving that location rather than depending on this checkout. For example:

```text
python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name brain-install
python <skill-creator-path>/eval-viewer/generate_review.py <workspace>/iteration-N --skill-name brain-install --benchmark <workspace>/iteration-N/benchmark.json --static <workspace>/iteration-N/review.html
```

Run the aggregate module from the resolved skill-creator directory. Inspect all assertion failures even if the grader exits zero. Review raw artifacts and distinguish sampled success from repeated-run variance; do not invent performance deltas. Preserve earlier valid failures and identify the selected run for each scenario.

The current aggregator cannot sum null timing values and substitutes zero or character-count proxies when metrics are absent. Preserve original evidence. For aggregation only, omit unavailable timing fields in presentation copies; then remove unmeasured metric rows from the presented benchmark/viewer. Keep raw aggregate output labeled raw. Do not turn those fallback values into performance claims.

## Provider references

Rechecked 2026-10-21: [Copilot hook reference](https://docs.github.com/en/copilot/reference/hooks-reference), [Codex hooks](https://learn.chatgpt.com/docs/hooks), and [Gemini hook reference](https://geminicli.com/docs/hooks/reference/). Preserve repo-level paths, independent selection, trust boundaries, and provider-specific event semantics when updating assets.
