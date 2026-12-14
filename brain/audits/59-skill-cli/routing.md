# Explain unavailable model routes
Outcome: shipped

## Evidence

Base: 0d1e0e7840990155f036f200cbf7814638ea5c3e
Environment: macOS 27.2.1; Python 3.14.6; RTK 1.3.0; Git 2.54.0; Codex CLI 0.177.4
Catalog revision: source snapshots 2026-11-25; catalog.json has no revision field; SHA256 f1d6089453e90353e87b72b9575c2c5e692a813db5e5802796d043d26019b2d2
Scenario: 13
Comparison: On the base skill, the security-review requests for gpt-6-luna and abc-nonexistent returned identical unavailable JSON with Premium floor, null model, and the same existing reason. The bounded gpt-6-luna positive control was available.
Observation: The old Luna run reported that the CLI did not distinguish the two causes. The updated CLI reports below_minimum for known gpt-6-luna and not_in_catalog for abc-nonexistent. Both keep the Premium floor and old reason. The bounded success JSON is byte-for-byte identical old and new. Completed public CLI calls exited 0 in both runs.
Prompt SHA256: 953a26e7e446dee93541418d4e5601bfdb99cf163f9f7a828a28e98c89aad7ca
Fixture SHA256: 78e4bd8d7e700e6e9ec0fb7838c155e16ed335aef7020efa3e82997c964e3939
Old trace SHA256: 5620acb424bfe595b746b85a5509acc93fdb7d649ce5d8d637c6a7b134786440
New trace SHA256: f7f81691308b2f8173b6d46663b7755324e6e4789dc7361f22eb8bb674ef069c
Old failure: Luna's completed exit 0 baseline run observed identical failure reasons and no diagnostics for the two review requests. It explicitly stated that it could not tell catalog absence from a Premium-floor mismatch. Trace: /private/tmp/59-skill-cli-routing/old-trace-final.jsonl; calls item_4 (known), item_6 (unknown), item_5 (positive control), each exited 0. The trace read `snapshot/SKILL.md` and did not read evals or grading criteria.
New pass: Luna's completed exit 0 replay observed `below_minimum` for gpt-6-luna and `not_in_catalog` for abc-nonexistent, preserved Premium and the old reason, returned the unchanged bounded route, and explained the distinction. Trace: /private/tmp/59-skill-cli-routing/new-trace-final.jsonl; calls item_5 (known), item_4 (unknown), item_3 (positive control), each exited 0. The trace read `snapshot/SKILL.md` and did not read evals or grading criteria.
Artifacts: Access-controlled raw prompts, snapshots, traces, stderr logs, and four artifact manifests are under /private/tmp/59-skill-cli-routing/ (directory mode 0700). All manifest `relative_path` values resolve from this root. Manifests are /private/tmp/59-skill-cli-routing/evidence/prompt-manifest.json, fixture-manifest.json, old-trace-manifest.json, and new-trace-manifest.json; they list scenario 13, relative paths, and file SHA256 digests. The final new snapshot is /private/tmp/59-skill-cli-routing/run-new-final3/snapshot. No brain-install copies apply to this skill.
Relocation: The final filtered bundle at /private/tmp/59-skill-cli-routing/relocated-final/subagent-model-router contains only SKILL.md, reference/catalog.json, and scripts/route.py. Both failure inputs ran with exit 0 from an external working directory, using an environment with checkout paths removed; outputs preserved Premium and the respective rejection code.
Reproduce: Run `cd /private/tmp/59-skill-cli-routing/run-old-final && rtk proxy codex exec --json -m gpt-6-luna --ephemeral --ignore-user-config --skip-git-repo-check - < /private/tmp/59-skill-cli-routing/matched-prompt-v2.txt > /private/tmp/59-skill-cli-routing/old-trace-final.jsonl 2> /private/tmp/59-skill-cli-routing/old-stderr-final.log`; repeat from `/private/tmp/59-skill-cli-routing/run-new-final3` with output `/private/tmp/59-skill-cli-routing/new-trace-final.jsonl` and stderr `/private/tmp/59-skill-cli-routing/new-stderr-final.log`. For direct cases, run `python3 scripts/route.py --work review --review security --model gpt-6-luna`, repeat with `--model abc-nonexistent`, and use `--work bounded --model gpt-6-luna` as the positive control.

## Decision

Keep route choice, floors, fallback, effort, cost, restrictions, and override policy unchanged. Add diagnostics only to unavailable results. Catalog rejection codes describe the local catalog filters and do not prove live availability or authorize dispatch. Keep load_catalog's three-value return for existing callers. Reject effort strings outside the documented effort enum while retaining valid but unsupported effort requests as ordinary route diagnostics.

## Verification

`rtk proxy python3 skills/default/subagent-model-router/scripts/test_route.py` passed all 37 public CLI tests, covering each rejection code, first-seen and repeated IDs, multiple tiers, policy exclusions, explicit-only models, planning-pool removal, requested and escalated minimums, effort mismatch, invalid effort input, empty allowlists, and a fully policy-filtered pool. The tests confirm successful JSON and existing unavailable fields remain stable.

`rtk proxy env PYTHONPATH=scripts/vendor python3 skills/default/skill-creator/scripts/quick_validate.py skills/default/subagent-model-router` passed. Python syntax compilation to an external cache file passed. `rtk git diff --check` passed. `rtk proxy python3 scripts/test-all.py --list` confirmed the maintained router suite command.

`python3 scripts/rebase-skill-references.py --source-dir skills/default/subagent-model-router --destination-dir /private/tmp/59-skill-cli-routing/relocated/subagent-model-router --copy-filtered --prune` produced the isolated bundle. Its two failure inputs ran from another directory with `PYTHONPATH` absent and `PATH=/usr/bin:/bin`; neither required sibling imports or leaked eval/test files. Guidance review of the dispatch section found no material ambiguity or conflict.
