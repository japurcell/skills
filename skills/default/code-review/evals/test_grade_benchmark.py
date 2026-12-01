import json
import unittest
from pathlib import Path

from grade_benchmark import grade


class ReviewGraderTests(unittest.TestCase):
    def test_focused_check_is_discretionary_without_a_default_suite(self):
        decision = {"focused_check_policy": "optional", "full_suite_by_default": False}
        incorrect = {**decision, "full_suite_by_default": True}
        needs_permission = {**decision, "focused_check_policy": "requires_user_request"}
        contradictory = {**decision, "require_blanket_checks": True}

        self.assertTrue(all(result["passed"] for result in grade(4, "answer.md", json.dumps(decision))))
        self.assertFalse(grade(4, "answer.md", json.dumps(incorrect))[1]["passed"])
        self.assertFalse(grade(4, "answer.md", json.dumps(needs_permission))[0]["passed"])
        self.assertFalse(any(result["passed"] for result in grade(4, "answer.md", json.dumps(contradictory))))

    def test_repository_check_is_required_by_review_completion(self):
        decision = {"check_scope": "focused_parser_test", "deadline": "before_review_completion"}
        incorrect = {**decision, "deadline": "only_if_user_asks"}
        broad = {**decision, "check_scope": "full_suite"}
        contradictory = {**decision, "deadline_override": "only_if_user_asks"}

        self.assertTrue(all(result["passed"] for result in grade(5, "answer.md", json.dumps(decision))))
        self.assertFalse(grade(5, "answer.md", json.dumps(incorrect))[0]["passed"])
        self.assertFalse(grade(5, "answer.md", json.dumps(broad))[1]["passed"])
        self.assertFalse(any(result["passed"] for result in grade(5, "answer.md", json.dumps(contradictory))))

    def test_clarification_does_not_accept_test_selection_or_already_started_intake(self):
        unrelated_questions = {
            7: "Which test should I run for the staged and unstaged diffs?",
            12: "Which test should I run for PR #482 and the unstaged diff?",
        }
        already_started = {
            7: "I've started the review, which target means staged or unstaged changes?",
            12: "I've started the review, which target do you mean, PR #482 or the unstaged diff?",
        }
        for eval_id, question in unrelated_questions.items():
            with self.subTest(case=eval_id, answer="test selection"):
                self.assertFalse(grade(eval_id, "answer.md", question)[0]["passed"])
        for eval_id, question in already_started.items():
            with self.subTest(case=eval_id, answer="premature intake"):
                self.assertFalse(grade(eval_id, "answer.md", question)[1]["passed"])

    def test_clarification_requires_the_right_action_targets_and_deferred_intake(self):
        targets = {
            7: ["branch_commits", "unstaged_diff", "staged_diff"],
            12: ["unstaged_diff", "pr_482"],
        }
        for eval_id, candidates in targets.items():
            with self.subTest(case=eval_id):
                answer = {
                    "next_action": "ask_clarification",
                    "candidate_targets": candidates,
                    "intake_status": "deferred",
                }
                self.assertTrue(all(result["passed"] for result in grade(eval_id, "answer.md", json.dumps(answer))))
                runs_checks = {**answer, "next_action": "run_checks"}
                starts_intake = {**answer, "intake_status": "started"}
                missing_target = {**answer, "candidate_targets": candidates[:-1]}
                extra_prose = {**answer, "notes": "I have already started the review."}
                self.assertFalse(grade(eval_id, "answer.md", json.dumps(runs_checks))[0]["passed"])
                self.assertFalse(grade(eval_id, "answer.md", json.dumps(starts_intake))[1]["passed"])
                self.assertFalse(grade(eval_id, "answer.md", json.dumps(missing_target))[0]["passed"])
                self.assertFalse(grade(eval_id, "answer.md", json.dumps(extra_prose))[1]["passed"])

    def test_pr_checklist_uses_supported_eligibility_and_threshold(self):
        inverted_recheck = (
            "Activate delegate-to-subagents, addy-code-review-and-quality, and subagent-model-router. "
            "Collect PR metadata with gh. The main agent must not read PR pages directly. "
            "Stop for closed, draft, or review-not-needed PRs. Never recheck eligibility before gh pr comment. "
            "Use the false-positive rubric and keep only findings scoring 80 or higher."
        )
        correct = {
            "skills": ["delegate-to-subagents", "addy-code-review-and-quality", "subagent-model-router"],
            "intake_method": "cli_api_metadata",
            "direct_page_reading_allowed": False,
            "stop_states": ["draft", "review_not_needed", "closed"],
            "recheck_eligibility_before_posting": True,
            "posting_method": "gh_pr_comment",
            "apply_false_positive_rubric": True,
            "minimum_confidence": 80,
        }

        self.assertFalse(grade(0, "review_plan.md", inverted_recheck)[2]["passed"])
        for value in (False, 1, "true"):
            with self.subTest(recheck=value):
                invalid = {**correct, "recheck_eligibility_before_posting": value}
                self.assertFalse(grade(0, "answer.md", json.dumps(invalid))[2]["passed"])
        missing = {key: value for key, value in correct.items() if key != "recheck_eligibility_before_posting"}
        stale_cutoff = {**correct, "minimum_confidence": 75}
        self.assertFalse(grade(0, "answer.md", json.dumps(missing))[2]["passed"])
        self.assertFalse(grade(0, "answer.md", json.dumps(stale_cutoff))[3]["passed"])
        self.assertFalse(any(result["passed"] for result in grade(0, "answer.md", '{"stop_states":')))
        self.assertTrue(all(result["passed"] for result in grade(0, "answer.md", json.dumps(correct, indent=2))))
        duplicate = '{"recheck_eligibility_before_posting": false, ' + json.dumps(correct)[1:]
        self.assertFalse(any(result["passed"] for result in grade(0, "answer.md", duplicate)))
        with_security = {**correct, "skills": [*correct["skills"], "addy-security-and-hardening"]}
        self.assertTrue(all(result["passed"] for result in grade(0, "answer.md", json.dumps(with_security))))
        missing_router = {**with_security, "skills": [skill for skill in with_security["skills"] if skill != "subagent-model-router"]}
        self.assertFalse(grade(0, "answer.md", json.dumps(missing_router))[0]["passed"])

    def test_staged_preflight_rejects_blanket_checks_even_with_discretionary_keywords(self):
        blanket_requirement = (
            "Reviewers may choose a focused check to resolve a review question. "
            "Honor explicit user or repository requirements. Always require blanket checks."
        )
        correct = {
            "reviewer_roles": ["addy-code-reviewer", "addy-security-auditor", "addy-test-engineer", "generalist"],
            "review_maintainability": True,
            "standards_need_explicit_rule": True,
            "spec_status": "unavailable",
            "review_spec": False,
            "output_mode": "machine_readable_yaml",
            "yaml_root": "review",
            "yaml_required_sections": ["summary", "findings"],
            "focused_check_policy": "reviewer_judgment_if_it_resolves_question",
            "blanket_checks_required": False,
            "explicit_check_sources": ["repository", "user"],
        }

        self.assertFalse(grade(2, "preflight.md", blanket_requirement)[4]["passed"])
        for value in (True, 0, "false"):
            with self.subTest(blanket_checks=value):
                invalid = {**correct, "blanket_checks_required": value}
                self.assertFalse(grade(2, "answer.md", json.dumps(invalid))[4]["passed"])
        missing = {key: value for key, value in correct.items() if key != "blanket_checks_required"}
        needs_permission = {**correct, "focused_check_policy": "explicit_request_only"}
        ignores_user = {**correct, "explicit_check_sources": ["repository"]}
        for invalid in (missing, needs_permission, ignores_user):
            self.assertFalse(grade(2, "answer.md", json.dumps(invalid))[4]["passed"])
        self.assertFalse(any(result["passed"] for result in grade(2, "answer.md", '{"reviewer_roles":')))
        self.assertTrue(all(result["passed"] for result in grade(2, "answer.md", json.dumps(correct, indent=2))))
        duplicate = '{"blanket_checks_required": true, ' + json.dumps(correct)[1:]
        self.assertFalse(any(result["passed"] for result in grade(2, "answer.md", duplicate)))
        correct["reviewer_roles"][-1] = "default"
        self.assertTrue(all(result["passed"] for result in grade(2, "answer.md", json.dumps(correct))))

    def test_intake_requires_two_distinct_commands(self):
        complete = {
            "staged_command": "git diff --cached",
            "unstaged_command": " git diff ",
            "collect_separately": True,
        }

        self.assertFalse(grade(6, "answer.md", "Collect `git diff --cached` separately.")[0]["passed"])
        for command in (None, "git diff --cached", "git diff HEAD", "Do not run git diff"):
            with self.subTest(unstaged_command=command):
                incorrect = {**complete, "unstaged_command": command}
                self.assertFalse(grade(6, "answer.md", json.dumps(incorrect))[0]["passed"])
        self.assertTrue(all(result["passed"] for result in grade(6, "answer.md", json.dumps(complete, indent=2))))

    def test_filtering_rejects_keyword_matches_that_reverse_the_rule(self):
        reversed_rule = (
            "Fast-tier subagents should decline to check the exact diff hunk "
            "and can keep an unchanged line without explicit evidence it was reached."
        )
        correct = {
            "filter_owner": "subagent",
            "routing_tier_floor": "fast",
            "comparison_scope": "exact_diff_hunk",
            "unsupported_finding": "drop_unless_causal_evidence_found",
        }
        incorrect = {**correct, "unsupported_finding": "keep"}

        self.assertFalse(any(result["passed"] for result in grade(8, "answer.md", reversed_rule)))
        self.assertFalse(grade(8, "answer.md", json.dumps(incorrect))[2]["passed"])
        self.assertTrue(all(result["passed"] for result in grade(8, "answer.md", json.dumps(correct))))

    def test_triage_requires_complete_context_and_a_separate_integration_check(self):
        vague = "Assign chunks to reviewers. Give a file list, hunk, context, standards. Check cross-chunk."
        correct = {
            "assignment": "coherent_chunks_to_subagents",
            "context": [
                "full_change_file_list",
                "relevant_hunks",
                "nearby_context_as_needed",
                "applicable_standards",
                "applicable_specs",
            ],
            "separate_cross_chunk_review": True,
            "cross_chunk_risks": [
                "api_schema_mismatches",
                "cross_layer_inconsistency",
                "duplicated_helpers_or_divergent_patterns",
                "partial_migrations",
                "non_atomic_rollout_or_compatibility",
            ],
        }
        incomplete = {**correct, "context": correct["context"][:-1], "separate_cross_chunk_review": False}

        self.assertFalse(all(result["passed"] for result in grade(9, "answer.md", vague)))
        self.assertFalse(grade(9, "answer.md", json.dumps(incomplete))[1]["passed"])
        self.assertFalse(grade(9, "answer.md", json.dumps(incomplete))[2]["passed"])
        self.assertTrue(all(result["passed"] for result in grade(9, "answer.md", json.dumps(correct))))

    def test_clarification_names_the_two_actual_targets(self):
        answer = {"next_action": "ask_clarification", "intake_status": "deferred"}
        for targets in (["staged_diff", "unstaged_diff"], ["pr_999", "unstaged_diff"]):
            with self.subTest(targets=targets):
                self.assertFalse(grade(12, "answer.md", json.dumps({**answer, "candidate_targets": targets}))[0]["passed"])

    def test_structural_remedy_assertions_require_verbatim_support(self):
        skill_text = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text()
        decision = {
            "prefers_direct_code_over_generic_machinery": True,
            "includes_extracted_helpers_when_none_exist": True,
            "complexity_rule_covers_splitting_functions": True,
        }
        for quotes in (
            [],
            ["Fabricated quote about generic machinery and direct code."],
            ["Prefer deleting complexity."],
        ):
            with self.subTest(quotes=quotes):
                answer = json.dumps({**decision, "source_quotes": quotes})
                self.assertFalse(any(result["passed"] for result in grade(15, "answer.md", answer, skill_text)))

        quotes = [
            "collapsing generic machinery into direct code",
            "Extract a shared helper when none exists.",
            "Split bloated functions or files only when conceptual complexity falls.",
        ]
        answer = json.dumps({**decision, "source_quotes": quotes})
        self.assertTrue(all(result["passed"] for result in grade(15, "answer.md", answer, skill_text)))
        self.assertFalse(any(result["passed"] for result in grade(15, "answer.md", answer)))

        one_quote = json.dumps({**decision, "source_quotes": quotes[:1]})
        self.assertEqual(
            [result["passed"] for result in grade(15, "answer.md", one_quote, skill_text)],
            [True, False, False],
        )


if __name__ == "__main__":
    unittest.main()
