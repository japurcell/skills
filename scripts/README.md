# Scripts and maintained tests

Run commands from the repository root. Public commands stay in `scripts/`; private maintained test suites and their support live under `scripts/tests/`. The suite registry in `test-all.py` is explicit. Runtime commands do not discover tests.

Use `python3 scripts/test-all.py --list` to inspect the maintained suite list and `python3 scripts/test-all.py` for the full aggregate. Use `python3 scripts/test-all.py --help` for the full prerequisite list, including Node.js (`node` on PATH) for the editor reducer test. Up to eight suites run concurrently by default and their output can interleave. Use `python3 scripts/test-all.py --jobs 1` for one suite at a time. Bash and PowerShell installer suites run independent cases concurrently in disposable homes. Focused commands below run only the relevant evidence. `scripts/tests/support/` contains shared test fixtures, not a public API.

## Install and refresh

Public entrypoints: `scripts/install.sh`, `scripts/install.ps1`, `scripts/install-codex-hooks.py`, and `scripts/install-codex-agents.py`.

Provider refresh removes owned retired provider hooks, but it does not find or
uninstall separately installed scanner CLI bundles or repository-local Git gates.
Uninstall active repository gates with the legacy CLI before removing their scanner bundle.

`hooks/manifest.py` lists the checked-in runtime files rendered from canonical family sources under `hooks/`. For those declared targets, regenerate with `python3 scripts/generate-hooks.py --write` and verify freshness with `python3 scripts/generate-hooks.py --check`. This ownership rule applies only to manifest targets, not every provider hook file.

Focused installer evidence: `bash scripts/tests/installers/test-install.sh`, `pwsh scripts/tests/installers/test-install.ps1`, `python3 scripts/tests/installers/test-install-codex-hooks.py`, and `python3 scripts/tests/installers/test-codex-agents.py`. Installer test fixtures and private shared helpers stay in `scripts/tests/`.

## Hook behavior and generated providers

Edit canonical hook sources under `hooks/` and regenerate provider outputs with the command above; do not hand-edit generated copies. Provider suites are `bash scripts/tests/hooks/test-hooks-startup.sh`, `bash scripts/tests/hooks/test-hooks-rtk.sh`, and their Codex/Gemini counterparts in the same directory. Generation and brain-hook checks are `python3 scripts/tests/hooks/test-generate-hooks.py` and `python3 scripts/tests/hooks/test-brain-hooks.py`.

The canonical source owns runtime behavior for each manifest target. Provider-local generated scripts must remain standalone. Gemini's SessionStart required-skill entrypoint is provider-authored at `.gemini/hooks/scripts/skill-context-injector.py`; the installers copy the checked-in `.gemini/hooks` tree. It imports shared audit and skill-loading helpers from manifest-owned families `hooks/families/audit.py` and `hooks/families/common.py`. The generator freshness check covers those helper outputs, not the entrypoint itself. Its focused behavior suite is `bash scripts/tests/hooks/test-gemini-hooks-startup.sh`. Private hook fixtures and helpers are alongside the maintained suites; shared cross-suite shell helpers are in `scripts/tests/support/`.

## Tooling and maintenance

Tooling and shared test harness checks live in `scripts/tests/tooling/` and `scripts/tests/runner/`. For example, run `bash scripts/tests/tooling/test-cleanup-skill-workspaces.sh`, `python3 scripts/tests/tooling/test_helpers.py`, and `python3 scripts/tests/runner/test_test_all.py`. The harness owns the explicit suite list; `scripts/tests/runner/test_test_all.py` independently checks that maintained suites are represented.

The repo-maintenance commands `scripts/import-skill-repos.sh` and `scripts/pull-skill-repos.sh` are human-only. Agents should use targeted verification and maintained test commands instead.

## Model catalog editor

The editor runs with Python 3 and a browser. Run `python3 scripts/edit-model-catalog.py` from the checkout. The launcher starts a loopback server and opens the editor in your default browser. Use `--no-open` to print the URL for manual launch, `--offline` to disable remote source checks, or `--help` to see the options. Press Ctrl+C in the terminal to stop the server. If the browser fails to open, the launcher exits with status 1. Rerun it with `--no-open`, include `--offline` if you used it before, and open the new URL printed in the terminal.

Drag models into preference order or use the board's move controls. Use **Simulate route** to run a request through the production routing policy against your draft. Inspect the ordered eligible models and estimated token charges for the workload you supply. The CLI continues to use the saved catalog until the draft is saved.

Use **Refresh sources** in the updates panel to check the public GitHub Copilot documentation. Review proposed changes first. Under **Manual checks and source notes**, compare the published details with your draft. If the draft already matches, you can leave it alone or dismiss the note.

Hover over a model or focus it with the keyboard for a short summary of its recommended task, context window and reasoning support. Open the model for its full **Copilot capabilities**, client and plan availability, limits and dated sources. Choose **Assignments** to jump to category and effort controls. The category picker also searches tasks and strengths. These details come from the source cache and never change routing or assignments.

For a new model, choose **Verify and add**. The editor fills in published rates when it finds a unique, verified match for the model and provider. Check the suggested stable ID against your runtime’s model list and select the supported efforts. **Apply to draft** puts the model in **Not assigned**. Assign it to a category when you want it considered for routing. The board and simulator remain available offline or when a source is unavailable.

Setting an explicit effort for a category adds that level to the model’s supported efforts. Only the selected assignment changes. Check that your runtime accepts the level before saving. To remove a supported level, change any assignments using it first.

Choose **Save changes**, review the diff and validation, then choose **Confirm save**. The editor checks the base revision and writes the validated catalog atomically.

If the file changed on disk, **Download draft** preserves a recovery copy. Choose **Reconcile changes…** to combine independent edits and choose which overlapping values to keep. When a model identity change conflicts with assignments, choose one complete catalog. Reconciliation resets undo history. Review the resulting draft before saving. Confirming **Reload catalog…** discards the draft. If the catalog opens read-only, repair the reported file problem on disk and reload.

Installed routers use their own offline catalog snapshots. Reinstall the router skill from the updated checkout to pick up the saved catalog. The editor and browser assets are checkout tooling.

The editor test suite uses Node.js to exercise the JavaScript reducer and requires no npm installation. Run the [focused offline suites](../brain/codebase/script-testing.md#model-catalog-editor) directly or use the aggregate at the top of this guide.

## Platform evidence

POSIX shell checks run in the supported POSIX environments. PowerShell suites under `scripts/tests/` and the Windows workflow provide native Windows evidence; POSIX results do not replace those checks. Use the direct PowerShell command shown in the relevant suite or workflow for Windows-only installer, provider, lifecycle, and RTK behavior.

## Related guidance

- [Script and installer ownership](../brain/codebase/scripts-and-installers.md)
- [Testing routes and evidence limits](../brain/codebase/testing.md)
- [Hook testing](../brain/codebase/hook-testing.md)
- [Installer testing](../brain/codebase/installer-testing.md)
