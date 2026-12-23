"""Exercise the local foreground writer through real state changes and process exit."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2] / 'skills/default/delegate-to-subagents/scripts'


@unittest.skipUnless(os.name == 'posix', 'requires POSIX process groups')
class WriterGuardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.state = self.root / 'tasks.json'
        self.beats = self.root / 'beats.jsonl'

    def schedule(self, *args):
        output = subprocess.check_output(
            [sys.executable, SCRIPTS / 'scheduler.py', '--state', self.state, *args],
            cwd=self.root, timeout=5)
        return json.loads(output)

    def register(self, duration=10, grace=2):
        return self.schedule('register', 'S', 'worker', 'write', '--duration', str(duration),
                             '--grace', str(grace))['deadline']

    def launch(self, *command):
        proc = subprocess.Popen([sys.executable, SCRIPTS / 'guard.py', '--state', self.state,
                                 'S', '--', sys.executable, *command], cwd=self.root,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.finish, proc)
        return proc

    @staticmethod
    def finish(proc):
        if proc.poll() is None:
            proc.terminate()
        proc.communicate(timeout=4)

    def writer(self, *prefix):
        proc = self.launch(*prefix, HERE / 'heartbeat_probe.py', '--output', self.beats,
                           '--interval', '0.025', '--duration', '5')
        end = time.monotonic() + 3
        while not self.beats.exists() or not self.beats.stat().st_size:
            if proc.poll() is not None:
                self.fail(proc.communicate()[1])
            self.assertLess(time.monotonic(), end, 'no heartbeat')
            time.sleep(0.01)
        return proc

    def check_exit(self, proc, code):
        _, error = proc.communicate(timeout=3)
        self.assertEqual(proc.returncode, code, error)
        content = self.beats.read_bytes()
        rows = [json.loads(line) for line in content.splitlines()]
        with self.assertRaises(ProcessLookupError):
            os.kill(rows[-1]['pid'], 0)
        time.sleep(0.08)
        self.assertEqual(self.beats.read_bytes(), content)
        return rows[-1]['wall_time_ns'] / 1e9

    def test_registration_prefix_runs_from_another_directory(self):
        self.state = self.root / 'work registry.json'
        result = self.schedule('register', 'S', 'pending', 'work', '--duration', '30')
        other = self.root / 'worker'
        other.mkdir()
        prefix = result['foreground_writer_prefix']
        out = subprocess.check_output([*prefix, sys.executable, '-c', 'print(42)'],
                                      cwd=other, timeout=3)
        self.assertEqual(out, b'42\n')

    def test_extension_expiry_without_another_host_action(self):
        deadline = self.register(0.6, 2)
        proc = self.writer()
        time.sleep(max(0, deadline - time.time()) + 0.02)
        self.schedule('sent', 'S', '--after-send')
        eta = time.time() + 0.7
        self.schedule('checkpoint', 'S', '--eta', str(eta))
        self.schedule('extend', 'S', '--eta', str(eta))
        before = self.state.read_bytes()
        last = self.check_exit(proc, 124)
        self.assertGreater(last, deadline + 0.3)
        self.assertLess(last, eta + 0.25)
        self.assertEqual(before, self.state.read_bytes())

    def test_missing_host_is_bounded_by_initial_grace(self):
        due = self.register(0.6, 0.4)
        last = self.check_exit(self.writer(), 124)
        self.assertGreater(last, due)
        self.assertLess(last, due + 0.65)

    def test_cancel_does_not_require_tick(self):
        self.register()
        proc = self.writer()
        self.schedule('cancel', 'S')
        self.check_exit(proc, 124)

    def test_missing_registry_stops_writer(self):
        self.register()
        proc = self.writer()
        self.state.rename(self.root / 'lost.json')
        self.check_exit(proc, 2)

    def test_unresponsive_foreground_writer(self):
        self.register()
        proc = self.writer('-c', 'import signal, runpy, sys; sys.argv.pop(0); '
                           'signal.signal(signal.SIGTERM, signal.SIG_IGN); '
                           'runpy.run_path(sys.argv[0], run_name="__main__")')
        self.schedule('cancel', 'S')
        self.check_exit(proc, 124)

    def test_completed_assignment_stops_writer(self):
        self.register()
        proc = self.writer()
        self.schedule('complete', 'S')
        self.check_exit(proc, 124)

    def test_interrupt_reaches_writer(self):
        self.register()
        proc = self.writer()
        proc.send_signal(signal.SIGINT)
        self.check_exit(proc, 130)

    def test_success_or_failure_preserves_command_result(self):
        self.register()
        for code in (0, 7):
            proc = self.launch('-c', f'print("result"); raise SystemExit({code})')
            out, err = proc.communicate(timeout=2)
            self.assertEqual(proc.returncode, code, err)
            self.assertEqual(out, 'result\n')

    def test_no_launch_after_checkpoint_or_cancellation(self):
        self.register(0.35)
        time.sleep(0.4)
        for state in ('overdue', 'cancelled'):
            if state == 'cancelled':
                self.schedule('cancel', 'S')
            proc = self.launch('-c', 'print("unexpected")')
            out, err = proc.communicate(timeout=2)
            self.assertEqual(proc.returncode, 124, err)
            self.assertEqual(out, '')


if __name__ == '__main__':
    unittest.main()
