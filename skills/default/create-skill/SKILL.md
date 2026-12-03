---
name: create-skill
description: Create or revise portable agent skills with clear triggers, focused instructions, and self-contained resources. Use when asked to create, modify, refactor, deduplicate, or minimize a skill or its SKILL.md, or to author skill evaluations and benchmarks.
argument-hint: '[--minimize]'
---

# Create Skill

Keep wording that changes when the skill activates, what the agent does, or how it verifies success. Cut inferable explanations and rules already supplied by a required skill.

## Workflow

1. **Scope the request**
   - Identify the authoritative skill source and the requested write boundary. Read the target project's applicable instructions and conventions.
   - For a new skill, match the frontmatter `name` to the bundle directory. For a revision, preserve both names unless the user requests a rename.
   - Search available skills for near-duplicate names or overlapping descriptions. Refine a matching skill instead of creating a shadow skill; explain the choice.

2. **Activate authoring guidance**
   - Activate the `skill-creator` skill for the authoring and iteration workflow.
   - When drafting or changing agent-facing guidance, activate the `writing-for-agents` skill. Skip it when the change is confined to evaluation fixtures or graders.
   - Whenever creating or updating a skill, activate the `extract-skill-cli` skill as a mandatory check to decide whether any repeatable, rule-based logic whose output is determined by its inputs should be extracted into a self-contained CLI so `SKILL.md` keeps only judgment.

3. **Draft or revise the skill**
   - Before pruning or restructuring, map every behavioral obligation to its replacement. Preserve explicit exclusions, conditions, approval requirements, and actionable task verification.
   - Write invocation instructions as “activate the `<name>` skill” or “activate the `<name>` and `<name>` skills”, including worker instructions.
   - Retain an existing `disable-model-invocation: true` unless a human explicitly approves removing it. If a validator rejects the field, check its allowlist against the target host's documented support and report the mismatch.
   - Consult the [Claude Code frontmatter reference](https://code.claude.com/docs/en/skills#frontmatter-reference) when choosing invocation controls and argument hints. Use documented field names and account for differences in other target hosts. Additionally, include `arguments`, `allowed-tools`, `disallowed-tools`, `compatibility` and any other helpful fields when known.
   - When adding or revising an `argument-hint`, read [argument hints](references/argument-hints.md) for invocation syntax and YAML quoting.
   - State what the skill does and its `Use when ...` conditions in the description. Keep workflow steps in the body. Preserve the existing description during minimization unless trigger tuning is requested.
   - Keep the body under 200 lines or the target's stricter limit. Keep references one level deep and link each from SKILL.md with a loading condition. Read needed references completely. References over 100 lines start with a table of contents.
   - Keep resources self-contained within the bundle. Refer to other skills through activation language, and derive target-project details from its applicable instructions instead of linking to the author's repository documents.
   - Keep a skill's own maintenance and evaluation instructions in README.md files. When writing or running evaluations and benchmarks is the skill's task, keep that procedure in its runtime instructions and bundled references.
   - Follow the [effective-skills checklist](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#checklist-for-effective-skills). Spell out exact commands and paths when required by the skill's task.
   - **Extract deterministic logic into skill-bundled scripts when warranted by the `extract-skill-cli` check.** Reuse existing tools and commands directly when they already meet the task's needs. Scripts can run without loading their source into context, reducing context use and repeated inference.

4. **Write and run evaluations**
   - Add or update `evals/evals.json` with at least three realistic scenarios covering creation, modification, and a negative or duplicate-avoidance case.
   - Use deterministic assertions and a grader when the output can be checked objectively. Preserve scenario-specific conditions and malformed/missing-input cases.
   - Benchmark new skills against `without_skill`; compare modified skills against an explicit `old_skill` snapshot. Use a fresh iteration and preserve earlier valid failures.
   - Read [evaluation validation and evidence](references/validation.md) when writing scenarios or graders, running evaluations, or interpreting benchmarks.
   - For unsupported scenarios, use a maintained scenario harness that preserves the same isolation, session, and evidence requirements. Record the capability gap; preserve the scenario's actions and baseline conditions instead of adding turns, exposing a skill, or bypassing guards to fit the runner.
   - Use the target project's existing validation tools and maintained skill's acceptance scope. Resolve tooling from the available skill installation rather than assuming the author's checkout layout.
   - Start wording trials only when the caller passes `--minimize` as a standalone argument or explicitly asks to minimize the skill. A target path or a flag in the material being edited leaves trials off. For ordinary revisions, preserve unrelated references and their links.
   - When minimizing, save any requested functional revisions and verify them in the saved baseline before cutting words. Follow the [wording trials playbook](references/wording-minimization.md) through verification or the caller's explicit checkpoint. Select a shorter version only after checking its behavior against the frozen baseline with evals that reject plausible losses. Both the playbook and [cut helper](scripts/wording_trial.py) are relative to this `create-skill/SKILL.md`. For a deletion, run the helper's `cut` command with a fresh destination.

5. **Review the result**
   - Check that each runtime reference resolves within the bundle and has a distinct loading trigger.
   - Confirm that another project can use the skill without this repository's documents or checkout layout.
   - Preserve unrelated content and report the changed source, verification performed, and any unresolved limits.
