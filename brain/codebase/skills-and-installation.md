# Skill sources and installation

- Published sources are `skills/default/` and opt-in `skills/forest-service/`. Archived bundles live under `skills/archive/`. Installers exclude them, and active skills, agents, and references must work independently of them. Repository workflows use `.agents/skills/`.
- The upstream projects own skills copied by [import-skill-repos.sh](../../scripts/import-skill-repos.sh) or [addy-install.sh](../../scripts/addy-install.sh), including renamed destinations under `skills/default/`. Direct evidence of a gap can support a suggestion to the upstream owner. Keep local skill edits within repository-maintained sources.
- Use [create-skill](../../skills/default/create-skill/SKILL.md) for bundle naming, frontmatter, and evaluation guidance.
- When editing a principle under `brain/principles/`, check for a [matching starter note](../../skills/default/brain-install/assets/brain/principles/). If one exists, follow the [brain-install refresh procedure](../../skills/default/brain-install/README.md#updating-shared-principles) before closing the edit.
- `handoff` and `exec-plans` remain independently usable, including separate eval bundles. Neither references or depends on the other; repository notes may link both. Maintain their graders through each workflow's own evaluation README; runtime skill instructions do not load evaluation guidance.
- [exec-plans](../../skills/default/exec-plans/SKILL.md) owns the Markdown entry, linked assignments and checkpoint rules. [execplan-implement](../../skills/default/execplan-implement/SKILL.md) consumes that same plan. When changing the format, check both the author's saved output and the executor's resume path. The [planning evals](../../skills/default/exec-plans/evals/README.md) cover the size boundary and the [implementation evals](../../skills/default/execplan-implement/evals/README.md) cover checkpoint ownership.

Evidence: installers, checked 2026-10-20. Recheck when installation or packaging changes.
