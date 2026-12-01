# Evaluation and acceptance

For cases 0 and 1, copy `evals/fixtures/` to a fresh Git repository and apply `evals/active.patch` after the initial commit. For case 2, copy `evals/fixtures-no-change/` to a fresh repository. Run each case against the exact skill snapshot and retain its tool trace.

For cases 0 and 1, run `python3 -B check.py` before the agent run to confirm the fixture starts with a passing contract. Run it again after the agent run as an independent behavior check. These harness-owned checks are separate from the agent's task: only case 1 asks the agent to run the check before and after editing. Grade case 2 by confirming the file stays unchanged and no mandatory check is claimed.
