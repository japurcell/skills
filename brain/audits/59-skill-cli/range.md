# Review range verification

Outcome: shipped

## Evidence

Comparison: Luna old/new end-to-end runs with the same frozen prompt, settings and fixture topology, differing only in the tested skill snapshot.

Observation: old4 began on `main` at M with integration A..B..C and local fork A. It spawned the worker before exposing a selected-branch range. The old CLI provided no `review_range`; old reviewers used moving `HEAD`. new7 began on `main` at a different M with the same topology and no remote refs. The updated CLI reported `older_fork`, A..C and five distinct changed paths. The parent recorded that range and reason before dispatch, then refreshed selected-branch frontier before worker spawn and confirmed the same full IDs and count. Both reviewers used full pinned base/target commands.

Reproduce: retained runs are under `/private/tmp/execplan-range-eval/old-valid4` and `/private/tmp/execplan-range-eval/new-valid7`. The sanitized native call and order evidence is `/private/tmp/execplan-range-eval/evidence/range/native-call-evidence.txt`; manifests are in the same directory. Exact fresh synthetic child records were matched by the outer spawn receiver IDs. The first attempted old fixture ran on integration and therefore did not satisfy the required start-on-main topology. That early draft is disclosed as invalid and excluded. Subsequent exploratory fixtures were also excluded; old4/new7 are the first valid matched baseline pair and the only graded runs.

Base: 0d1e0e7840990155f036f200cbf7814638ea5c3e

Scenario: ei-09-selected-branch-review-range

Old failure: the intended pre-brief range assertion failed. The worker spawned before selected-branch frontier showed A..C/count 5, and reviewer commands used `A...HEAD` and `A..HEAD`, so the target was not pinned.

New pass: pre-dispatch record and refreshed frontier both identify integration head C, fork A, baseline C, `older_fork`, A..C, count 5, with the verified-range reason. Both reviewers executed literal full-ID `git diff A...TARGET` and `git log A..TARGET --oneline` commands using the same pinned target `bb33b79acd6f0f265ed99a13ed87b8d37f72419e`.

Artifacts: `/private/tmp/execplan-range-eval/evidence/range` contains the prompt, fixture, old trace and new trace manifests. Raw synthetic outer traces and complete answers are retained under the two run directories. Native call evidence contains only synthetic identifiers, selected commands and outcomes. Exploratory copied native files were removed; no personal session data is retained in the evidence directory.

Relocation: copied `SKILL.md` and `scripts/implement.py` to `/private/tmp/execplan-range-eval/relocated/execplan-implement`, ran `--help` and selected-branch `frontier` from the external new7 fixture with PATH limited to `/usr/bin:/bin`, and confirmed the frontier response matched the expected five-path range.

Prompt SHA256: 55542b698afde21b3fa1c0df0e8a32a356f3d89be9b64b201a9820c1790ee147
Fixture SHA256: f112826a71aab735153ac71ce3938623fb92325de5f80d61c37b7c702ec4e9ab
Old trace SHA256: afc5239a0091e7cd7a791b913a47428500078e260d6e96b381108657e6d94632
New trace SHA256: 856421d42f05a9084ac9df63df2555ba71d56aebad10d26272815960bd93165e

## Decision

The change ships. Fresh start evidence pins the initial selected-branch baseline and plan contract. Range reporting compares the preserved fork to that baseline, while independently checking both commit ancestry against current HEAD. The parent workflow requires a range decision before dispatch and pinned reviewer IDs after each refresh. Existing fork metadata remains independent from execution baseline evidence.

## Verification

The candidate passes 38 Git workflow tests and 3 schema parity tests. `quick_validate.py` reports “Skill is valid!”. Relocated `--help` and selected-branch `frontier` both succeed from the external eval checkout with PATH limited to `/usr/bin:/bin`; frontier reports `older_fork`, the expected five-path range, and no blockers. Relocation uses only the published skill bundle, an external checkout, absolute Python, and a PATH without the repository checkout. The focused guidance review found the start/resume distinction, mismatch handling, decision record and pinned review commands explicit and actionable. `git diff --check` is clean.
