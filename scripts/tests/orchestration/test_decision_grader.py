"""Exercise the evidence boundary using archived failure patterns."""
import json
from pathlib import Path
import tempfile
import unittest

from decision_grader import compare, grade, prompt, replay, source_matches, spans, walkthroughs


class DecisionTests(unittest.TestCase):
    def test_walkthrough_rubrics_follow_the_exact_prompt(self):
        cases = walkthroughs("> First?\n\n- A\n- B\n\n## Next\n\n> Second?\n\n- C")
        self.assertEqual(cases, {"First?": ["A", "B"], "Second?": ["C"]})
        for malformed in ("", "> Missing?\n> Another?\n- B", "> Missing?",
                          "> Same?\n- A\n> Same?\n- B", "> First?\n- A\n- A"):
            with self.assertRaises(ValueError):
                walkthroughs(malformed)

    def test_replay_binds_the_published_rubric_before_grading(self):
        cases = walkthroughs("> First?\n- A\n- B\n> Second?\n- C")
        row = dict(id="a", request="First?", answer="A only.")
        with tempfile.TemporaryDirectory() as tmp:
            result = replay([row], lambda _: "[1,0]", Path(tmp), published=cases)
            self.assertEqual(result["a"]["scores"], [1, 0])
            self.assertEqual(result["a"]["rubric"], ["A", "B"])
            for bad in (dict(row, request="Changed?"), dict(row, criteria=["A and B"])):
                with self.assertRaises(ValueError):
                    replay([bad], self.fail, Path(tmp), published=cases)

    def test_source_cannot_supply_answer_evidence(self):
        answer = "Verify the receipt. Cancel enforcement."
        rules = ["Check completion without blocking", "Cancel enforcement"]
        source = "Before requesting status check the worker without blocking."
        self.assertEqual(source_matches(answer, source), [])
        self.assertNotIn(source, prompt("What happens at expiry?", rules, answer))
        result = grade("[0,2]", rules, answer)
        self.assertEqual(result["scores"], [0, 1])
        self.assertEqual(result["evidence"], ["", "Cancel enforcement."])

    def test_invalid_grade_never_becomes_a_score(self):
        for raw in ('[]', '[1,0]', '[-1]', '[2]', '[true]', '[1.0]', '["quote"]', '{}', 'invalid'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                grade(raw, ["One criterion"], "Only span")

    def test_disagreements_and_missing_answers(self):
        a = grade('[1,0]', ['a','b'], "Yes")
        b = grade('[1,1]', ['a','b'], "Yes")
        self.assertEqual(compare({'x': a}, {'x': b}), (1, 2))
        with self.assertRaises(ValueError):
            compare({'x': a}, {})
        with self.assertRaises(ValueError):
            compare({'x': a}, {'x': grade('[1,0]', ['a','b'], "Other")})

    def test_adjudicate_only_disputes_on_matching_inputs(self):
        from decision_grader import adjudicate
        def scored(raw):
            return dict(grade(raw, ['a', 'b'], 'First. Next.'), rubric=['a', 'b'])
        a, b = scored('[1,0]'), scored('[1,2]')
        with self.assertRaises(ValueError):
            adjudicate(a, b)
        with self.assertRaises(ValueError):
            adjudicate(a, b, dict(b, sha256='wrong'))
        self.assertEqual(adjudicate(a, a), [1, 0])
        self.assertEqual(adjudicate(a, b, scored('[0,2]')), [1, 1])
        self.assertEqual(a['scores'], [1, 0])

    def test_quotes_are_literal_and_independent_of_numbering(self):
        quote = "Keep the reviewed target unchanged after recording final acceptance."
        self.assertEqual(source_matches("> " + quote, "Title\n" + quote),
                         [{"line": 2, "quote": quote}])
        self.assertEqual(spans("Inline\u2028separator\nNext"), ["Inline\u2028separator", "Next"])

    def test_replay_rejects_malformed_grade_and_keeps_source_separate(self):
        row = dict(id="a", request="What now?", criteria=["call"], answer="Check now.",
                   source="Secret marker only in the source passage.")
        answers = iter(["[0,1]", "[1]"])

        def judge(question):
            self.assertNotIn("Secret marker", question)
            return next(answers)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            result = replay([row], judge, dest)
            self.assertEqual(result["a"]["evidence"], ["Check now."])
            self.assertIn("[0,1]", (dest / "invalid.jsonl").read_text())
            with self.assertRaisesRegex(ValueError, "ungraded"):
                replay([row], lambda _: "[]", dest / "bad")
            self.assertFalse((dest / "bad/grades.json").exists())

    def test_calibration_matches_published_criteria(self):
        here = Path(__file__).parent
        data = json.loads((here.parents[2] /
                           "skills/default/execplan-implement/evals/evals.json").read_text())
        rules = {f"i{x['id']}": x["assertions"] for x in data["evals"]}
        for prefix, name in (("im", "markdown-resume"), ("io", "execution-order")):
            page = here.parents[2] / f"skills/default/execplan-implement/evals/{name}.md"
            for i, criteria in enumerate(walkthroughs(page.read_text()).values()):
                rules[f"{prefix}{i}"] = criteria
        for case, answer, gold in json.loads((here / "decision_calibration.json").read_text()):
            self.assertTrue(answer)
            self.assertEqual(len(gold), len(rules[case]), case)
            self.assertEqual(set(gold) - {0, 1}, set())


if __name__ == "__main__":
    unittest.main()
