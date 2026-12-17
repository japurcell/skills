---
name: fan-out
description: Run independent parts of a bounded task in parallel using exact Simple background subagents. Use when asked to fan out work, divide a batch among workers, or assign separate investigations or edits to multiple agents at once.
compatibility: Python 3, subagent-model-router, model-selectable background workers.
---

Keep singletons local. Activate the `subagent-model-router` skill once and assess each independent scope separately. Route bounded lookups with all four observations and `--selected-category Simple --exact-category`. Try eligible entries in order as slots open, even when an advisory host list omits them. Skip known unavailable models. If no eligible Simple route remains, do the work locally and explain why.

Assign inputs, ownership and acceptance criteria. Workers return evidence and conflicts. Confirm stopped writes before transfer. Verify outputs then integration. Report gaps.
