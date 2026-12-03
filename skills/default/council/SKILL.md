---
name: council
description: Run a model-diverse subagent council to investigate the same problem from multiple perspectives, compare findings, and produce a final recommendation. Use when the user asks for a council or wants independent judgments from multiple model families on a problem, decision, or proposal.
---

# Council

Brief read-only delegates identically: question, evidence, constraints, criteria. Withhold peer reports. Request cited conclusions and what would change them. Use authorized equivalent excerpts for inaccessible evidence. Disclose any remaining evidence asymmetry.

Default to OpenAI Sol, Claude Opus and Gemini Neon at high effort or documented equivalent. Honor requested replacement seats, exact versions, effort and route limits. Select each unpinned family's newest enabled version across authorized routes (numeric component order). For Sol and Opus, prefer native for that ID, then authorized CLIs, APIs or runners within parent permissions.

For Codex `spawn_agent`, set Sol’s `model`, `reasoning_effort="high"` and, when required, `fork_turns="none"`. Verify the answering child’s turn-context model and effort.

For Neon, try Antigravity first, then Copilot if Antigravity fails and Copilot is authorized. Antigravity can fill other selected seats when authorized. Select one exact enabled ID from `agy models`, confirm the selected effort is supported, and set `model_id` to that ID alone. Run in plan mode from the checkout. If the user-global skills directory exists and its reads are authorized, grant them at launch for autonomous skill selection, even when the brief names no skill. This example uses high effort:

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

Omit `--settings` if the directory is absent or out of scope. Keep persistent settings untouched. Check the JSON for substantive text and `denied_actions` affecting required evidence. Verify the selected model and effort from session evidence. A successful status alone is insufficient. On failure, retry with equivalent evidence and the same seat settings within authorized routes.

For a Copilot dispatch, check `gh copilot -- --help`. Discover IDs via interactive `/model` or `gh copilot -- --acp` (`initialize`, `session/new`, inspect `result.configOptions`). Run from the checkout:

```sh
gh copilot -- --model "$model_id" --reasoning-effort high --output-format json -p "$brief"
```

Verify `session.start.data.reasoningEffort`. Match `selectedModel` with the substantive `assistant.message` and successful `model.call_final_result` model. Elsewhere use equivalent metadata. Disclose unverified settings.

Dispatch concurrently where supported. Discard and retry only failed, empty or mismatched replies. Exhaust compatible routes for the selected ID before downgrading an unpinned seat. Explain any downgrade. If incomplete, name missing models and blockers and attribute partial findings.

Check decisive claims and test competing premises where possible. When complete, lead with answer and evidence. Preserve material dissent and uncertainty. Credit exact IDs and efforts. Be proportionate.
