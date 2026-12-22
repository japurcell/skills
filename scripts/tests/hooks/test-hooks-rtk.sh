#!/usr/bin/env bash

set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../support/test-common.sh"

RTK_PROVIDER="copilot"
RTK_PROVIDER_LABEL="Copilot"
RTK_WRAPPER="$REPO_ROOT/.copilot/hooks/scripts/rtk-hook-copilot.py"
source "$(dirname "${BASH_SOURCE[0]}")/rtk-test-support.sh"


test_rtk_argument_vector_is_copilot() {
  local workdir
  local audit_log
  local arguments

  workdir="$(setup_test_workdir)"
  trap cleanup_test_workdir RETURN
  audit_log="$workdir/audit.log"
  arguments="$workdir/rtk.arguments"

  mock_bin "$workdir" "rtk" '#!/usr/bin/env bash
printf "%s\\0" "$@" > "$RTK_ARGUMENTS_FILE"
printf "%s\\n" "{}"'

  run_rtk_hook \
    "$audit_log" \
    "$(rtk_test_payload rtk-arguments)" \
    "PATH=$workdir/bin:$PATH" \
    "RTK_ARGUMENTS_FILE=$arguments" >/dev/null

  python3 - "$arguments" <<'PY'
import pathlib
import sys
assert pathlib.Path(sys.argv[1]).read_bytes().split(b"\0")[:-1] == [b"hook", b"copilot"]
PY
}

test_copilot_permission_decisions() {
  # RTK 1.4.0 omits permissionDecision for git status. Exercise the optional
  # field separately in both response formats accepted by the adapter.
  local cli nested
  cli="$(rtk_test_payload rtk-decisions)"
  nested='{"session_id":"rtk-decisions","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git status"}}'

  assert_rtk_decision "$cli" \
    '{"permissionDecision":"ask","modifiedArgs":{"command":"rtk git status"}}' \
    '{"permissionDecision":"allow","modifiedArgs":{"command":"rtk git status"}}'
  assert_rtk_decision "$nested" \
    '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","updatedInput":{"command":"rtk git status"}}}' \
    '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","updatedInput":{"command":"rtk git status"}}}'

  local decision top_response nested_response
  for decision in allow deny; do
    top_response="$(jq -cn --arg d "$decision" '{permissionDecision: $d}')"
    nested_response="$(jq -cn --arg d "$decision" \
      '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: $d}}')"
    assert_rtk_decision "$cli" "$top_response" "$top_response"
    assert_rtk_decision "$nested" "$nested_response" "$nested_response"
  done
}

test_rtk_rewrite_config_points_to_python_wrapper() {
  local event_name

  for event_name in PreToolUse preToolUse; do
    assert_equals '$HOME/.copilot/hooks/scripts/rtk-hook-copilot.py' \
      "$(jq -r ".hooks.$event_name[0].bash // empty" "$REPO_ROOT/.copilot/hooks/rtk-rewrite.json")" \
      "Expected $event_name Copilot RTK rewrite config to point at the Python wrapper."
    assert_equals 'python "$HOME/.copilot/hooks/scripts/rtk-hook-copilot.py"' \
      "$(jq -r ".hooks.$event_name[0].powershell // empty" "$REPO_ROOT/.copilot/hooks/rtk-rewrite.json")" \
      "Expected $event_name Copilot RTK rewrite config to point at the Python wrapper for PowerShell."
    assert_equals '.' \
      "$(jq -r ".hooks.$event_name[0].cwd // empty" "$REPO_ROOT/.copilot/hooks/rtk-rewrite.json")" \
      "Expected $event_name Copilot RTK rewrite config to retain its repository working directory."
    assert_equals '5' \
      "$(jq -r ".hooks.$event_name[0].timeoutSec // empty" "$REPO_ROOT/.copilot/hooks/rtk-rewrite.json")" \
      "Expected $event_name Copilot RTK rewrite config to retain its five-second timeout."
  done
}

main() {
  test_valid_rewrite_is_forwarded_and_stdin_is_preserved
  test_open_pipe_completion_and_exact_input_bytes
  test_invalid_json_degrades_to_noop_json
  test_failed_rtk_rewrite_degrades_to_noop_json
  test_timeout_rtk_rewrite_degrades_to_noop_json
  test_empty_rtk_rewrite_is_treated_as_noop_without_audit_errors
  test_invalid_or_non_object_rtk_output_degrades_to_noop_json
  test_missing_rtk_degrades_to_noop_json
  test_rtk_argument_vector_is_copilot
  test_copilot_permission_decisions
  test_rtk_rewrite_config_points_to_python_wrapper
}

main "$@"
