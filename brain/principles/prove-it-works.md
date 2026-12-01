# Prove It Works

**Principle:** Match evidence to the claim.

A fresh check is not a required step for every task. Use one when a claim about actual behavior needs evidence.
Honor checks required by the task or project; a prior saved result does not satisfy an explicit fresh-check requirement.

- Separate observed behavior from source intent, reports, and inference. For actual behavior, use the relevant entry point or user path when available; record inputs, conditions, and output or state; compare with an expectation derived independently from a contract, specification, or rule; report differences, limits, and unknowns.
- Match evidence to its limits: source or configuration shows intent; build output shows a build result; test or command output covers its inputs and environment; artifacts show current state, not cause or the absence of other effects; reports show what they say unless underlying evidence is included.
- Attribute saved evidence in the published claim itself (e.g., “The saved run showed ...”). Use saved results only for matching artifacts, revisions, environments, and conditions.
- When directly observing state, check the current value or process liveness rather than a cached representation or proxy; if observation fails, check the observation method as well as the system.

## Code / Features

When a claim concerns actual code or feature behavior, use the relevant entry point or user path when available. Record inputs, conditions, and output or state, and compare the observable result with an expectation derived independently from a contract, specification, or rule. A build result alone does not establish runtime behavior; trace the input-to-output path or test an integration end-to-end when the claim depends on it. For scripts and tools, use relevant real inputs and error cases when those claims matter.

A test is stronger when a realistic fault fails its assertion for the intended reason and a harmless implementation change leaves it passing. Test doubles should match the relevant production boundary, including relevant accepted or rejected inputs and returned values. For a no-effect claim, use a positive control that should cause the effect to demonstrate the observation path; assert the caller-visible error type when contractual.

## Rerunnable Checks

Use a [rerunnable check](build-the-lever.md) when practical. Keep observed output available for review and commit the check when the verification trail needs to remain auditable.

## Delegation: trust artifacts, not self-reports

When verifying delegated work, inspect the actual output artifact (such as a diff, file contents, or runtime result), not just the delegate's summary. A saved run can support a behavior claim when its revision, environment, inputs, and observed output match the claim; state that provenance in the claim. If evidence omits those details or does not match the claim, inspect the underlying run or gather evidence for the relevant revision, environment, inputs, and outcome before making the claim. Delegation alone does not require rerunning a sufficient saved run.

## Relationship to Other Principles

[principles/fix-root-causes](fix-root-causes.md) applies this evidence discipline during debugging.

See also [principles/foundational-thinking](foundational-thinking.md)

[Upstream principle-prove-it-works](https://github.com/cursor/plugins/blob/35a90942a7f02e1ebbc2443643179815f2147954/pstack/skills/principle-prove-it-works/SKILL.md)
[Upstream principle-test-behavior-not-implementation](https://github.com/cursor/plugins/blob/35a90942a7f02e1ebbc2443643179815f2147954/pstack/skills/principle-test-behavior-not-implementation/SKILL.md)
