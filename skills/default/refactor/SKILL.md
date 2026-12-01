---
name: refactor
description: Preserve behavior while restructuring code. Use when asked to simplify changes, consolidate duplicate logic, or make a codebase easier to navigate.
argument-hint: '[task or scope:<path or git diff range>]'
---

Limit edits to supplied candidates or scope. Search wider as needed. Without either, simplify or deduplicate changed hunks and new files. Stop on empty scope.

- **Simplify:** activate the `addy-code-simplification` skill. Keep clear code.
- **Deduplicate** all safe in-scope copies, near-copies and reimplementations. Search beyond scope (repo, standard library, platform, installed direct dependencies). Replace equivalent callers with calls to existing helpers, nearest first. Leave inequivalent rules alone: a different fallback, error or effect order is a different policy. Do not add a parameter to unify them.
- **Navigate:** trace a real question through a named area or change hotspot. Record files and decisions from entry point to rule before and after. Keep demonstrable improvements.

Investigate singletons locally. For independent read-only exploration, activate the `fan-out` skill. The primary agent reconciles findings and makes coupled edits. Delegate only disjoint, independently verifiable edits.

Before editing, establish expected behavior from entry points, call paths, project instructions and existing tests or contracts. Narrow or skip changes whose behavior cannot be established. Preserve externally visible names, including locally unused imports. Before deletion, check convention, configuration, dynamic and external callers. Ask before changing public contracts, behavior or architectural scope.

Review each edit against the original behavior contract. Choose executable checks by task and applicable requirements. Investigate failures and correct or undo regressions. Report the checks actually performed and their results.

After editing, dispatch a fresh read-only subagent if any decision in the batch involved cross-owner consolidation, subtle equivalence or dynamic reachability, including decisions to keep code. Give it the diff, contract and entry point. Await its verdict, resolve findings and report meaningful no-ops.
