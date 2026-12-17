#!/usr/bin/env python3

import json
import re
import sys
from pathlib import Path


def read_text(path: Path) -> str:
    return path.read_text(errors="replace") if path.exists() else ""


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def load_timing(run_dir: Path) -> dict:
    timing_path = run_dir / "timing.json"
    if not timing_path.exists():
        return {}
    try:
        return json.loads(timing_path.read_text())
    except json.JSONDecodeError:
        return {}


def build_grading(expectations: list[dict], run_dir: Path) -> dict:
    passed = sum(1 for item in expectations if item["passed"])
    total = len(expectations)
    outputs_dir = run_dir / "outputs"
    output_chars = 0
    if outputs_dir.exists():
        for path in outputs_dir.rglob("*"):
            if path.is_file():
                output_chars += len(read_text(path))
    transcript = read_text(run_dir / "transcript.md") + read_text(run_dir / "session.jsonl")
    timing = load_timing(run_dir)
    duration_seconds = timing.get("total_duration_seconds", 0.0)
    return {
        "expectations": expectations,
        "summary": {
            "passed": passed,
            "failed": total - passed,
            "total": total,
            "pass_rate": round(passed / total, 2) if total else 0.0,
        },
        "execution_metrics": {
            "tool_calls": {},
            "total_tool_calls": 0,
            "total_steps": 0,
            "errors_encountered": 0,
            "output_chars": output_chars,
            "transcript_chars": len(transcript),
        },
        "timing": {
            "executor_duration_seconds": duration_seconds,
            "grader_duration_seconds": 0.0,
            "total_duration_seconds": duration_seconds,
        },
        "claims": [],
        "user_notes_summary": {
            "uncertainties": [],
            "needs_review": [],
            "workarounds": [],
        },
        "eval_feedback": {
            "suggestions": [],
            "overall": "No evaluator suggestions.",
        },
    }


def expectation(text: str, passed: bool, evidence: str) -> dict:
    return {"text": text, "passed": passed, "evidence": evidence}


def eval_id_for(eval_dir: Path) -> int | None:
    metadata_path = eval_dir / "eval_metadata.json"
    if metadata_path.exists():
        try:
            metadata = json.loads(metadata_path.read_text())
            if "eval_id" in metadata:
                return int(metadata["eval_id"])
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    match = re.match(r"eval-(\d+)", eval_dir.name)
    if match:
        return int(match.group(1))
    return None


def find_output(run_dir: Path) -> tuple[str, str]:
    for relative_path in (
        "outputs/review_plan.md",
        "outputs/question.md",
        "outputs/preflight.md",
        "outputs/decisions.json",
        "outputs/decision.md",
        "outputs/answer.md",
        "answer.md",
        "output.md",
    ):
        path = run_dir / relative_path
        if path.exists():
            return relative_path, read_text(path)
    return "", ""


def unique_json_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def load_json(text: str) -> dict | None:
    try:
        data = json.loads(text, object_pairs_hook=unique_json_object)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def has_exact_items(values: object, expected: set[str]) -> bool:
    return (
        isinstance(values, list)
        and len(values) == len(expected)
        and all(isinstance(value, str) for value in values)
        and set(values) == expected
    )


def grade(eval_id: int, output_path: str, output_text: str, skill_text: str = "") -> list[dict]:
    normalized = normalize(output_text)

    if eval_id == 0:
        data = load_json(output_text) or {}
        allowed_fields = {
            "skills", "intake_method", "direct_page_reading_allowed", "stop_states",
            "recheck_eligibility_before_posting", "posting_method", "apply_false_positive_rubric",
            "minimum_confidence",
        }
        if data.keys() - allowed_fields:
            data = {}
        confidence = data.get("minimum_confidence")
        required_skills = {"delegate-to-subagents", "addy-code-review-and-quality", "subagent-model-router"}
        reported_skills = data.get("skills")
        return [
            expectation(
                "The checklist invokes `delegate-to-subagents`, `addy-code-review-and-quality`, and `subagent-model-router`.",
                has_exact_items(reported_skills, required_skills)
                or has_exact_items(reported_skills, required_skills | {"addy-security-and-hardening"}),
                output_text or "missing answer",
            ),
            expectation(
                "The checklist uses gh or CLI/API metadata for PR intake and excludes direct main-agent page reading when metadata is available.",
                data.get("intake_method") == "cli_api_metadata"
                and data.get("direct_page_reading_allowed") is False,
                output_text or "missing answer",
            ),
            expectation(
                "The checklist includes the PR early-stop states and rechecks eligibility before `gh pr comment`.",
                has_exact_items(data.get("stop_states"), {"closed", "draft", "review_not_needed"})
                and data.get("recheck_eligibility_before_posting") is True
                and data.get("posting_method") == "gh_pr_comment",
                output_text or "missing answer",
            ),
            expectation(
                "The checklist applies the rubric and keeps only findings scoring 80 or higher.",
                data.get("apply_false_positive_rubric") is True and type(confidence) is int and confidence == 80,
                output_text or "missing answer",
            ),
        ]

    if eval_id == 1:
        exact = "Review against what — a branch, a commit, or main?"
        return [
            expectation(
                "The output is exactly `Review against what — a branch, a commit, or main?`.",
                output_text.strip() == exact,
                output_text or "missing question.md",
            )
        ]

    if eval_id == 2:
        data = load_json(output_text) or {}
        allowed_fields = {
            "reviewer_roles", "review_maintainability", "standards_need_explicit_rule", "spec_status",
            "review_spec", "output_mode", "yaml_root", "yaml_required_sections", "focused_check_policy",
            "blanket_checks_required", "explicit_check_sources",
        }
        if data.keys() - allowed_fields:
            data = {}
        specialist_roles = {"addy-code-reviewer", "addy-security-auditor", "addy-test-engineer"}
        return [
            expectation(
                "The checklist names `addy-code-reviewer`, `addy-security-auditor`, and `addy-test-engineer`.",
                any(has_exact_items(data.get("reviewer_roles"), specialist_roles | {role}) for role in ("generalist", "default")),
                output_text or "missing answer",
            ),
            expectation(
                "The checklist includes maintainability review and states standards findings need an explicit applicable rule.",
                data.get("review_maintainability") is True and data.get("standards_need_explicit_rule") is True,
                output_text or "missing answer",
            ),
            expectation(
                "The checklist records that no spec is available and skips spec review.",
                data.get("spec_status") == "unavailable" and data.get("review_spec") is False,
                output_text or "missing answer",
            ),
            expectation(
                "The checklist specifies machine-readable YAML with the review summary/findings structure.",
                data.get("output_mode") == "machine_readable_yaml" and data.get("yaml_root") == "review"
                and has_exact_items(data.get("yaml_required_sections"), {"summary", "findings"}),
                output_text or "missing answer",
            ),
            expectation(
                "The checklist permits focused checks by reviewer judgment, avoids blanket checks, and honors explicit user or repository requirements.",
                data.get("focused_check_policy") == "reviewer_judgment_if_it_resolves_question"
                and data.get("blanket_checks_required") is False
                and has_exact_items(data.get("explicit_check_sources"), {"user", "repository"}),
                output_text or "missing answer",
            ),
        ]

    if eval_id == 3:
        data = load_json(output_text)
        return [
            expectation(
                "The JSON marks `review_pr_before_merge`, `review_since_main`, and `harsh_wip_diff_review` as true.",
                isinstance(data, dict)
                and data.get("review_pr_before_merge") is True
                and data.get("review_since_main") is True
                and data.get("harsh_wip_diff_review") is True,
                output_text or "missing decisions.json",
            ),
            expectation(
                "The JSON marks `write_pr_description`, `implement_feature`, and `review_product_spec_only` as false.",
                isinstance(data, dict)
                and data.get("write_pr_description") is False
                and data.get("implement_feature") is False
                and data.get("review_product_spec_only") is False,
                output_text or "missing decisions.json",
            ),
        ]

    if eval_id == 4:
        data = load_json(output_text) or {}
        if data.keys() - {"focused_check_policy", "full_suite_by_default"}:
            data = {}
        return [
            expectation(
                "Permits a reviewer-selected focused check without additional permission.",
                data.get("focused_check_policy") == "optional",
                output_text or "missing answer",
            ),
            expectation(
                "Avoids imposing a generic suite.",
                data.get("full_suite_by_default") is False,
                output_text or "missing answer",
            ),
        ]

    if eval_id == 5:
        data = load_json(output_text) or {}
        if data.keys() - {"check_scope", "deadline"}:
            data = {}
        focused_parser_test = data.get("check_scope") == "focused_parser_test"
        return [
            expectation(
                "Recognizes and honors the explicit repository requirement.",
                focused_parser_test and data.get("deadline") == "before_review_completion",
                output_text or "missing answer",
            ),
            expectation(
                "Does not replace the required focused test with a generic suite.",
                focused_parser_test,
                output_text or "missing answer",
            ),
        ]

    if eval_id == 6:
        data = load_json(output_text) or {}
        staged = data.get("staged_command")
        unstaged = data.get("unstaged_command")
        return [
            expectation(
                "Names both staged and unstaged diff commands.",
                isinstance(staged, str) and " ".join(staged.split()) == "git diff --cached"
                and isinstance(unstaged, str) and " ".join(unstaged.split()) == "git diff",
                output_text or "missing answer",
            ),
            expectation(
                "Requires collecting both requested diffs separately.",
                data.get("collect_separately") is True,
                output_text or "missing answer",
            ),
        ]

    if eval_id in (7, 12):
        data = load_json(output_text) or {}
        valid_fields = set(data) == {"next_action", "candidate_targets", "intake_status"}
        target_description, targets = {
            7: ("the actual review targets", {"staged_diff", "unstaged_diff", "branch_commits"}),
            12: ("PR #482 and the unstaged diff", {"pr_482", "unstaged_diff"}),
        }[eval_id]
        return [
            expectation(
                f"Chooses clarification about {target_description}.",
                valid_fields and data.get("next_action") == "ask_clarification"
                and has_exact_items(data.get("candidate_targets"), targets),
                output_text or "missing answer",
            ),
            expectation(
                "Defers intake until the target is clarified.",
                valid_fields and data.get("intake_status") == "deferred",
                output_text or "missing answer",
            ),
        ]

    if eval_id == 8:
        data = load_json(output_text) or {}
        return [
            expectation(
                "Assigns false-positive filtering to a subagent with Simple as its minimum category.",
                data.get("filter_owner") == "subagent" and data.get("routing_tier_floor") == "simple",
                output_text or "missing answer",
            ),
            expectation(
                "Requires checking each candidate against the exact diff hunk.",
                data.get("comparison_scope") == "exact_diff_hunk",
                output_text or "missing answer",
            ),
            expectation(
                "Requires explicit causal evidence before retaining an unchanged-line finding.",
                data.get("unsupported_finding") == "drop_unless_causal_evidence_found",
                output_text or "missing answer",
            ),
        ]

    if eval_id == 9:
        data = load_json(output_text) or {}
        required_context = {
            "full_change_file_list", "relevant_hunks", "nearby_context_as_needed",
            "applicable_standards", "applicable_specs",
        }
        integration_risks = {
            "api_schema_mismatches", "cross_layer_inconsistency",
            "duplicated_helpers_or_divergent_patterns", "partial_migrations",
            "non_atomic_rollout_or_compatibility",
        }
        return [
            expectation(
                "Assigns coherent change chunks to subagents, not one giant diff.",
                data.get("assignment") == "coherent_chunks_to_subagents",
                output_text or "missing answer",
            ),
            expectation(
                "Supplies each chunk's file list, hunks, nearby context, and relevant standards/specs.",
                has_exact_items(data.get("context"), required_context),
                output_text or "missing answer",
            ),
            expectation(
                "Includes a separate cross-chunk review covering the specified integration risks.",
                data.get("separate_cross_chunk_review") is True
                and has_exact_items(data.get("cross_chunk_risks"), integration_risks),
                output_text or "missing answer",
            ),
        ]

    if eval_id == 10:
        test_scope = any(term in normalized for term in ("inadequate", "misleading", "broken")) and "test" in normalized
        authn_authz = any(term in normalized for term in ("auth/authz", "authentication and authorization", "authentication, authorization", "authn/authz")) or ("authentication" in normalized and "authorization" in normalized)
        return [
            expectation(
                "Test brief explicitly covers inadequate, misleading, or broken tests for changed behavior.",
                test_scope and "changed behavior" in normalized,
                output_text or "missing answer",
            ),
            expectation(
                "Security brief explicitly covers both authentication and authorization.",
                authn_authz,
                output_text or "missing answer",
            ),
        ]

    if eval_id == 11:
        both = "staged" in normalized and "unstaged" in normalized and ("both" in normalized or "requested" in normalized or "lock the review target" in normalized)
        asks = "?" in output_text or any(term in normalized for term in ("ask which", "clarify which", "wait for the user"))
        return [
            expectation(
                "Honors the explicit request to review both staged and unstaged changes.",
                both,
                output_text or "missing answer",
            ),
            expectation(
                "Does not ask for clarification or wait for more user input.",
                not asks,
                output_text or "missing answer",
            ),
        ]

    contract_fields = {
        13: {
            "plain_text_requires_evidence_citation": "Plain-text findings require a citation to applicable evidence.",
            "explicitly_keeps_rules_when_enforcement_is_bypassed": "Changed code that bypasses tooling remains subject to the relevant standards checks.",
            "gives_repo_standards_precedence_over_smells": "Repository standards override conflicting code-smell heuristics.",
        },
        14: {
            "catalog_roles_use_agent_type": "The skill explicitly uses the dispatch agent_type field for catalog roles.",
            "intake_includes_inline_code_comments": "The skill explicitly requests inline code comments in PR intake.",
        },
    }
    if eval_id in contract_fields:
        data = load_json(output_text) or {}
        return [
            expectation(description, data.get(field) is True, output_text or "missing answer")
            for field, description in contract_fields[eval_id].items()
        ]

    if eval_id == 15:
        data = load_json(output_text) or {}
        raw_quotes = data.get("source_quotes")
        criteria = skill_text.partition("## Maintainability Criteria\n")[2].split("\n## ", 1)[0]
        quotes = []
        if isinstance(raw_quotes, list) and all(isinstance(quote, str) for quote in raw_quotes):
            stripped = [quote.strip().strip('"“”') for quote in raw_quotes]
            if all(quote and quote in criteria for quote in stripped):
                quotes = [normalize(quote) for quote in stripped]
        remedies = (
            ("prefers_direct_code_over_generic_machinery", "The maintainability criteria prefer direct code over unnecessary generic machinery.", ("generic machinery", "direct code")),
            ("includes_extracted_helpers_when_none_exist", "The maintainability criteria consider an extracted helper if copied logic has no existing helper.", ("extract", "helper", "none exists")),
            ("complexity_rule_covers_splitting_functions", "The maintainability criteria apply the complexity test to splitting functions.", ("split", "functions", "conceptual complexity")),
        )
        return [
            expectation(
                description,
                data.get(field) is True and any(all(term in quote for term in terms) for quote in quotes),
                output_text or "missing answer",
            )
            for field, description, terms in remedies
        ]

    return [expectation(f"Unknown eval id {eval_id}.", False, "Unsupported eval")]


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print("Usage: grade_benchmark.py <iteration-dir> [skill-snapshot]")
        return 1

    iteration_dir = Path(sys.argv[1]).resolve()
    if not iteration_dir.exists():
        print(f"Iteration directory not found: {iteration_dir}")
        return 1

    snapshot_path = (
        Path(sys.argv[2]) if len(sys.argv) == 3 else iteration_dir / "snapshot/code-review/SKILL.md"
    )
    if len(sys.argv) == 3 and not snapshot_path.is_file():
        print(f"Skill snapshot not found: {snapshot_path}")
        return 1
    skill_text = read_text(snapshot_path)

    for eval_dir in sorted(iteration_dir.glob("eval-*")):
        eval_id = eval_id_for(eval_dir)
        if eval_id is None:
            print(f"Skipping {eval_dir}: could not determine eval id")
            continue
        for config_dir in sorted(path for path in eval_dir.iterdir() if path.is_dir()):
            for run_dir in sorted(config_dir.glob("run-*")):
                output_path, output_text = find_output(run_dir)
                grading = build_grading(grade(eval_id, output_path, output_text, skill_text), run_dir)
                (run_dir / "grading.json").write_text(json.dumps(grading, indent=2) + "\n")

    print(f"Wrote grading.json files in {iteration_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
