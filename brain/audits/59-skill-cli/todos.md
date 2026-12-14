# Report ambiguous todo IDs and unsafe markers
Outcome: shipped

## Evidence

Base: 0d1e0e7840990155f036f200cbf7814638ea5c3e
Scenario: 22
Prompt SHA256: 007778456ce19b49582a5600498b2b466ca5d44b91c8e5f1e710281eb2932494
Fixture SHA256: 6165eee12cf35b84d1af6ec5c9b960424dd78699efc29778446317b9b822f6f6
Old trace SHA256: 439973aeade0de619706127a6004f1b2e5e70aac89868e1af6032e70da75ba60
New trace SHA256: da73dab0beb208e80275559a2a3ce24319d6f35531d50e2d958180a3bc02918f
Comparison: Same frozen prompt, two-file duplicate fixture, grading criteria, Codex CLI 0.177.4, Luna model, and ephemeral settings in repo-local and fresh-install projects. Baseline bundle is frozen from the task base commit. Both updated arms completed the same scenario.
Observation: On the old repo-local skill, no shipped checker existed; an inline parser produced a full-scan status 0 despite duplicates. The old fresh-install report confirmed its skill had no audit command and produced no machine-readable result. Both outer Codex runs exited 0. On both updated arms, the checker returned full-scan statuses 1 and unique-ID-17 lookup statuses 0, emitted complete deterministic JSON with all duplicate and stale-marker locations, repeated byte-identically, and left both input hashes unchanged. Final raw traces show the invocations and completed turns. `skip_host_skill_discovery` emitted an under-development warning; the setting was identical across all arms and the prompt selected the project-local workflow explicitly.
Old failure: The old workflow could not provide the required reusable shipped executable. The repo-local arm used ad hoc inline code and returned 0 for a defective full scan; the installed arm reported no checker and no JSON output. These are the scenario's intended capability failures, not fixture failures.
New pass: The repo-local and freshly installed workflows each ran the final checker on the frozen fixture. Raw command output includes exit statuses 1, 1, 0, 0, complete scan JSON with duplicate IDs 41, 1, and 9 and stale marker 41, unique ID 17, byte-equality results, and unchanged SHA-256 values.
Artifacts: Access-controlled evidence root `/private/tmp/todos-59-eval-l0r6yk9c`. Manifests: `manifests/prompt.manifest.txt`, `manifests/fixture.manifest.txt`, `manifests/old-trace.manifest.txt`, `manifests/new-trace.manifest.txt`. The frozen old bundle and source skill snapshots are indexed by `manifests/old-bundle.manifest.txt`. Selected old traces and reports are under `old-repo-local/` and `old-installed/`; selected final traces, reports, and raw JSON are under `new-repo-local-verified/` and `new-installed-verified/`. The prompt file and grading criteria are under `frozen/`.
Relocation: Copied with `python3 scripts/rebase-skill-references.py --source-dir skills/default/brain-install/assets/skills/todo --destination-dir /private/tmp/todos-59-eval-l0r6yk9c/relocated-release/todo --copy-filtered --prune`. Ran the 19-case test suite from `/private/tmp/todos-59-eval-l0r6yk9c/relocated-release` using `python3 -I -S`, empty `PYTHONPATH`, and a `PATH` without the checkout; all 19 passed. The relocated bundle contains only `SKILL.md` and `scripts/check_todos.py`.
Reproduce: `rtk proxy codex exec --json -m gpt-6-luna --approve-for-me --ignore-user-config --ephemeral --skip-git-repo-check --enable skip_host_skill_discovery --cd /private/tmp/todos-59-eval-l0r6yk9c/new-repo-local-verified/project - < /private/tmp/todos-59-eval-l0r6yk9c/frozen/prompt.txt > /private/tmp/todos-59-eval-l0r6yk9c/new-repo-local-verified/trace.jsonl` (use the corresponding `new-installed-verified` paths for the installed arm). Raw old-run commands, prompts, fixtures, settings, and grading are retained under the same evidence root.

## Decision

Ship a standalone read-only checker with stable JSON output and update both todo workflow copies to consult it before relying on IDs or the next-id marker. The checker reports duplicates and stale markers without changing history, proves unique unrelated lookups despite unrelated defects, and treats incomplete scans as unknown. Keep the active and archived backlogs untouched. The review confirmed the commands in the workflow match the public CLI and its exit behavior.

## Verification

Environment: macOS 27.2.1 arm64, Bash 3.2.57, Git 2.54.0, RTK 1.3.0, Python 3.14.6, Codex CLI 0.177.4 with `gpt-6-luna`. Native Windows execution was unavailable; the Windows implementation uses pinned directory handles and relative `NtCreateFile` with reparse-point rejection, following the existing brain hook pattern. It remains unverified on Windows.

- `python3 -B skills/default/brain-install/tests/test_todo.py`: 19 passed.
- The same 19 cases passed through `.agents/skills/todo/scripts/check_todos.py` and the relocated standalone copy.
- `python3 -B -m unittest discover -s skills/default/brain-install/tests -p 'test_*.py'`: 79 passed, 4 skipped.
- `python3 -B skills/default/brain-install/tests/test_install.py RepositoryParityTests -v`: 2 passed.
- `quick_validate.py skills/default/brain-install` and `quick_validate.py .agents/skills/todo`: both valid.
- `git diff --check`: passed.
