# Skill sources and installation

- Published sources are `skills/default/` and opt-in `skills/forest-service/`. Archived bundles live under `skills/archive/`. Installers exclude them, and active skills, agents, and references must work independently of them. Repository workflows use `.agents/skills/`.
- The upstream projects own skills copied by [import-skill-repos.sh](../../scripts/import-skill-repos.sh) or [addy-install.sh](../../scripts/addy-install.sh), including renamed destinations under `skills/default/`. Direct evidence of a gap can support a suggestion to the upstream owner. Keep local skill edits within repository-maintained sources.
- Use [create-skill](../../skills/default/create-skill/SKILL.md) for bundle naming, frontmatter, and evaluation guidance.
- When editing a principle under `brain/principles/`, check for a [matching starter note](../../skills/default/brain-install/assets/brain/principles/). If one exists, follow the [brain-install refresh procedure](../../skills/default/brain-install/README.md#updating-shared-principles) before closing the edit.
- `handoff` and `exec-plans` remain independently usable, including separate eval bundles. Neither references or depends on the other; repository notes may link both. Maintain their graders through each workflow's own evaluation README; runtime skill instructions do not load evaluation guidance.
- `exec-plans` owns shared planning rules and never references its `execplan-implement` consumer. Each CLI runs from its own skill bundle. They share the [Schema v1 data contract](../../skills/default/exec-plans/references/schema.md), with [cross-bundle parity tests](../../scripts/tests/tooling/test_execplan_schema_parity.py) covering validation and receipt exchange.

Evidence: installers, checked 2026-10-20. Recheck when installation or packaging changes.
