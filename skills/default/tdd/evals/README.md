# TDD skill evaluations

These scenarios measure when the skill is selected and whether a selected TDD cycle remains red-green. The assertions are reviewed against the saved Codex transcript and changed fixture, not only the final response.

The workflow and project mandate cases are policy questions. Supply the exact skill text and grade the assignment decision and its cited trigger.

## Reproducing the paired runs

1. For each implementation case, create two fresh Git roots outside the maintained skill bundle. Copy only the case's listed input files, an `AGENTS.md` catalog exposing only the TDD description under test, and the TDD runtime files into `.agents/skills/tdd/`. Keep `evals/`, rubrics, and other skills out of those roots. Ignore globally installed copies.
2. Snapshot the old skill before editing. Run the same case prompt in separate ephemeral Codex Luna sessions against the old snapshot and the updated skill, with the same sandbox and model. The skill body is available at `.agents/skills/tdd/SKILL.md` only if the model chooses it from the catalog description.
3. Save the final response and JSONL transcript outside each run root. Review whether the skill body was read, which files changed, and whether commands or direct assertions actually ran. Preserve the baseline failure before changing runtime instructions.

Use this command from the repository root after creating the isolated run root and result directory:

```sh
rtk proxy codex exec --ephemeral --ignore-user-config --model gpt-6-luna \
  --sandbox workspace-write -C "$run_root" --json \
  -o "$result_dir/final.md" < "$prompt_file" > "$result_dir/transcript.jsonl"
```

The explicit-request scenario checks a failing public-interface example before implementation and passing examples afterward. The complex coupon fixture includes a standard-library `unittest` discovery command in its README so both skill versions can demonstrate red-green if they choose TDD. The complex coupon scenario accepts either a reasoned TDD choice or a different validation plan that covers the stated behavior.
