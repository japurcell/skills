# `extract-skill-cli` Evaluations

## Behavioral Eval Suite (`evals.json`)

`evals.json` contains 4 scenarios verified on Codex (`gpt-6-luna`) comparing `without_skill` against `extract-skill-cli`:

1. `esc-01-negative-pure-judgment` (negative control): confirms a pure-judgment skill is left as prose with no CLI created.
2. `esc-02-extract-validator-cli`: extracts a self-contained executable Python CLI under `scripts/` with `--help` documenting exit codes `0`/`1`/`2`, unit tests under `evals/test_*.py` (none leaked into `scripts/`), and shrinks `SKILL.md` to pure judgment.
3. `esc-03-mode-gated-stateless-cli`: extracts a stateless CLI that structurally enforces `--mode read-only` (exit `2` on mutation) with passing unit tests under `evals/test_*.py` and a shrunk `SKILL.md`.
4. `esc-04-extract-calculation-scoring-cli`: extracts a pure calculation/decision-table CLI (incident severity scoring and SLA lookup, non-validation/non-Git) with passing unit tests under `evals/test_*.py` and a shrunk `SKILL.md`.
