# Defer provider attempt attribution parsing

Outcome: deferred

## Evidence

Base: d1d43d79fe9e7f203246086b6a6f08a6646d6455
Scenario: existing council dry-run cases 4, 5, and 6
Comparison: Offline numeric-versus-pin comparison against the task-base skill and the three frozen dry-run inputs. Case 4 selects enabled 6.2 for an unpinned seat and preserves explicit 6.1. Case 5 selects enabled 6.10 over 6.9, excludes disabled 6.11, tries 6.10 on native then runner, and permits 6.9 only after both fail. Case 6 retries pinned 6.2 across both routes and stays incomplete rather than downgrading.
Observation: The task-base skill already specifies numeric component order and pin handling. The offline check passed the expected selections and route constraints; it is a deterministic comparison of the supplied inputs, not evidence of live model choice or provider record parsing. Archived #44 independently records prior verification of default Sol 6.2 and pinned Sol 6.1. No actual sanitized launch, response, session, or model-call records are present in the searched project areas.
Reproduce: Read `skills/default/council/SKILL.md`, `skills/default/council/evals/evals.json` cases 4-6, and `brain/archive/todos.md` item 44. Run `python3 -B /private/tmp/council-59-evidence/numeric_pin_compare.py`; script SHA-256 `9570e3cd25d1d5f13a0f6aed6d2f05ae627322514e2a3b101bd7ad46641b8153`. Output: `/private/tmp/council-59-evidence/numeric-pin-comparison.json`, SHA-256 `b8362b6f27131bba040a79967ac8f2fda0ce144abc15ea0f44da403a8459b0cb`.
Failed condition: No provider qualifies for an evidence parser. The project-held search area was `skills/default/council/`, `brain/audits/`, `brain/archive/todos.md`, and the task-base council skill/evals; it contains guidance and synthetic prompt descriptions, but no provider-native successful attempt paired with an interleaved, denied, or incomplete attempt and independently known launch-to-response-to-session-to-call associations. OpenAI native Codex child, Antigravity, and GitHub Copilot are unsupported for parsing; no other provider is supported.
Reopen: For each proposed provider, add sanitized project-held native records for one successful and one interleaved, denied, or incomplete attempt, with independently known associations for launch, response, session, model call, and settings. Freeze the expected associations and direct queries before scoring. Compare those queries with a provider reader normalized to the same fields, then demonstrate a reproducible wrong attribution or omitted denial in the actual direct-query workflow. Only then add matched and misleading eval cases and implement parsing for that provider.

## Decision

Defer parsing and keep the council skill unchanged. Numeric selection and explicit-pin handling already have direct support in the current skill and dry-run cases. Provider attribution remains unproven because the required native records are absent. Prose scenarios or invented schemas cannot establish reliable joins. Other provider IDs remain unsupported until they meet the same evidence gate.

## Verification

The offline comparison passed selection checks for cases 4, 4-pin, 5, and 6 and emitted per-case results in the private external evidence root. No model or council dispatch, provider call, home-log inspection, code edit, or skill eval was performed. No skill bundle changed, so bundle validation and guidance review do not apply.
