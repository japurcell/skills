# Explain unavailable model routes
Outcome: shipped

## Evidence

Base: 0d1e0e7840990155f036f200cbf7814638ea5c3e
Environment: macOS 27.2.1; Python 3.14.6; RTK 1.3.0; Git 2.54.0; Codex CLI 0.177.4
Catalog revision: source snapshots 2026-11-25; catalog.json has no revision field; SHA256 f1d6089453e90353e87b72b9575c2c5e692a813db5e5802796d043d26019b2d2
Scenario: 20
Comparison: On the base skill, the security-review requests for gpt-6-luna and abc-nonexistent returned identical unavailable JSON with Premium floor, null model, and the same existing reason. The bounded gpt-6-luna positive control was available.
Observation: The old Luna run reported that the CLI did not distinguish the two causes. The updated CLI reports below_minimum for known gpt-6-luna and not_in_catalog for abc-nonexistent. Both keep the Premium floor and old reason. The bounded success JSON is byte-for-byte identical old and new. Completed public CLI calls exited 0 in both runs.
Prompt SHA256: 22914d504537692254dcd7c266143af6b58a1801f9c7e116bc065b51dfffc989
Fixture SHA256: 67809daf38776e54b6028f54b52fb5b106c1bc06a409b299f97b92693075cc0d
Old trace SHA256: c0eaa9484e52e3226ba6038e22787c5a286eaadd61dd26d5606d6d922544de84
New trace SHA256: cd5826dcd0e5adf706b001cf272f38471672c5d7088e60816da6e7b641117813
Old failure: Luna's completed exit 0 baseline run observed identical failure reasons and no diagnostics for the two review requests. It explicitly stated that it could not tell catalog absence from a Premium-floor mismatch. Trace: /private/tmp/59-skill-cli-routing/old-trace-final20v3.jsonl; calls item_5 (known), item_4 (unknown), item_3 (positive control), each exited 0. The trace read `SKILL.md` and did not read evals or grading criteria.
New pass: Luna's completed exit 0 replay observed `below_minimum` for gpt-6-luna and `not_in_catalog` for abc-nonexistent, preserved Premium and the old reason, returned the unchanged bounded route, and explained the distinction. Trace: /private/tmp/59-skill-cli-routing/new-trace-final20v3.jsonl; calls item_5 (known), item_4 (unknown), item_6 (positive control), each exited 0. The trace read `SKILL.md` and did not read evals or grading criteria.
Artifacts: Access-controlled raw prompts, snapshots, traces, stderr logs, and four artifact manifests are under /private/tmp/59-skill-cli-routing/ (directory mode 0700). All manifest `relative_path` values resolve from this root. Manifests are /private/tmp/59-skill-cli-routing/evidence/prompt-manifest.json, fixture-manifest.json, old-trace-manifest.json, and new-trace-manifest.json; they list scenario 20, relative paths, and file SHA256 digests. The final new snapshot is /private/tmp/59-skill-cli-routing/run-new-final20v3/snapshot. No brain-install copies apply to this skill.
Relocation: The final filtered bundle at /private/tmp/59-skill-cli-routing/relocated-final/subagent-model-router contains only SKILL.md, reference/catalog.json, and scripts/route.py. Both failure inputs ran with exit 0 from an external working directory, using an environment with checkout paths removed; outputs preserved Premium and the respective rejection code.
Reproduce: Run `rtk proxy codex exec --json -m gpt-6-luna --ephemeral --ignore-user-config --skip-git-repo-check -C /private/tmp/59-skill-cli-routing/run-old-final20v3/snapshot - < /private/tmp/59-skill-cli-routing/matched-prompt-final20v3.txt > /private/tmp/59-skill-cli-routing/old-trace-final20v3.jsonl 2> /private/tmp/59-skill-cli-routing/old-stderr-final20v3.log`; repeat with `-C /private/tmp/59-skill-cli-routing/run-new-final20v3/snapshot` and output `/private/tmp/59-skill-cli-routing/new-trace-final20v3.jsonl`. For direct cases, run `python3 scripts/route.py --work review --review security --model gpt-6-luna`, repeat with `--model abc-nonexistent`, and use `--work bounded --model gpt-6-luna` as the positive control.

## Decision

Keep route choice, floors, fallback, effort, cost, restrictions, and override policy unchanged. Add diagnostics only to unavailable results. Catalog rejection codes describe the local catalog filters and do not prove live availability or authorize dispatch. Keep load_catalog's three-value return for existing callers. Reject effort strings outside the documented effort enum while retaining valid but unsupported effort requests as ordinary route diagnostics.

## Verification

`rtk proxy python3 skills/default/subagent-model-router/scripts/test_route.py` passed all 37 public CLI tests, covering each rejection code, first-seen and repeated IDs, multiple tiers, policy exclusions, explicit-only models, planning-pool removal, requested and escalated minimums, effort mismatch, invalid effort input, empty allowlists, and a fully policy-filtered pool. The tests confirm successful JSON and existing unavailable fields remain stable.

`rtk proxy env PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/subagent-model-router` passed. Python syntax compilation to an external cache file passed. `rtk git diff --check` passed. `rtk proxy python3 scripts/test-all.py --list` confirmed the maintained router suite command.

`python3 scripts/rebase-skill-references.py --source-dir skills/default/subagent-model-router --destination-dir /private/tmp/59-skill-cli-routing/relocated/subagent-model-router --copy-filtered --prune` produced the isolated bundle. Its two failure inputs ran from another directory with `PYTHONPATH` absent and `PATH=/usr/bin:/bin`; neither required sibling imports or leaked eval/test files. Guidance review of the dispatch section found no material ambiguity or conflict.
