# Consume the existing ordered ruminate manifests

## Decision

Use only source and synthetic fixtures. Do not invoke ruminate on personal history. Use isolated synthetic homes, explicit synthetic sources and an existing private temporary directory created with `tempfile.mkdtemp(prefix="ruminate-")`. Start with `skills/default/brain-install/tests/test_skill_workflows.py` and its relocated invocation test. In project mode the extractor already returns a JSON object with accepted_count and ordered absolute manifests. The consumer is the parent creating the step 3 worker assignments. Compare the current Python wrapper with passing that array directly to this parent. Record the actual ordered assignment arguments using an isolated trace. Use a disposable consumer fixture to demonstrate feasibility before any edit.

Prefer reuse. Ship a shorter documented invocation only if the consumer preserves every path, order, error and empty case, and a paired case demonstrates a missed, duplicated, reordered or stale assignment, a swallowed failure, or an actual path corruption in the old workflow attributable to the wrapper. Wrapper length or an extra process alone cannot justify shipment. If a line-only consumer is claimed, identify it and demonstrate the actual incompatibility first. Without evidence, keep the existing JSON contract and record the decision. No new output flag or parser in this plan.

## If supported

First add a synthetic scenario to `skills/default/brain-install/evals/evals.json`. Grade the actual paths sent to workers against the extractor's current manifest paths, including order and no launches for failure or empty output. Do not score the choice of invocation syntax. Confirm completed old runs fail this specific requirement. Update step 2 and the handoff into step 3 in `skills/default/brain-install/assets/skills/ruminate/SKILL.md` first, then synchronize `.agents/skills/ruminate/SKILL.md` byte-for-byte. Document `python3 "<ruminate-skill-path>/scripts/extract-conversations.py" "<temporary-directory>/extracted" --project .` from the project. Read only the returned manifests array on exit 0. Do not alter source restrictions, attribution, explicit activation, cleanup or the extractor.

## Verification

Preserve the existing relocated test's full behavior. In `SkillWorkflowTests.test_relocated_documented_invocation_only_supplies_current_worker_inputs(self) -> None`, adapt how the test executes the actual documented command and captures the JSON if the example changes. Keep all positive, empty, failure and stale-path assertions. Independently inspect the worker inputs in the new behavioral trace. Cover spaces, Unicode, multiple batches and prior outputs. Run **portable** and **parity**. Never substitute a hardcoded test-only invocation for the documented one.
