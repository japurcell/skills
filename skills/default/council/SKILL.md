---
name: council
description: Run a model-diverse subagent council to investigate the same problem from multiple perspectives, compare findings, and produce a final recommendation. Use when the user asks for a council or wants independent judgments from multiple model families on a problem, decision, or proposal.
---

# Council

Brief read-only delegates identically: question, evidence (excerpt inaccessible sources), constraints, criteria. Withhold peer reports. Request cited conclusions and what would change them.

Use OpenAI Sol, Claude Opus and Gemini Neon at high effort or documented equivalent. Honor explicit IDs/versions. Otherwise select each family’s newest enabled version across authorized routes (numeric component order). For Sol and Opus, prefer native for that ID, then authorized CLIs, APIs or runners within parent permissions.

For Codex `spawn_agent`, set Sol’s `model`, `reasoning_effort="high"` and, when required, `fork_turns="none"`. Verify the answering child’s turn-context model and effort.

For Gemini Neon, try the Antigravity CLI first. Resolve the selected version with `agy models` and run from the checkout:

```sh
agy --mode plan --model "$model_id" --effort high --output-format json -p "$brief"
```

If Antigravity is unavailable, lacks the selected version at high, or returns a failed, empty or mismatched reply, retry the same brief and version at high through GitHub Copilot.

For a Copilot dispatch, check `gh copilot -- --help`. Discover IDs via interactive `/model` or `gh copilot -- --acp` (`initialize`, `session/new`, inspect `result.configOptions`). Run from the checkout:

```sh
gh copilot -- --model "$model_id" --reasoning-effort high --output-format json -p "$brief"
```

Verify `session.start.data.reasoningEffort`. Match `selectedModel` with the substantive `assistant.message` and successful `model.call_final_result` model. Elsewhere use equivalent metadata. Disclose unverified settings.

Dispatch concurrently where supported. Discard and retry only failed, empty or mismatched replies. Exhaust compatible routes for the selected ID before downgrading an unpinned seat. Explain any downgrade. If incomplete, name missing models and blockers and attribute partial findings.

Check decisive claims and test competing premises where possible. When complete, lead with answer and evidence. Preserve material dissent and uncertainty. Credit exact IDs and efforts. Be proportionate.
