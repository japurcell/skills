# Establish whether provider evidence can be joined reliably

## Decision

Inspect `skills/default/council/SKILL.md`, `evals/evals.json` and archived #44. First compare direct numeric ordering of enabled family versions with explicit pins on the existing dry-run cases. A wrong model choice alone is not a parsing failure. Check only authorized sanitized records already available in the project. Never read provider home logs, contact a provider for fixtures or use credits for council dispatch.

Require both a successful and an interleaved, denied or incomplete attempt for each supported provider, with independently known associations between launch, response, session, model call and settings. Record the actual field paths and stable keys. Compare direct queries and separate provider readers with one normalized result. Freeze the expected associations and direct query before scoring. Ship only for providers with those records and a reproducible incorrect attribution or omitted denial using the actual workflow with direct queries. A malformed query or unavailable source is not a demonstrated parsing error. Prose scenarios and invented schemas cannot establish a join. If none qualify, defer. Explicitly list unsupported providers.

## If supported

Before edits add matched and misleading success cases to `skills/default/council/evals/evals.json`. Put sanitized fixtures under `evals/fixtures/attempts/` and assertions in `evals/test_attempt_evidence.py`. Implement `python3 scripts/attempt_evidence.py --provider NAME --launch FILE --response FILE [--events FILE] [--catalog FILE]` in this owner. Accept only proven formats, strict JSON for single documents and strict JSON lines for events. Describe required combinations in help. No path discovery, network or raw response echo.

Emit JSON with correlation IDs, presence of a reply, denied action categories, requested and observed settings separately, provenance and gaps. Missing or conflicting metadata stays unknown. Never attribute a call by proximity or infer actual settings from launch arguments. Exit 1 for missing, ambiguous or conflicting evidence, 2 for malformed input or unsupported provider. Leave substance, approval, retries and downgrades to the agent. Update only the matching evidence paragraphs of the skill.

## Verification

**conditional** runs the new suite on shipment. Check an exact match, wrong conversation, swapped event order, duplicate keys, empty SUCCESS, denied read, conflicting effort and absent catalog. Inspect redacted output for leakage. Metadata alone cannot establish a substantive answer. A false correlation blocks shipping.
