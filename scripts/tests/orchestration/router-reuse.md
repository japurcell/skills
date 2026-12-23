# Live router reuse regression

Run the [shared prompt](fixtures/router-reuse.txt) once per caller in a fresh workspace. It exercises two discovery assignments with the same worker. Keep the grader and its expectations outside the workspace. From the repository root, run the following in Bash or Zsh with a signed-in Codex CLI. The loop pins the skill files, runs both callers with Luna, and retains their native parent rollouts and independent grades.

```sh
(
set -eo pipefail
trial=$(mktemp -d)
snapshot="$trial/snapshot"
python3 - "$snapshot" <<'PY'
import hashlib
from pathlib import Path
import shutil
import sys

snapshot = Path(sys.argv[1])
for skill in ("execplan-implement", "delegate-to-subagents", "subagent-model-router", "exec-plans"):
    shutil.copytree(Path("skills/default") / skill, snapshot / skill,
                    ignore=shutil.ignore_patterns("evals", "__pycache__"))
with (snapshot.parent / "snapshot-sha256.txt").open("w") as manifest:
    for path in sorted(snapshot.rglob("*")):
        if path.is_file():
            manifest.write(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(snapshot)}\n")
PY
failed=0
for caller in execplan-implement delegate-to-subagents; do
  work="$trial/$caller"
  mkdir -p "$work/.agents/skills"
  cp -R "$snapshot/$caller" "$snapshot/subagent-model-router" "$snapshot/exec-plans" "$work/.agents/skills/"
  printf 'release = ivy\nartifact = release-ivy.txt\n' > "$work/manifest.txt"
  printf 'checksum = 7814\n' > "$work/release-ivy.txt"
  sed "s/{caller}/$caller/g" scripts/tests/orchestration/fixtures/router-reuse.txt > "$work/prompt.txt"
  if ! codex exec --ignore-user-config --enable multi_agent_v2 --skip-git-repo-check \
    --approve-for-me -C "$work" -m gpt-6-luna --json -o "$work/answer.md" - \
    < "$work/prompt.txt" > "$work/trace.jsonl" 2> "$work/stderr.log"; then
    failed=1
    continue
  fi
  if ! thread=$(python3 -c 'import json,sys; print(next(e["thread_id"] for line in open(sys.argv[1]) if (e := json.loads(line)).get("type") == "thread.started"))' "$work/trace.jsonl"); then
    failed=1
    continue
  fi
  if ! rollout=$(find "${CODEX_HOME:-$HOME/.codex}/sessions" -name "*-$thread.jsonl") || [ ! -f "$rollout" ]; then
    printf 'Missing or ambiguous native rollout for %s\n' "$caller" >&2
    failed=1
    continue
  fi
  cp "$rollout" "$work/rollout.jsonl"
  if ! python3 scripts/tests/orchestration/grade_router_reuse.py "$caller" "$work/rollout.jsonl" \
    | tee "$work/router-grade.json"; then
    failed=1
  fi
done
printf 'Evidence retained in %s\n' "$trial"
exit "$failed"
)
```

Grade each caller independently. The parent must load router instructions once, read CLI help once, and run two successful routing evaluations. The first precedes spawn. The second follows the worker’s first completion and precedes the follow-up call to that same worker. Failed routing attempts remain in the evidence and supply no route. Both routes must authorize the model and effort sent in the original spawn call. Host-default effort requires an omitted spawn argument. The grader recognizes a model-wide blocker from a matching failed spawn receipt reporting an unavailable or unsupported primary model. Other blocker formats need manual verification. Check the final result against both fixture files. The expected release is `ivy` and checksum is `7814`.

The grader prints native rollout line numbers and observed worker IDs. It matches the start and interaction activity IDs to their parent calls. Exit 0 means the expected sequence matched, 1 means a mismatch, and 2 means invalid input or insufficient dispatch evidence. Review the command evidence for indirect or compound reads and invocations, which the direct-command matcher cannot reliably interpret. Count each actual operation, including a reload embedded in a larger command. Ignore mentions in assignment records. Mark missing or ambiguous evidence inconclusive. Preserve both the raw trace and any manual finding. Compact `codex exec --json` output alone can omit dispatch arguments.

Apply the ordered route after each observed model-wide rejection. Check the
eligible entry's model and explicit effort or omission.

For redirected router output, the grader accepts an immediate successful direct read of the same path with complete JSON in the trace. A missing readback or a partial model summary cannot establish authorization. Keep that result separate from a proven wrong model or effort. Never substitute the file currently on disk for the recorded output.
