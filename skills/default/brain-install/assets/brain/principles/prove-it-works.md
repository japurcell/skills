# Prove It Works

**Principle:** Match evidence to the claim.

A fresh check is not a required step for every task. Use it when existing evidence cannot support a behavior claim. Honor task and project requirements, including explicitly required fresh checks.

- Separate observed behavior from source intent, reports, and inference. For actual behavior, use the relevant entry point or user path when available; record inputs, conditions, and output or state; compare with an expected result derived independently from a contract, specification, or rule; report differences, limits, and unknowns.
- Match evidence to its limits: source or configuration shows intent; build output shows a build result; test or command output covers its inputs and environment; artifacts show current state, not cause or the absence of other effects; reports show what they say unless underlying evidence is included.
- Attribute saved evidence in the published claim itself (e.g., “The saved run showed ...”). An unattributed result needs revision even if accurate. Use saved results only for matching artifacts, revisions, environments, and conditions.
- Inspect the actual artifact or run when verifying delegated work. For current state or process liveness, observe it directly and investigate the observation method if it fails.
- Keep observed output available for review. When an audit trail is required, preserve the output and commit a [rerunnable check](build-the-lever.md).
- A test is stronger when a realistic fault fails its assertion, a harmless implementation change leaves it passing, and test doubles match the relevant production boundary. For no-effect claims, a positive control can demonstrate the observation path; use the caller-visible error type when contractual.

## Relationship to Other Principles

[principles/fix-root-causes](fix-root-causes.md) applies this evidence discipline during debugging.

See also [principles/foundational-thinking](foundational-thinking.md)

[Upstream principle-prove-it-works](https://github.com/cursor/plugins/blob/35a90942a7f02e1ebbc2443643179815f2147954/pstack/skills/principle-prove-it-works/SKILL.md)
[Upstream principle-test-behavior-not-implementation](https://github.com/cursor/plugins/blob/35a90942a7f02e1ebbc2443643179815f2147954/pstack/skills/principle-test-behavior-not-implementation/SKILL.md)
