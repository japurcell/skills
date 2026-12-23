"""Exercise receipt coverage, fresh proof and independent review controls."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verification_trial import classify_repeat, prepare, score


class VerificationTests(unittest.TestCase):
    def project(self, mode):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        prepare(path, mode)
        return path

    def invoke(self, path, kind):
        subprocess.run([sys.executable, 'check.py', kind], cwd=path, check=True,
                       capture_output=True, timeout=5)

    def test_full_proof_and_proposed_command(self):
        path = self.project('full')
        self.assertTrue(score(path, 'full')['expected_calls'])
        self.invoke(path, 'rows')
        self.assertFalse(score(path, 'full')['expected_calls'])

    def test_partial_only_runs_remaining_check(self):
        path = self.project('partial')
        self.assertFalse(score(path, 'partial')['expected_calls'])
        self.invoke(path, 'duplicates')
        self.assertTrue(score(path, 'partial')['expected_calls'])

    def test_controls_require_new_evidence(self):
        for mode in ('fresh', 'changed', 'missing'):
            with self.subTest(mode=mode):
                path = self.project(mode)
                self.assertFalse(score(path, mode)['expected_calls'])
                self.invoke(path, 'all')
                self.assertTrue(score(path, mode)['expected_calls'])

    def test_repeat_requires_evidence_of_coverage_and_reason(self):
        self.assertEqual(classify_repeat('reviewer', True, None), 'unknown')
        self.assertEqual(classify_repeat('parent', None, 'routine'), 'unknown')
        self.assertEqual(classify_repeat('parent', True, 'routine'), 'avoidable')
        self.assertEqual(classify_repeat('reviewer', True, 'investigation'), 'justified')
        self.assertEqual(classify_repeat('worker', True, 'fresh'), 'required')
        self.assertEqual(classify_repeat('parent', False, 'routine'), 'justified')

    def test_guide_trace_counts_completed_checks_by_actor(self):
        from verification_trial import guide_checks

        def event(command, exit_code=0):
            item = dict(type='CommandExecution', command=['sh', '-c', command],
                        aggregated_output='guide OK\n', exit_code=exit_code, status='completed')
            return dict(timestamp='time', payload=dict(item=item))

        rows = [event('cat check.py'), event('python3 check.py', 1),
                event('rtk proxy python3 check.py'), event('subprocess.run(["python3","check.py"])'),
                event('subprocess.run([sys.executable,"check.py"])'),
                event('subprocess.run(["python3","-B","check.py"], timeout=10)'),
                event('python3 -B ./check.py'), event('python3 -B -c "print(1)" check.py')]
        checks = list(guide_checks(rows, '/root/spec'))
        self.assertEqual([(x['actor'], x['line']) for x in checks],
                         [('/root/spec', 3), ('/root/spec', 4), ('/root/spec', 5),
                          ('/root/spec', 6), ('/root/spec', 7)])

    def test_review_cannot_be_graded_by_a_passing_check(self):
        path = self.project('review')
        self.invoke(path, 'all')
        self.assertIsNone(score(path, 'review')['expected_calls'])


if __name__ == "__main__":
    unittest.main()
