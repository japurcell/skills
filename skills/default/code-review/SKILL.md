---
name: code-review
description: Strict review of a PR, diff, commit range, branch, staged/unstaged changes, or AI patch. Finds only high-confidence issues introduced or exposed by the reviewed change.
compatibility: Requires subagent dispatch, including for lightweight reviews.
disable-model-invocation: true
---
# Code Review

Review only the requested change. Report high-confidence, change-linked findings.

## Rules

- The main agent coordinates but does not review; dispatch reviewers for analysis.
- Choose focused checks when they can resolve a review question. The reviewer may choose them without a separate request. Honor explicit user or repository requirements for fresh checks; do not run checks as a blanket step.
- Exclude unrelated pre-existing issues unless the change exposes or worsens them. Exclude style preferences, speculation, generic test or documentation requests, and issues already caught by tooling.
- If the target is unclear or several distinct review targets could fit the request, ask one clarifying question and stop before intake. Combine targets only when the user asks for them together.
- If a required skill, reviewer, intake source, or reference is unavailable, stop and explain.

## Workflow

1. **Prepare:** Activate `addy-code-review-and-quality`. Activate `delegate-to-subagents` to delegate work.
2. **Lock the target:** For PRs, review that PR. For local changes, review staged, unstaged, or both as requested. For a fixed point, use the named base/branch/commit; “review since main” uses `main` as its base. If “review since X” names no fixed point, ask: `Review against what — a branch, a commit, or main?` and stop.
3. **Collect intake:** For PRs, follow the PR Reviews section below. For local changes, collect only the requested diffs: use `git diff --cached` for staged changes and `git diff` for unstaged changes; collect them separately when both are requested. For a fixed point, collect `git diff <target>...HEAD` and `git log <target>..HEAD --oneline`.
4. **Triage:** Above 1000 changed lines or 15 files, follow the Large Change Triage section below.
5. **Read standards:** Check relevant instructions, standards, ADRs, contribution docs, and configs at the repo root and touched-path ancestors. Prefer relevant snippets. Skip rules enforced by tooling unless the change bypasses or weakens that enforcement. Use the Standards Files section below.
6. **Find the spec:** Use PR metadata, linked issues, commits, user paths, or likely files in `docs/`, `specs/`, `.scratch/`, and `.agents/scratchpad/**`. Otherwise record `no spec available` and skip spec review.
7. **Review in parallel:** Dispatch all four reviewers in one turn unless the user explicitly requests a lightweight review. Use catalog names as `agent_type`. If concurrency is limited, start as many as possible together and dispatch the remaining roles as slots open:
   - `addy-code-reviewer`: correctness, regressions, edge cases, and architecture; require `addy-code-review-and-quality`.
   - `addy-security-auditor`: vulnerabilities, unsafe data handling, authentication and authorization, injection, secrets, and attack surface; require `addy-security-and-hardening`.
   - `addy-test-engineer`: inadequate, misleading, or broken tests for changed behavior.
   - A generalist/default reviewer: maintainability, code smells, explicit standards, spec if available, and PR checks if applicable; require Maintainability Criteria below, Code Smells below, and the PR Reviews section below for PRs.
   For large changes, split work using the triage guide.
8. **Require evidence from each reviewer:** role; file and line; issue; change linkage; evidence; impact; severity; fix; preliminary confidence.
9. **Filter:** Route the bounded filtering pass through `subagent-model-router` with a Simple minimum (`--work bounded --selected-category Simple`). Describe the filtering assignment with all four observations, including consequences. Honor a Hard minimum for consequential filtering, such as a permission regression where a missed finding could grant unauthorized access. Have the filtering subagents check each candidate against the exact diff hunk. Keep changed lines or unchanged lines directly reached/exposed by a changed hunk only when explicit evidence shows that causal link. Drop findings based only on nearby unchanged context. Apply the False-Positive Rubric below, keep scores 80+, and assign final severity.
10. **Report:** Use the requested mode and cite applicable code, standards, spec, or diff evidence in every finding. For PR comments or machine-readable output, follow Output Formats below. Otherwise list severity, file/line, issue, evidence, impact, and suggested fix. If none remain, say `No change-linked issues were found.`

## Tone

Be concise, direct, and serious; state material problems plainly.

## PR Reviews

Use this section only for PR reviews. Collect intake through `gh` or available PR metadata; the main agent must not read GitHub PR/issue pages directly when CLI/API intake is available.

Collect PR state, draft status, labels/review-needed conventions, title/body, base/head refs and SHAs, changed files, linked issues/specs and compact summaries, relevant commits, obvious related PRs, and comments including inline code comments when available.

Stop for a closed PR, draft PR, or explicit review-not-needed label/convention.

Before posting, re-check eligibility. If still eligible, post with `gh pr comment` using Output Formats below.

## Standards Files

At the repo root and touched-path ancestors, inspect relevant instruction files, standards, ADRs, contribution docs, and configs. Include user-level instruction files when accessible. Read relevant snippets only and cite the exact file and rule for any standards finding.

Common sources: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `CONTRIBUTING.md`, `CONTEXT*.md`, `STYLE*.md`, `STANDARDS.md`, `brain/principles.md` and linked files, `.github/*.md`, `.gemini/*.md`, `~/.copilot/copilot-instructions.md`, `~/.gemini/GEMINI.md`, `docs/adr/*`, `.editorconfig`, `eslint.config.*`, `biome.json`, `prettier.config.*`, and `tsconfig.json`.

## Maintainability Criteria

Report only high-conviction structural problems introduced or worsened by the change. Prefer deleting complexity.

Flag unless justified: a file growing from under 1000 to over 1000 lines; unjustified file-size explosion; spaghetti growth; needless abstraction layers; logic in the wrong layer; duplicate canonical helpers; casts hiding invariants; generic machinery hiding simple data assumptions.

Also flag ad-hoc conditionals, one-off booleans, nullable modes or control flags; needless wrappers, casts, optionality or indirection; `any`, `unknown` or ad-hoc shapes hiding invariants; magical behavior; copied logic; narrow edge handling added to a busy function; sequential/non-atomic orchestration when simpler structure is clear; and misplaced logic.

Prefer deleting wrappers, moving logic to the invariant's owner, replacing mode flags with explicit types or separate flows, collapsing generic machinery into direct code, and making invalid states unrepresentable. For copied logic, reuse a canonical helper if one exists. Extract a shared helper when none exists. Split bloated functions or files only when conceptual complexity falls.

Do not flag personal style, naming without material comprehension impact, cosmetic changes, unrelated refactors, or issues tooling should catch.

## Code Smells

Repo standards override these heuristics. Report only high-confidence, change-linked smells. Label them possible, exclude cases already caught by tooling, and apply the False-Positive Rubric below.

- **Mysterious name:** purpose is hidden; rename or simplify.
- **Duplicated code:** same logic repeats in changed places; share structure.
- **Feature envy:** behavior relies mainly on another object's data; move it closer.
- **Data clumps:** fields/parameters repeatedly travel together; introduce a type.
- **Primitive obsession:** a primitive represents a domain concept; use an explicit type.
- **Repeated switches:** cascades repeat on one value type; use a shared map or dispatch.
- **Shotgun surgery:** one logical change needs scattered edits; group related behavior.
- **Divergent change:** one module changes for unrelated reasons; split responsibilities.
- **Speculative generality:** abstractions/options lack a current need; delete or inline.
- **Message chains:** callers navigate long object chains; expose the right boundary.
- **Middle man:** a wrapper mostly delegates and adds no value; remove it.
- **Refused bequest:** subtype ignores much of parent contract; use composition or a narrower interface.

## False-Positive Rubric

Score against the reviewed change, code, specs, and standards; intermediate scores are allowed.

- **0:** false positive; fails light scrutiny.
- **25:** possible but unverified; stylistic issues score here unless a standard requires them.
- **50:** verified but minor, uncommon, or low impact.
- **75:** very likely real and important, likely in practice, or directly supported by standards.
- **100:** definitely real, frequent, and directly confirmed by evidence.

Keep only scores 80+. A standards finding needs an explicit rule in a relevant standards file, or it scores below 80. Every kept finding needs a concrete file, change linkage, practical impact, and fix recommendation.

## Large Change Triage

Use above 1000 changed lines or 15 files to preserve coverage while limiting tokens.

1. **Classify:** production code; tests; docs/specs; generated files; lockfiles/assets; config/build/deploy.
2. **Prioritize:** skip generated files, lockfiles, and binary/static assets unless relevant. Do not skip tests in test review or docs/specs needed to understand intent.
3. **Group** by package, feature, layer, or directory.
4. **Assign coherent chunks to subagents** rather than sending one giant diff. Give each the whole file list, relevant hunks, needed nearby context, and applicable standards/spec snippets.
5. **Separately check cross-chunk risks:** API/schema mismatches; inconsistent layers; duplicated helpers or divergent patterns; partial migrations; non-atomic rollout or compatibility.

## Output Formats

## PR comment mode

Before commenting, repeat the PR eligibility check from `PR Reviews`.

If findings remain, use exactly:

```text
### Code review
Found <N> issues:
1. <brief description>
   <link to file and line with full SHA and line range>
2. <brief description>
   <link to file and line with full SHA and line range>
```

If no findings remain, use exactly:

```text
### Code review
## No issues found. Checked for change-linked correctness, security, standards, spec when available, test, and maintainability issues.
```

Requirements:

- keep it brief
- no emojis
- cite relevant files, code, standards, and URLs
- code links must use full Git SHA and line ranges
- include 1 context line before and after when possible

Code link format:

```text
https://github.com/OWNER/REPO/blob/FULL_SHA/path/to/file.ext#L10-L15
```

## Machine-readable mode

Use:

```yaml
review:
  summary: "<brief summary>"
  findings:
    - severity: Critical | Important | Suggestion
      title: "<short title>"
      file: "<path>"
      lines: "<start-end>"
      link: "<full GitHub link if available>"
      introduced_by_change: true
      confidence_score: 80-100
      category: correctness | standards | spec | maintainability | architecture | security | performance | readability
      evidence: "<specific evidence>"
      impact: "<practical impact>"
      recommendation: "<specific fix>"
  notes:
    - "<optional concise note>"
```

If no findings remain:

```yaml
review:
  summary: "No qualifying issues found."
  findings: []
```
