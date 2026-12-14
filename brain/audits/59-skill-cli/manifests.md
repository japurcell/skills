# Consume the existing ordered ruminate manifests

Outcome: deferred

## Evidence

Base: d1d43d79fe9e7f203246086b6a6f08a6646d6455
Environment: macOS (Darwin), Python 3.14.6, RTK 1.3.0. All history inputs were synthetic files under an isolated HOME; no personal histories were read.
Inputs: 21 synthetic Codex sessions with matching project metadata, large enough to form two default batches. The project and extraction paths contained spaces and Unicode. A prior stale manifest was seeded under the requested output path.
Comparison: The relocated documented wrapper printed the same two ordered manifest batches as the direct project-mode JSON `manifests` array. The native readback worker received each path from each consumer in sequence and returned the exact path, line count, and ordered entries. Both paths preserved the same 11-item and 10-item batch contents. The empty case produced no assignments from either consumer. The stale manifest was not assigned. On a bad synthetic source root, direct extraction exited 2 with stderr and no stdout; the documented wrapper surfaced the diagnostic and stopped before printing or assigning a path, exiting 1 with the `CalledProcessError` traceback.
Observation: No missed, duplicated, reordered, stale, or corrupted assignment occurred. Spaces, Unicode, batch order, empty output, and failure all reached the consumer as expected. The wrapper adds a traceback and changes the outer failure status to 1, while preserving the failure and preventing assignment. The paired case did not show a swallowed failure or another wrapper-attributable dispatch defect.
Failed condition: The shipment gate requires a paired synthetic case showing a missed, duplicated, reordered, or stale assignment, a swallowed failure, or actual path corruption attributable to the wrapper. None occurred, so a shorter invocation is not supported by this evidence.
Reopen: Rerun the relocated documented wrapper and direct JSON-array consumer over a synthetic project with at least 21 matching sessions, spaces and Unicode in the project/output paths, two or more batches, a seeded stale manifest, an empty result, and an invalid source root. Capture each path and matching completion at the native worker boundary with a positive control. Reopen only if the paired trace shows a wrapper-attributable path/order discrepancy, stale or invalid assignment, or a swallowed failure.
Artifacts: Private synthetic fixture and retained logs at `/private/var/folders/gx/mt30j4xd1zq0cyt0mp86q8300000gn/T/ruminate-manifest-13js90qm/` (`comparison.json`, `raw-process-logs.json`, `edge-case-logs.json`, `native-dispatch-trace.json`, `reproduce-comparison.py`, and `reproduction-result.json`). The fixture is mode 700 and contains synthetic data only.
Reproduce: `rtk proxy python3 /private/var/folders/gx/mt30j4xd1zq0cyt0mp86q8300000gn/T/ruminate-manifest-13js90qm/reproduce-comparison.py`; `rtk proxy python3 -B skills/default/brain-install/tests/test_skill_workflows.py SkillWorkflowTests.test_relocated_documented_invocation_only_supplies_current_worker_inputs`; `rtk proxy python3 -B -m unittest discover -s skills/default/brain-install/tests -p 'test_*.py'`; `rtk proxy python3 -B skills/default/brain-install/tests/test_install.py RepositoryParityTests -v`. Native worker inputs and completions are recorded in `native-dispatch-trace.json`.

## Decision

Defer the proposed invocation change. Keep the existing JSON contract and documented wrapper. The direct array consumer was feasible and equivalent in the paired synthetic run, but the measured comparison did not establish an actual dispatch defect that would justify editing the skill or its tests.

## Verification

The relocated documented-invocation test passed. The portable brain-install suite passed: 79 tests, 4 skipped for platform-specific ACL behavior. Repository parity passed: 2 tests. The native readback worker returned both wrapper paths and both direct-array paths in the expected order; its exact call arguments and matching completions, paired by reproducible SHA-256 event keys, are retained outside the worktree.
