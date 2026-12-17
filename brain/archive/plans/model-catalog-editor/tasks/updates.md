# updates - Discover changes without silently adopting them

## Goal and non-goals

Open the local board immediately. Refresh the three articles asynchronously on launch, manually and periodically while the editor is open. Preserve the last good snapshot and keep offline editing fully usable. This is a maintainer tool. Published callers never check the network. The Copilot SDK and a permanent background service are outside this delivery.

## Implementation notes

Use the [GitHub Docs article interface](https://docs.github.com/en/get-started/using-github-docs/github-docs-api). All three catalog articles returned Markdown during planning. Use `https://docs.github.com/api/article/body` with `pathname` set to the English path of each linked article. Treat the returned content as data. Limit outbound requests to these fixed HTTPS destinations, check redirects, enforce time and size limits and avoid sending local catalog content. Use Python's standard library. Cache last-good content and retrieval metadata per source outside Git. Use conditional requests where available. Deduplicate concurrent checks and allow a forced refresh that bypasses stale results.

| Source | Extract | Never infer from this source alone |
| --- | --- | --- |
| [Supported models](https://docs.github.com/en/copilot/reference/ai-models/supported-models) | Provider, name, status, supported surfaces, plans, administrative notes and dated retirement history | Runtime ID, allowed reasoning effort, user authorization |
| [Model comparison](https://docs.github.com/en/copilot/reference/ai-models/model-comparison) | Described strengths, potential successors and model cards | Mandatory membership, capability evidence or automatic promotion |
| [Models and pricing](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing) | USD units, context ranges, input, output and cache prices, effective dates and special modes | Continued availability or model identity from a price alone |

In `scripts/catalog_updates.py` implement the following functions. Wire them into the fixed endpoints in [the plan](../plan.md).

- `refresh(cache_dir: Path, now: datetime, force: bool) -> dict` returns per-source checked time, retrieval status, content hash, parsed facts or last-known-good facts with a stale flag. Coalesce refresh requests, bound retries and cancel timers on shutdown. Check on opening and hourly while active, with a manual control. Hourly is a tunable polling default. Offline mode never sends requests.
- `parse_article(source: str, markdown: str) -> dict` selects named sections and normalized column headings. Preserve units, dates and footnote qualifiers. Raise `ValueError` with the source and section for missing headings, ambiguous units, broken rows or unexpected table shape. Quarantine a suspicious bulk change or empty table and keep the good source. A successfully downloaded page is not necessarily a successful verification.
- `propose(base: dict, draft: dict, facts: dict, today: date) -> list[dict]` computes deterministic changes with stable fingerprints, old and proposed values, source URL, verification time, affected categories and confidence or conflict. Match verified IDs or unambiguous dated aliases. Flag unrecognized models, ambiguous names and conflicting manual edits. Preserve declined fingerprints until the relevant source fact changes. A check alone never advances a model's verified date in Git.

Use the prototype's toolbar indicator for checking, current, updates available, stale, offline and partial error. Click to open the review panel. Show old and new prices with percent changes where defined, effective dates, primary assignments at risk and source links. Expose accept, dismiss, revisit and refresh. Preselect unambiguous price changes only. Apply selected changes as one undoable edit. Compare against the latest draft again when accepting. Discard stale responses and retain conflicting values for review. Never save, reorder, grant permissions, retire or overwrite a manual field on discovery.

| Incoming fact | Proposed handling |
| --- | --- |
| New model or successor | Suggest placement and predecessor relationship. Verify exact ID and efforts, then add to Not assigned. Replacing the predecessor requires explicit selection. Preserve the predecessor as an eligible alternative where requested. |
| Price or promotion change | Show per-rate deltas, inclusive or exclusive expiry and the next effective rate. Use unknown when a promotion has expired without a replacement. |
| Retirement announced or confirmed | Warn with date, affected ranks and alternatives. Confirmed retirements propose removal and a minimal restoration record. Enforce saved cutoffs even offline. Mere disappearance flags investigation only. |
| New capability, access requirement or routing restriction | Show supporting evidence and require explicit review. Never weaken a policy by inference. |

Use per-model verification dates. Default warnings to 30 days since pricing verification and 30 days before retirement as an initial monthly maintenance window. Display the actual dates. Keep these display defaults separate from eligibility. An already-expired cutoff takes effect regardless of the warning window.

## Verification

For `updates` add short synthetic table fragments in `scripts/tests/tooling/catalog_sources/fixtures.json`. Check harmless heading or column movement, escaping, source changes, unknown currency, duplicate name, retired model with price, missing model, partial fetch, malformed table, promotion boundary, stale cache, offline startup, dismiss and reappearance, in-flight draft conflict, same-family successor, exact-only restrictions and undo. Include the prototype failure where an expired promotion left no applicable price. No outage or malformed source should empty a board or authorize an ID.

For `source-review` read each live article, compare at least one independently checked row per source including a conditional rate, and verify an offline reopen with cached and empty caches. Capture the toolbar, change list, staged comparison and untouched disk hash in a disposable checkout. Save to that fixture only after confirming. No live access in the aggregate suite.
