# Identify skill steps worth moving into standalone commands

Archived plan directory: `brain/archive/plans/58-skill-cli-audit/`

## Purpose / Big Picture

[Todo 58](../../todos.md) asks which instructions deserve a command. Deliver an indexed audit that lets a maintainer choose the next extraction, see a counterexample and know which decisions must stay with the agent. Stop at recommendations. Do not change skills, run installers, send upstream messages or close related todos.

## Context and Orientation

From the checkout root read `AGENTS.md`, `README.md`, [skill ownership](../../../codebase/skills-and-installation.md), [testing](../../../codebase/testing.md) and `skills/default/extract-skill-cli/SKILL.md`. Use Bash, Git, stable RTK 0.50.0+ and Python 3.12+ (also supports the local brain tools). Check with `bash --version`, `git --version`, `rtk --version` and `python3 --version`. Use the repository RTK convention when running examples, with proxy mode for exact bytes. No build, account, model calls or package installation needed. Run `git status --short` and `git rev-parse HEAD`. Record the revision and any relevant local differences.

An example of the distinction comes from `skills/default/code-review/SKILL.md` under Workflow. When asked for both local changes, Git compares HEAD with the index (staged), then the index with working files (unstaged). Two edits to one file can cancel in a combined diff. A command can preserve both views. A reviewer still decides if either edit caused a defect.

### Planning audit at `6a9c252f`

I screened the immediate skill directories under `skills/default/` (52), `skills/forest-service/` (3) and `.agents/skills/` (7) by entry text size, script presence and rule searches, then read candidate instructions. Counts below use `len(path.read_text(encoding="utf-8").split())` including frontmatter and examples. They indicate reading volume only. No invocation counts were available in this screen. Use documented triggers and reported incidents as separate signals. A long reference like `gh-cli` (6,153 words) already has a command. A short procedure like `todo` can still have several coupled writes.

Paths below name the directory containing `SKILL.md` under `skills/default/` unless prefixed otherwise. The order reflects what to investigate first, subject to the worked cases.

| Skill and words | Evidence and candidate operation | What stays with the agent or limits the case |
| --- | --- | --- |
| code-review (1,581) | Workflow 2-4 and the native filtering fixture support separate Git capture, range resolution and change counts. Test above 1,000 lines or 15 files. | Target ambiguity, causal relevance and severity. Compare with direct Git before adding a command. |
| code-review-biaxis (1,303) | Pin the reviewed source and #52. Return resolved IDs, merge base, exact diff and log paths and byte sizes together. | Imported from mattpocock per `scripts/import-skill-repos.sh`. Route through #52 as upstream evidence. Relevant untracked files need selection. |
| execplan-implement (697) | #51 reports a review of unrelated history. `scripts/implement.py` already reads `execplanForkPoint`. Compare it with the recorded execution baseline and show the extra range. | Extend existing diagnostics only if missing. A difference cannot authorize dropping commits. |
| council (803) | Antigravity JSON and Copilot event rules plus `evals/evals.json`. Match successful calls to replies, expose denied actions, model and effort, label missing evidence. | A success flag cannot establish substance. Keep permission, retry and quality decisions in prose. Use synthetic events only. |
| agents-md-install (1,116) | Sections 1 and 4 require hidden nested file discovery, exclusions, shared target checks and relative links. Test a read-only inventory against Git file listing. | Project ownership, instruction precedence and placement need judgment. Never silently follow an escaping link. |
| skills/forest-service/accomplishment-report (1,128) | Resolve the hourly wage and Estimate labor savings. Validate finite inputs and compute signed amounts with decimal arithmetic. Archived #33 documents formatting. | Optional category. Estimates, evidence and agency alignment stay human decisions. Compare one calculation with a full command. |
| handoff (906) | Workflow 3-4. Check parent types, collisions and reference existence given an authorized destination and chosen scope. | Missing parents are allowed. Feature match, redaction and evidence sufficiency are semantic. Test whether simple file checks suffice. |
| .agents/skills/reflect (624) | Required by AGENTS.md after code changes. Resolve a supplied skill path and compare ownership against documented sources. | Keep prose unless path tools miss a real case. The current conversation has no required trace format. Durability and responsibility require judgment. |
| .agents/skills/ruminate (1,019) | Step 2 embeds Python to unpack ordered manifests from `scripts/extract-conversations.py`. Consider an output mode there. Step 3 could flag repeated message IDs. | Only inspect source. No history mining. Shared text alone cannot prove identical conversations or human authorship. |
| .agents/skills/verify-skills (624) | Launch and Doctor repeat temporary home checks and evidence setup on installer journeys. Compare existing suites and shell block with one preflight result. | Keep the actual installer journey visible. A preflight cannot establish provider behavior. |
| commit (591) | #50 reports a mistyped path after validation. Reuse one variable for `scripts/validate_message.py` and Git. | Prefer the existing validator. Never turn validation into commit authorization. |
| .agents/skills/todo (257) | Operations couple permanent IDs, next-id and archiving. Test a duplicate ID and an interrupted move on paper. | Defer a writer unless recovery across both files is demonstrably safer. Section and completion reason need judgment. |

## Architecture and Design Alternatives

1. **Audit each rule in its owning workflow.** A paper exercise can exaggerate savings. Require an actual example and the simplest existing alternative for every proposed command. A small interface earns its place when deleting it would return several interacting responsibilities to the caller.
2. **Share a Git capture command.** A common result might reduce path mistakes, but a shared executable couples independently installed bundles and misses non-Git work. The two reviews have different inclusion rules. Revisit only a common data format if independent consumers need the same facts.
3. **Build one command per skill immediately.** This would provide runtime proof, but the incidents in #50 and #52 could both be resolved by reusing a path. Building before testing simpler remedies expands the requested audit and risks duplicating existing tools.

## Decision Log

- DEC-01: 2026-12-14, Codex. The independent design reviewer ranked rule audit first, shared capture second and immediate implementation third. Adopted that order. The review highlighted #52, so the audit must distinguish a path handoff failure from a failed Git capture and test simpler alternatives.
- DEC-02: 2026-12-14, Codex. Include both published categories and local workflows. Count bundled brain copies once. The reviewer flagged incomplete snapshots and exposure of source, so use disposable examples and record only facts needed for decisions. Ownership limits where a recommendation goes.

## How to Carry Out the Plan

All paths and checks in [plan.json](plan.json) start at the repository root. Use the dates in the filenames for the planning snapshot and record the actual audit date inside.

1. **inventory**. Create `brain/audits/2026-12-14-skill-inventory.md`. Use the three roots above and one table row per active entry, formatted as `| path/to/SKILL.md | owner | words | use evidence | tool or gap | disposition |`. Exclude archives, benchmark workspaces, nested assets and installed copies. Check imports in `scripts/import-skill-repos.sh`, `scripts/addy-install.sh` and `.addy-skills` without executing them. Check brain twins in `skills/default/brain-install/assets/skills/`. Record unknown ownership or usage explicitly. Look for repeated operations in short skills too. For each row cite a trigger, saved run, incident or unknown. Separate demonstrated repetition from a required workflow. The **coverage** check compares the exact paths and counts to the checkout. Inspect missing or extra rows and reconcile drift from 62.
2. **decisions**. Write `brain/audits/2026-12-14-skill-cli.md` and link the inventory from it. Cover every row above plus any new contenders. For each, pair source sections and deterministic steps with judgment retained, then assign one outcome. Use level-three headings such as `### council` and a line starting with `Extract`, `Extend`, `Reuse`, `Keep` or `Defer` followed by the reason. Name the owner, evidence strength, alternative, and what would reverse the decision. Rank local recommendations by demonstrated repetition or consequence, then by how much the command hides. Separate upstream and optional work. Link overlapping todos by ID without changing them. **cases** checks the minimum set and decision labels. Review each case against the source if a name or outcome is missing.
3. **publish**. Link the report from `brain/audits/index.md`. Follow the links from `brain/index.md` through the curated index to both files. Use the local todo completion procedure for #58 only. Move it to Repository maintenance in `brain/archive/todos.md` with the completion date, reason and a relative link to the report. Preserve next-id. **navigation** checks the chain and the unique move. Repair relative paths from the containing document. At integration rerun **coverage**, **cases** and **navigation**. Complete **evidence** by checking the examples below against the final report.

### Worked cases for decisions

- Start with `skills/default/code-review/evals/README.md` under Native staged/unstaged filtering. Follow steps 1-2 in a fresh temporary repository with local test identity and hooks disabled. Compare `git diff --cached` and `git diff` to the respective patches. Verify the same file appears in both and the index stays unchanged. For pinned review, record the base ID, commit only the staged patch in the fixture, then create a temporary branch at that new commit. Use the base ID and temporary branch as the two refs. Resolve base and target with `git rev-parse --verify <ref>^{commit}`, then run `git merge-base BASE TARGET`, `git diff BASE...TARGET` and `git log BASE..TARGET --oneline` using those IDs. Move that temporary branch back to the base and compare the pinned bytes again. Contrast an empty range and untracked support file. Reusing an artifact path containing spaces must preserve its byte count. Do not publish patch contents.
- For each other contender work through a normal and adverse input by hand. For example, 8 baseline hours and 10 assisted at 80 USD yield -2 hours and `-$160 USD`. An invalid rate requires correction. An empty SUCCESS response with a denied read is not verified. Two candidate feature folders without a known destination lead to the root handoff. Distinguish predictions from observations.
- For each Extract or Extend decision give the proposed bundle path, one invocation with inputs, outputs, failure behavior, required external tools and a falsifying test. Compare two command shapes and direct use of an existing tool. Prefer read-only Python 3.9+ standard library code under the owner's `scripts/`. Document why the simpler path loses. No minimum extraction count.

## Interfaces and Recovery

Only Markdown changes. The inventory rows and decision headings above are the inputs to the local checks. They exit zero on matching content and fail on omissions. A passing structure check cannot establish the quality of an example. If evidence is missing, mark it unknown and narrow the recommendation. On interrupted publication compare both todo files before retrying. Keep one copy and preserve unrelated changes. Clean up only the disposable fixture created for this run.

Future implementation requires a new behavioral eval first, an immutable old skill run that completes but fails the intended assertion, and the same case passing after the edit. Follow `extract-skill-cli` for CLI tests, guidance review and isolated packaging proof. These are follow-up requirements only.

## Outcomes and Durable Lessons

Completed 2026-12-14. The [inventory](../../../audits/2026-12-14-skill-inventory.md) covers 62 active entries. The [audit](../../../audits/2026-12-14-skill-cli.md) records the worked cases, two proposed extractions, two proposed extensions and eight decisions to reuse, retain or defer. It preserves the Git fixture limitations, evidence for file discovery and conditions for reconsidering each recommendation. Invocation frequency and savings remain unknown.

The [milestone receipt](receipts/milestones/audit.json) records acceptance at `44f6ae05` after the design comparisons were clarified. Closeout succeeded at `a588f0de` before archival. Use that revision and the original directory `brain/plans/58-skill-cli-audit/` to inspect execution state. The audit made no skill changes and left related work open.
