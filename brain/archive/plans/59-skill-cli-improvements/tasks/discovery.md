# Compare instruction discovery with direct checks

## Decision

Work in `skills/default/agents-md-install/`. Read sections 1 and 4 and `evals/README.md`. Start from `evals/fixtures/audit/` and a second representative layout derived from `evals/fixtures/update/`. Make disposable copies. Record expected project-owned paths, links and excluded bridges independently before scanning. Include hidden and ignored nested rules, vendored output, nested repositories, broken relative links, linked directories and a hardlinked CLAUDE.md. Use a filesystem supporting real links.

Compare Git listing, an explicit filesystem walk with exclusions, file identity and relative link checks, and a per-file recheck before edits. Git omitting an ignored file alone is insufficient. Freeze each expected path and identity set before running the comparison. Record the exact set differences per layout. Ship only if the old workflow using direct filesystem checks misses an expected in-scope rule or shared target and the same omission recurs on an independent fresh copy. Require the revised workflow to remove that omission without losing any previously covered path. A wrong policy-placement decision does not qualify. Otherwise retain direct checks and report results.

## If supported

Add a read-only case to `evals/evals.json` and tests in `evals/test_inventory.py`. Add `python3 scripts/inventory.py --root PROJECT [--exclude RELATIVE_DIR ...]` in this bundle. Return JSON arrays of instruction files, exclusions with reasons, inaccessible paths, aliases to excluded files and local link findings. Include hidden paths and sort by relative path. Report uncertainty for unsupported Markdown syntax. Inspect identities without reading external targets, avoid symlink cycles and nested repos, reject absolute or escaping exclusions and report incomplete scans. Exit 1 on gaps or unsafe targets, 2 for invalid input. Update sections 1 and 4 of `SKILL.md` to use the inventory and retain ownership, placement, authorizations and final identity checks. No edits through this command.

## Verification

**conditional** runs the new suite on shipment. Assert exact discovered sets, hardlink detection, escaped paths, unreadable directories, Git worktree markers, links with spaces and fragments, no writes and repeatability. Replay the policy exception cases in the evaluation README. On a false positive narrow the path rule and recheck both layouts.
