# Script validation and fixture contracts

## Narrow checks

- Restore and hash snapshot files from raw Git blob bytes. Use unfiltered `git show` via RTK proxy or a subprocess. RTK display filters can change the bytes.
- Use syntax check plus the smallest relevant maintained suite; discover commands with [test-all.py](../../scripts/test-all.py) `--list`/`--help` rather than discovering fixture/archive tests. Apply [validation evidence limits](testing.md).
- Generated-hook CLI: `python3 scripts/tests/hooks/test-generate-hooks.py` then `python3 scripts/generate-hooks.py --check`. Preserve deterministic rendering, freshness, ownership, modes, and transactional recovery; `--check` stays read-only.
- RTK configuration/installer preflight: `python3 scripts/tests/installers/test-rtk-stable.py`; native proof uses [the dedicated Windows RTK suite](powershell-installers.md#fixture-isolation-and-verification) with real stable RTK.
- For routing decisions run `python3 skills/default/subagent-model-router/scripts/test_route.py`. For catalog validation run `python3 skills/default/subagent-model-router/evals/test_route.py`. Run [registered suites](scripts-and-installers.md#registry-and-installation-invariants) directly for focused checks. The aggregate runner has no suite selector.
- Ablation: `python3 skills/archive/ablate-ai-layer/scripts/test_ablation.py` exercises public CLIs with disposable repositories and fake agents. It covers reference discovery, help, timeout escalation, background descendants, and cancellation. The bundle is locally maintained, excluded from automatic imports; see its README before taking upstream changes.
- Aggregate runner: `python3 scripts/tests/runner/test_test_all.py` uses temporary checkouts and substituted suite/tool executables at the public process boundary, without the full suite toolchain or recursive real aggregate execution. Preserve registry completeness, file-based skill paths, preflight, stdin/stream separation, aggregate exits, broken pipes, and cancellation. Run full integration only with the prerequisites listed in `python3 scripts/test-all.py --help`, including Node.js (`node` on PATH).
- Bash installers use [installer validation](installer-testing.md). Addy installer: `bash -n scripts/addy-install.sh` and `bash scripts/tests/installers/test-addy-install.sh`.
- Helper modules: `python3 scripts/tests/tooling/test_helpers.py`; for import/resource-cleanup changes use `python3 -W error scripts/tests/tooling/test_helpers.py`.
- Root helpers: `bash scripts/tests/tooling/test-repo-root.sh`; expected roots use physical fixture `pwd -P` on macOS (`/var` and `/private/var` may alias), retaining both Git-root and fallback cases.
- PowerShell helpers also use [PowerShell checks](powershell-installers.md); hook helpers use [hook tests](hook-testing.md); skill helpers use their owning skill's narrow checks after the script check.

## Model catalog editor

Follow the [editor workflow](../../scripts/README.md#model-catalog-editor) for launch, offline operation, refresh, simulation, conflicts, and reinstalling a saved snapshot. Run the maintained offline suites from the checkout root. The editor suite runs the JavaScript reducer with Node.js (`node` on PATH) and requires no npm installation. The editor itself runs with Python 3 and a browser.

| Focus | Command |
| --- | --- |
| Shared routing, pricing, and catalog contract | `python3 scripts/tests/tooling/test_catalog_contract.py` |
| Editor HTTP behavior, persistence, and JavaScript reducer | `python3 scripts/tests/tooling/test_model_catalog_editor.py` |
| Update discovery and proposals with source fixtures | `python3 scripts/tests/tooling/test_catalog_updates.py` |
| Routing outcome grader and negative controls | `python3 scripts/tests/tooling/test_routing_benchmark.py` |

Use `python3 scripts/test-all.py --list` and `python3 scripts/tests/runner/test_test_all.py` to verify that each suite is registered once. Run `python3 scripts/tests/installers/test-skill-copy-policy.py` for fixture coverage of the copy profiles. Use verify-skills in a disposable home to confirm that the installed router works offline from an unrelated directory with its own catalog and without editor assets. Repeat the install to check stable results. Verify the board at desktop and phone widths and check live source discovery separately. Report actual routing trials and measured costs separately from the offline benchmark.

## Fixtures that must remain meaningful

- Fake provider envelopes must carry results from real underlying tool operations when those operations are the behavior under test. Execute the public CLI/helper and capture actual argv, exit, state and file readback; invent only the provider transport envelope, not positive component outputs.
- Keep offline fixture coverage distinct from native/provider proof. Ground required execution and identity evidence in retained provider output; a passing fixture cannot establish host behavior.
- A benchmark root selector does not establish delegated child selectors. Bind claims to actual session/child context and keep state generations separated across resets. Preserve original automated outcomes separately from a versioned independent native-evidence assessment.
- For checks that certify a correction before a fast-forward, compare the tested checkout with the resulting integration checkout in a disposable repository. Both can report clean Git status while an ignored target or a symlink stored as a regular file changes what the same command reads. See the [correction fixtures](../../skills/default/execplan-implement/evals/test_implement.py).
- Disposable Git commits set fixture identity and `-c commit.gpgsign=false`; never change user Git configuration.
- Cancellation descendants inherit output pipes. Assert bounded `communicate()` reaches EOF from descendants as well as the runner before cleanup. Cleanup-only kills occur after assertions and cannot make a leaked descendant pass. Cover graceful shutdown and forced termination after the suite leader exits in [test_test_all.py](../../scripts/tests/runner/test_test_all.py).
- Imported provider helpers need isolated registered package/module specs. Put logs/audit files and rotation companions under writable `TemporaryDirectory` fixtures; patch locations rather than writing protected source or installed trees. See [test_helpers.py](../../scripts/tests/tooling/test_helpers.py).
- Keep [test-common.sh](../../scripts/tests/support/test-common.sh) `mock_bin` on `printf "%b\n"` so escaped newlines produce executable mocks.
- Serialize generator and installer suites that mutate shared fixture files. Preserve failures and report missing prerequisites as errors.

Evidence: restored `.agents/instructions/testing/scripts.md` policy at `092038394a2e3bb0cc21fffdec2eb60a12cece29`; linked test seams and [suite registry](../../scripts/test-all.py) checked 2026-10-21. Recheck when fixtures, public CLIs, registry ownership, or process cleanup changes. Source inspection does not replace running the selected suite or native/provider proof.
