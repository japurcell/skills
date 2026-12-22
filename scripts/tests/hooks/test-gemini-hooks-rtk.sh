#!/usr/bin/env bash

set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../support/test-common.sh"

RTK_PROVIDER="gemini"
RTK_PROVIDER_LABEL="Gemini"
RTK_WRAPPER="$REPO_ROOT/.gemini/hooks/scripts/rtk-hook-gemini.py"
source "$(dirname "${BASH_SOURCE[0]}")/rtk-test-support.sh"


test_rtk_argument_vector_is_gemini() {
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
assert pathlib.Path(sys.argv[1]).read_bytes().split(b"\0")[:-1] == [b"hook", b"gemini"]
PY
}

test_gemini_preserves_denial() {
  local denial='{"decision":"deny","reason":"Command blocked"}'
  assert_rtk_decision "$(rtk_test_payload rtk-deny)" "$denial" "$denial"
}

test_gemini_settings_register_rtk_rewrite_hook() {
  assert_equals 'python "$HOME/.gemini/hooks/scripts/rtk-hook-gemini.py"' \
    "$(jq -r '.hooks.BeforeTool[] | select(.matcher == "run_shell_command") | .hooks[0].command // empty' "$REPO_ROOT/.gemini/global-settings.json")" \
    "Expected .gemini/global-settings.json to register rtk-hook-gemini.py for run_shell_command rewrites."
  assert_equals '5000' \
    "$(jq -r '.hooks.BeforeTool[] | select(.matcher == "run_shell_command") | .hooks[0].timeout // empty' "$REPO_ROOT/.gemini/global-settings.json")" \
    "Expected the Gemini RTK registration to retain its five-second outer timeout."
  assert_equals '["run_shell_command"]' \
    "$(jq -c '.hooks.BeforeTool | map(.matcher)' "$REPO_ROOT/.gemini/global-settings.json")" \
    "Expected the Gemini RTK registration to target shell commands."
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
  test_rtk_argument_vector_is_gemini
  test_gemini_preserves_denial
  test_gemini_settings_register_rtk_rewrite_hook
}

main "$@"
