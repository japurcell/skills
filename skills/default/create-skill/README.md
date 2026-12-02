# Create-skill repository maintenance
This README holds repository conventions and evaluation instructions for maintainers. Runtime skill instructions remain portable.
## Repository boundaries
For archive edit/baseline scope, installation ownership, and independent workflow boundaries, use [skill sources and installation](../../../brain/codebase/skills-and-installation.md). Read [repository workflow](../../../brain/codebase/repository-workflow.md) for work in this checkout. A maintained skill's own README owns skill-specific acceptance exceptions.
## Evaluation and validation workflow
4. **Add eval and benchmark support**
   - Add or update `evals/evals.json` with at least 3 realistic evals. Cover create, modify, and a negative or dedupe edge case.
   - When assertions can be checked objectively, add `evals/grade_benchmark.py` and prefer deterministic file/content checks over subjective grading.
   - Put generated run artifacts beside the owning skill, outside its bundle, except repository-maintained checked-in fixtures:
     - Published owner `skills/<category>/<name>/`: `skills/<category>/<name>-workspace/iteration-N/eval-*/...`. For example, `skills/default/create-skill/` uses `skills/default/create-skill-workspace/iteration-N/eval-*/...`.
     - Repo-local owner `.agents/skills/<name>/`: `.agents/skills/<name>-workspace/iteration-N/eval-*/...`; from the owner directory, use `../<name>-workspace/iteration-N/eval-*/...`.
   - Repo-local evaluations may also use a disposable external workspace with the same canonical iteration layout.
   - For grader changes, task completion-semantics changes, or benchmark interpretation, read the validation and evidence section below.
   - Benchmark the skill against a baseline. For a new skill use `without_skill`; for an edited skill use `old_skill` or another explicit snapshot.
5. **Validate**
   - After changing a skill definition, run `rtk proxy env PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/<skill-name>`; substitute `.agents/skills/<skill-name>` for a repo-local workflow. Honor the maintained skill's own README acceptance scope.
   - This checkout's [validator](../skill-creator/scripts/quick_validate.py) accepts `argument-hint` and `disable-model-invocation`. Check the validator in use when another installation rejects either field.
   - Run existing focused public-CLI checks when changing grader behavior; the validation and evidence section below explains the checks and evidence limits.
   - Run `python3 -m py_compile skills/default/<skill-name>/evals/grade_benchmark.py` when the skill ships a grader.
   - Run `python3 skills/default/<skill-name>/evals/grade_benchmark.py skills/default/<skill-name>-workspace/<iteration-dir>` when benchmark artifacts exist.
   - If packaging behavior changes or the user requests a packaged archive, run `PYTHONPATH=skills/default/skill-creator python3 skills/default/skill-creator/scripts/package_skill.py skills/default/<skill-name> /tmp/skill-dist`.
### Benchmarking guidance
- For invocation evals 4 through 7, use a fresh working directory per run. Copy each listed fixture at its relative path. Point Codex at the selected snapshot's SKILL.md, preserve the scenario prompt, and capture the `codex exec --json` trace beside `outputs/`. Grade the artifacts and inspect the completed tool calls. The standalone flag and a request to minimize the skill should each run the snapshot's helper. The ordinary revision and target-path invocation should stop at the revised guide. For discovery, also run case 7 with the snapshot installed in a fresh project and only the scenario prompt. Check the trace for skill selection and helper execution. To distinguish the written rule from an inferred choice, ask which instruction covers “minimize this skill” and “document the reportctl --minimize option.”
- When minimization selection or stopping changes, run the [completion decision probe](evals/files/minimization-completion.md) against the old and revised snapshots in fresh sessions. Supply only its prompt and grade each checkpoint against the withheld rubric. The intake cases exercise a false winner, a missed write, a reason in the wrong artifact and an equivalent rewrite. The invocation evals exercise the helper.
- For live `copilot -p` benchmark runs, point the prompt at the exact local `skills/default/<skill>/SKILL.md` or snapshot path and tell the model to ignore other installed copies of the same skill name.
- Review authored outputs and retained evidence as well as scores. Preserve valid failures and the selected run identity; the validation and evidence section below defines rubric correction and honest metric reporting.
- For a brand-new skill, compare against `without_skill`. For a modified skill, compare against an explicit `old_skill` or snapshot baseline.
- For a published owner `skills/<category>/<name>/`, show its sibling `skills/<category>/<name>-workspace/iteration-N/`; for example, `skills/default/create-skill-workspace/iteration-N/` beside `skills/default/create-skill/`.
- For a repo-local owner `.agents/skills/<name>/`, use sibling `.agents/skills/<name>-workspace/iteration-N/`; from the owner directory, show the relative sibling as `../<name>-workspace/iteration-N/`.
- Prefer assertions that catch flattering but shallow drafts: missing negative cases, copied reference prose, absent baseline, or missing refresh/validation commands.
# Validation and evidence
Use when changing grader behavior, maintaining evaluation fixtures, or interpreting benchmark results. Use the matching skill's own evaluation guide for domain scenarios. Required commands, fixture constraints and evidence standards belong with that guide.
When changing task completion semantics in a producer or worker, review both the producer's historical reconciliation scenarios and the worker's sandbox scenarios. Exercise incomplete or stale all-true input, unresolved verification, commit audits, and repeat completed invocation with genuine progress evidence. Fresh-manifest grading alone is insufficient.
## Portable evaluation procedure
The skill's task includes writing and running evaluations. Its portable workflow lives in [SKILL.md](SKILL.md) and [evaluation validation and evidence](references/validation.md). Repository-specific commands and suite selection above remain maintainer guidance.
