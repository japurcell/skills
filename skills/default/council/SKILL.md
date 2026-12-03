---
name: council
description: Run a model-diverse subagent council to investigate the same problem from multiple perspectives, compare findings, and produce a final recommendation. Use when the user asks for a council or wants independent judgments from multiple model families on a problem, decision, or proposal.
---

# Council

Brief read-only delegates with the same question, decision-relevant evidence, constraints, and criteria. Withhold peer reports. Ask each for a cited conclusion and what would change it. Check what each route can read and what the user has authorized sending to that service. When required reads are unavailable or uncertain, start with equivalent authorized excerpts labeled by path and line. Tell the delegate to answer directly from the excerpts without tools, questions, or a plan artifact. Disclose any remaining evidence asymmetry.

Default to OpenAI Sol, Claude Opus and Gemini Neon at high effort or documented equivalent. Honor requested replacement seats, exact versions, effort and route limits. Select each unpinned family's newest enabled version across authorized routes (numeric component order). For Sol and Opus, prefer native for that ID, then authorized CLIs, APIs or runners within parent permissions.

For Codex `spawn_agent`, set Sol’s `model`, `reasoning_effort="high"` and, when required, `fork_turns="none"`. Use parent-visible turn or session metadata to verify the answering child’s model and effort. If only spawn arguments are available, credit the response with the requested settings and disclose that the actual settings are unverified.

For Neon, try Antigravity first, then authorized Copilot if the Antigravity route still fails after correcting any recoverable launch or evidence issue. Antigravity can fill other selected seats when authorized. Select one exact enabled ID from `agy models`, confirm the selected effort is supported, and set `model_id` to that ID alone.

Whenever an Antigravity failure would send any seat to Copilot, ask the user directly for fresh approval. For example, “Antigravity could not complete the Neon seat after a retry. May I use Copilot for the same model at high effort?” Wait for an affirmative reply covering the seat before making any Copilot call for the fallback, even if Copilot is generally authorized. A single request may cover multiple failed seats. Continue independent work while approval is pending. If approval is missing or declined, report the affected seats as unfilled unless another permitted route succeeds. Honor explicit route exclusions.

Run Antigravity in plan mode from the checkout. If the parent sandbox blocks the CLI's local listener or log directory, use the parent tool's normal approval path for only the needed catalog or dispatch command. Keep plan mode and its permission checks enabled. A directory read rule does not grant shell commands in headless plan mode. When using native file reads, say so in the brief and direct the delegate to use those tools. When using excerpts, use the evidence-only brief above.

If the user-global skills directory exists and its reads are authorized, grant them at launch for autonomous skill selection, even when the brief names no skill. This example uses high effort:

```sh
settings=$(python3 - <<'PY'
import json
from pathlib import Path

path = (Path.home() / ".agents" / "skills").resolve(strict=True)
if not path.is_dir():
    raise SystemExit(f"Not a directory: {path}")
print(json.dumps({"permissions": {"allow": [f"read_file({path})"]}}))
PY
) &&
agy --mode plan --model "$model_id" --effort high --settings "$settings" --output-format json -p "$brief"
```

Omit `--settings` if the directory is absent or out of scope. Keep persistent settings untouched. Retain each attempt's stdout, stderr, and session ID separately. Check the JSON for substantive findings and inspect `denied_actions` for required evidence gaps. An empty response or an announcement of intended work counts as a failed attempt even with `SUCCESS`. For a denied required read or command, retry the same model and effort on Antigravity with the approved evidence-only brief before falling back. Leave successful and in-flight seats alone.

If Antigravity's result JSON omits model or effort, find its `conversation_id` in the CLI logs (typically `~/.gemini/antigravity-cli/log/`) or the saved conversation's generation metadata. Verify the resolved model and effort for that conversation. An exact effort-suffixed ID is evidence of effort when the enabled catalog confirms the suffix. Disclose any setting you could verify only at launch.

For a Copilot dispatch, check `gh copilot -- --help`. Discover IDs via interactive `/model` or `gh copilot -- --acp` (`initialize`, `session/new`, inspect `result.configOptions`). Run from the checkout:

```sh
gh copilot -- --model "$model_id" --reasoning-effort high --output-format json -p "$brief"
```

Verify `session.start.data.reasoningEffort`. Match `selectedModel` with the substantive `assistant.message` and successful `model.call_final_result` model. Elsewhere use equivalent metadata. Disclose unverified settings.

Dispatch concurrently where supported. Discard and retry only failed, empty or mismatched replies. Exhaust compatible routes for the selected ID before downgrading an unpinned seat. Explain any downgrade. If incomplete, name missing models and blockers and attribute partial findings.

Check decisive claims and test competing premises where possible. When complete, lead with answer and evidence. Preserve material dissent and uncertainty. Credit exact IDs and efforts. Be proportionate.
