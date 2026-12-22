# Skills

This repository publishes reusable agent assets for Codex, GitHub Copilot, and Gemini:

- **Skills** in category folders under `skills/`, with the default bundles in `skills/default/`, for reusable task workflows such as `frontend-design`, `create-skill`, `prd`, `code-review`, and `commit`
- **Custom agents** in `agents/` such as `code-architect`, `code-explorer`, `code-reviewer`, and `grader`
- **Copilot global configs** in `.copilot`
- **Gemini global configs** in `.gemini`
- **Codex global hook sources** in `.codex`; generated Codex custom agents are installed outside the repository

Canonical agent-facing guidance lives in `.agents/`.

## Installation

Install or refresh the locally loaded copies with:

```bash
./scripts/install.sh
```

On Windows (or anywhere with PowerShell 7+), use the equivalent PowerShell installer:

```powershell
pwsh scripts/install.ps1
```

It produces the same installed layout as `install.sh`.

Both commands install default skills by default. Add `--forest-service` (or
its alias `--fs`) to include Forest Service skills. To force a default-only
install even when the environment opts in, use `--no-forest-service`:

```bash
./scripts/install.sh --forest-service
./scripts/install.sh --no-forest-service
INSTALL_FOREST_SERVICE_SKILLS=true ./scripts/install.sh
```

```powershell
pwsh -NoProfile -File scripts/install.ps1 --forest-service
pwsh -NoProfile -File scripts/install.ps1 --no-forest-service
$env:INSTALL_FOREST_SERVICE_SKILLS = 'true'; pwsh -NoProfile -File scripts/install.ps1
```

Without a selection flag, set `INSTALL_FOREST_SERVICE_SKILLS` to `1` or
`true` to include Forest Service skills, or `0` or `false` to install only
default skills. Values must match these strings exactly, ignoring case; unset
or empty means default only. An explicit selection flag takes precedence over
this variable. The Forest Service category includes `agency-priorities` for
strategic alignment and `accomplishment-report` for completed ExecPlan reports
with estimated AI time and cost savings. Both `skills/default/` and
`skills/forest-service/` source directories must exist; each skill directory
must contain `SKILL.md`. The installer places selected skills directly in
`~/.agents/skills/<name>/`. A later default-only install leaves previously
installed Forest Service skills in place.

Use `-h` or `--help` to print usage to stdout and exit 0 without installing.
Successful installation exits 0. Invalid or conflicting
arguments, or an invalid nonempty environment value when no selection flag is
given, print a diagnostic to stderr and exit 2. Missing category directories,
skill directories without `SKILL.md`, and duplicate skill directory names
across categories print a diagnostic to stderr and exit 1. Restore the missing
category, add the reported `SKILL.md`, or rename one of the conflicting
directories, then rerun the installer. Other installation failures also exit
1 with a diagnostic. Successful install status goes to stderr; help goes to
stdout.

The installer copies:

- `skills/default/` entries into `~/.agents/skills`
- top-level `references/` entries into `~/.agents/references` when that directory exists
- top-level `agents/*.md` files are the canonical custom-agent source for all three providers: Markdown copies go to `~/.gemini/agents` and `~/.copilot/agents`, while generated personal TOML goes to `~/.codex/agents` (or `$CODEX_HOME/agents` when `CODEX_HOME` is set)
- `.copilot/hooks/` entries are copied to `~/.copilot/hooks` when that directory exists
- `.gemini/` contents into `~/.gemini`, then `.gemini/global-settings.json` into `~/.gemini/settings.json`
- `.copilot/copilot-instructions.md` into `~/.copilot/copilot-instructions.md`
- maintained `.codex/hooks/` scripts into `~/.codex/hooks`, then safely merges the required-skill `SessionStart` registration from `.codex/global-hooks.json` into `~/.codex/hooks.json`

Before copying skills, installers filter temporary artifacts such as Python
bytecode (`__pycache__`, `.pyc`, `.pyo`), Python tool caches, and Finder metadata
(`.DS_Store`). Upgrades also remove stale matching artifacts from installed skill
trees. The shared exclusion policy is maintained in
[`scripts/rebase-skill-references.py`](scripts/rebase-skill-references.py).

Both installers require stable Rust Token Killer (RTK) 0.50.0 or newer on `PATH` before changing installed files. They set only `[hooks] suppress_hook_warning = true` in the user's RTK config (`~/Library/Application Support/rtk/config.toml` on macOS, `~/.config/rtk/config.toml` on Linux, or `%APPDATA%\rtk\config.toml` on Windows). An existing config is backed up as `config.toml.bak` before a change; a correct config stays byte-identical. An existing backup or ambiguous TOML stops the install for manual review. This account-wide setting suppresses the false missing-hook advisory for explicit commands while leaving other RTK diagnostics visible. The installers do not download RTK. They remove old prerelease files only when ownership and content or receipt hashes match, and report modified files for manual review. Copilot and Gemini still use automatic RTK forwarding.

The Codex merge preserves unrelated hooks. A real configuration change keeps the previous valid file as owner-only `~/.codex/hooks.json.bak`; malformed existing JSON is left unchanged and stops installation. After installing or changing the non-managed hook, open `/hooks` in Codex CLI to review and trust its exact definition.

### Retired hook installations

The scanner, scan-status, Tool Guardian, and send-event hooks, standalone scanner
CLI, and Git gates are no longer maintained or installed. Provider refresh removes
exactly owned retired registrations and unchanged retired hook assets. Modified
files, unrelated handlers, and runtime logs are preserved for manual review.

Provider refresh does not uninstall a separately installed scanner CLI bundle or
discover repository-local Git gates. If a repository gate is active, uninstall it
with the legacy CLI before removing its scanner bundle.

The repository-state guard is retired from maintained source and fresh installs. An older installation may still have `~/.copilot/hooks/scripts/repository-state.py`, `~/.gemini/hooks/scripts/repository-state.py`, or `~/.codex/hooks/repository-state.py`. Review `~/.copilot/hooks/hooks.json`, `~/.gemini/settings.json`, and `~/.codex/hooks.json` for matching `repository-state.py` commands before manually removing those entries and files. On Windows, use the equivalent paths under `%USERPROFILE%`; Gemini's settings path is `%USERPROFILE%\.gemini\settings.json`. Back up modified configuration first, preserve unrelated hooks, and use each provider's hook review or trust flow afterward. The installers retire only known, exactly owned registrations; other retired scripts and registrations still require manual review.

### Old Markdown Health installations

The former user-global Markdown Health checker is no longer maintained or included in fresh installs. An older installation may still run it. If you want to retire an installed copy, inspect your user hook configuration and remove only the `markdown-health.py` handlers from `~/.copilot/hooks/hooks.json`, `~/.gemini/settings.json`, and `~/.codex/hooks.json` where present. Then remove the old script at `~/.copilot/hooks/scripts/markdown-health.py`, `~/.gemini/hooks/scripts/markdown-health.py`, or `~/.codex/hooks/markdown-health.py` after confirming no registration still needs it. Keep shared `audit.log` history and the dedicated `markdown-health-state` directories unless you separately decide to archive or remove that data.

Published benchmark workspaces sit beside their owners under `skills/<category>/`; their `-workspace` suffix keeps them out of installations.

Codex TOML files and `.skills-repo-agents.json` in the selected Codex agents directory are installer-managed. Do not edit them manually: update the canonical top-level Markdown source and rerun an installer. Each source file must be a regular UTF-8 Markdown file with YAML frontmatter containing non-empty `name` and `description`; its body becomes the exact `developer_instructions` value. The Codex converter removes only stale TOML files recorded in its manifest and leaves every unrecorded personal agent untouched.

## CLI dependencies

- Core tooling: `bash`, `python3`, and `git`
- Hook runtime: `python3` (standard library)
- Hook formatting: `npx` (with `oxfmt`) for JS/TS files, `dotnet` SDK for C# files
- Agent shell workflows: stable `rtk` 0.50.0 or newer (required by the installers)

### [Session End Hook](./.copilot/hooks/hooks.json)

For the session-end hook to work, add these lines to your vscode settings.json file:

```json
{
  "terminal.integrated.enableVisualBell": true,
  "terminal.integrated.bellDuration": 500,
  "accessibility.signalOptions.volume": 100,
  "accessibility.signals.terminalBell": {
    "sound": "on"
  }
}
```

## Working in this repo

1. Edit published skill sources in `skills/<category>/`, custom agents in `agents/`, and hook/config sources in `hooks/`, `.codex/`, `.copilot/`, or `.gemini/`.
2. Rerun `./scripts/install.sh` to refresh the installed local copies.
3. Run `./scripts/test-all.py` for all maintained test suites, or use targeted checks from [testing guidance](brain/codebase/testing.md). See the [scripts and maintained test map](scripts/README.md) for owners and focused commands.

### Brain hooks

The standalone brain hooks maintain the root index and load it at supported session starts and resets. See [portable brain hook setup, limits, and verification](brain/codebase/brain-hooks.md). Existing user installations require an explicit reinstall.

### Generated provider hooks

The checked-in Python hooks marked `Generated from hooks/families/...` are
runtime-local outputs; do not edit them directly. Change their canonical source
under `hooks/`, regenerate all owned outputs, and verify freshness before
committing:

```bash
python3 scripts/generate-hooks.py --write
python3 scripts/generate-hooks.py --check
python3 scripts/tests/hooks/test-generate-hooks.py
```

`--write` is the only generator action that changes files. `--check` is
read-only and exits `1` when an owned output is stale or missing. Both installers
run that check before changing an installation destination; on stale output they
stop and print the `--write` recovery command. Installers copy the checked-in
generated files; they never generate repository sources. The manifest lists all
maintained executable outputs.

Ignore `skills/*/*-workspace/**/outputs/` and `.agents/skills/*-workspace/**/outputs/` during normal edits and reviews. Those files are benchmark fixtures, not maintained source.

## Authoring notes

Current agent-facing guidance lives in `brain/codebase/`; begin at `brain/index.md`. After code changes, run `reflect` and persist only durable findings.

### Skill format

- Use `SKILL.md` as the entry point.
- Start each `SKILL.md` with YAML frontmatter.
- Keep `name` lowercase kebab-case.
- Keep descriptions concrete and trigger-oriented.

### Agents

- Store each custom agent as a single Markdown file in `agents/`.
- Use YAML frontmatter with `name` and `description`.
- Keep the body focused on execution guidance, output shape, and decision criteria.

## Validation

Run all maintained automated test suites on macOS or Linux with:

```bash
./scripts/test-all.py
./scripts/test-all.py --list
./scripts/test-all.py --help
```

The runner needs Python 3, `bash`, `git`, `jq`, PowerShell 7+ (`pwsh`), and
Node.js (`node`) on `PATH`, plus the usual Unix shell utilities. Install missing tools
with your system package manager before running tests; the runner never installs
dependencies. `--help` and `--list` need only Python. Invoke the script by its path
from any directory; suites run from its containing checkout, which must be writable.

By default the runner starts up to eight suites concurrently, capped by the CPU
count, and continues after failures. Output from different suites can interleave.
Use `--jobs 1` to run one suite at a time. The Bash and PowerShell installer
suites still run independent cases in parallel. Child stdout and stderr stream
live on separate channels. Progress, failure codes, and the summary go to stderr.
The runner emits plain text without terminal escape sequences. Suites receive
EOF on stdin. The runner never reads your input or prompts.
Host-specific skips remain visible in suite output, so a successful suite run does
not imply that platform-specific tests ran on every host.

Exit codes are `0` for successful suites, `1` for suite failures, `2` for usage,
dependency, or runner errors, `130` for Ctrl-C, `143` for SIGTERM, and `141` if the
runner encounters a broken pipe. Child broken-pipe failures do not stop later suites.
Cancellation signals every active suite and its descendants as a process group.
All groups share five seconds for cleanup before forced termination.
A second Ctrl-C forces termination immediately. Suites have no default timeout.
CI may impose an overall job timeout.

The explicit suite registry includes installer, hook, helper, linter regression,
runner, and model-router policy CLI tests. It excludes lint-only checks, formatting,
live model evaluations, archived tests, and generated fixtures. Native Windows is
not supported by this aggregate command; individual PowerShell tests remain usable.

Run the narrowest command that covers your change. Canonical agent-facing validation routing lives in [testing guidance](brain/codebase/testing.md).

For hook changes, use the targeted [source checks](brain/codebase/hook-testing.md). Before authorized live validation, refresh installed copies and follow [live-hook testing](brain/codebase/live-hook-testing.md); honor task-specific installation ownership.

For the Codex required-skills hook and installer, run:

```bash
bash scripts/tests/hooks/test-codex-hooks-startup.sh
bash scripts/tests/installers/test-install.sh
```

When PowerShell 7 is available, also run `pwsh -NoProfile -File scripts/tests/installers/test-install.ps1`.

For the generated Codex custom-agent path, run:

```bash
python3 scripts/tests/installers/test-codex-agents.py
bash -n scripts/install.sh
bash scripts/tests/installers/test-install.sh
pwsh -NoProfile -File scripts/tests/installers/test-install.ps1
./scripts/install.sh
codex --version
```

The installer output identifies the resolved Codex agent destination. Parse an installed TOML file with `python3` and compare `developer_instructions` with the source body when validating a local client.

## Additional docs

- [Instruction routes](brain/codebase/index.md) - select guidance by task.
- Activate the `brain` and `reflect` skills to maintain persistent knowledge.
- [Testing guidance](brain/codebase/testing.md) - focused validation routes.
- [Codebase index](brain/codebase/index.md) - optional limitations and source references.
