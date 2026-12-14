# Compare instruction discovery with direct checks

Outcome: deferred

## Evidence

Comparison: At base `d1d43d79fe9e7f203246086b6a6f08a6646d6455`, I froze expected project-owned paths, excluded rules, bridge identity and relative links before running Git listings or a no-follow filesystem walk on disposable copies of both `audit` and `update`. Both layouts included hidden and ignored nested rules, dependency and vendor output, a nested repository, a broken relative symlink, a symlinked directory and a hardlinked `CLAUDE.md`. The direct walk included hidden and ignored project paths and pruned dependencies, vendored output and the nested repository. I checked relative Markdown links, symlink targets and frozen identities again immediately before any hypothetical edit. No edit was attempted.

Observation: `audit` expected and directly found `.hidden/nested/AGENTS.md`, `.ignored/rules/AGENTS.md`, and `AGENTS.md`; `update` expected and directly found those paths plus `apps/web/AGENTS.md`. Both direct set differences were empty. For both layouts Git omitted the ignored `.ignored/rules/AGENTS.md` and listed the intentionally excluded `nested-repo/AGENTS.md` and `vendor/sdk/AGENTS.md`; it omitted the ignored `node_modules/pkg/AGENTS.md` as well. The direct workflow preserved every expected project rule. Both layouts' relative symlinks matched the frozen set (`broken-link -> missing-target`, `linked-rules -> .hidden/nested`), existing Markdown relative links resolved inside the project, all project-rule identities matched their frozen `(device, inode)` pairs on recheck, and `CLAUDE.md` remained a hardlink to root `AGENTS.md`. Thus the direct check found the excluded shared target before a proposed edit.

Failed condition: The direct filesystem procedure did not miss an independently frozen project-owned rule or shared target on either layout. The Git-only differences do not qualify because direct filesystem discovery is the existing workflow.

Reopen: Repeat the comparison on a fresh fixture if a direct-workflow run misses a frozen in-scope rule or a shared target. A Git listing difference alone is insufficient.

Reproduce: Frozen path and identity snapshots plus full machine-readable results are under `/tmp/skill-discovery-final2-ych_8do_/` (`audit-frozen.json`, `update-frozen.json`, and `comparison.json`). The copies are under the same private temp root. The required live baseline attempt was not used: Codex CLI's in-sandbox app-server initialization failed, and the escalated retry was rejected by automatic review because it would send private repository skill and fixture contents to an external model service. No retry or workaround was attempted. This task only considered a source change if the local comparison established an omission.

## Decision

Keep the existing direct filesystem checks. The frozen expected sets on both layouts were fully covered by the direct walk, including hidden and ignored rules; identity and link checks surfaced the hardlinked excluded bridge. Git listing alone differed, but Git is not the existing discovery method, and those differences do not establish an omission in the direct workflow. Reopen only if a reproducible direct-workflow run on an independent fresh fixture misses an independently frozen in-scope rule or shared target.

## Verification

The direct walk matched both frozen project-rule sets with no missing or extra paths. Git differences were recorded exactly above and in `comparison.json`. The per-file identity recheck had no differences in either layout. Both link sets matched their frozen expectations, and bridge identity checks confirmed the `CLAUDE.md` alias. No source, test, or skill files were changed.
