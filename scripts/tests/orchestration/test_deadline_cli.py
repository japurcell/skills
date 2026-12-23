"""Reproduce waits and checkpoint boundaries through the public scheduler CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCHEDULER = (Path(__file__).resolve().parents[3]
             / "skills/default/delegate-to-subagents/scripts/scheduler.py")


class DeadlineCLI(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / 'assignments.json'

    def invoke(self, *args, now=100, reject=False):
        result = subprocess.run(
            [sys.executable, SCHEDULER, '--state', self.state, *args, *([] if now is None else ['--now', str(now)])],
            text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2 if reject else 0, result.stderr)
        if not reject:
            return json.loads(result.stdout)

    def register(self, key='W', duration='80'):
        self.invoke('register', key, 'pending', 'work', '--deadline', str(100 + float(duration)), '--grace', '50')

    def test_recompute_after_interruption_and_do_not_round_up(self):
        self.invoke('register', 'W', 'pending', 'work', '--duration', '12.055')
        before = self.state.read_bytes()
        wake = self.invoke('budget', '--minimum-ms', '10000', now=106)['wake']
        self.assertIn(wake['remaining_ms'], (6054, 6055))
        self.assertIsNone(wake['wait_ms'])
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(self.invoke('budget', now=113)['wake']['remaining_ms'], 0)

    def test_budget_distinguishes_unusable_wait_from_expired_timer(self):
        self.register('A', '20')
        self.register('B', '45')
        before = self.state.read_bytes()
        args = ('budget', '--minimum-ms', '10000', '--reserve-ms', '3000')
        # A tool dispatched in this gap can start after the timer has expired.
        early = self.invoke(*args, now=117.5)['wake']
        self.assertIsNone(early['wait_ms'])
        self.assertEqual(early['due'], 120)
        self.assertIn('absolute', early['host_action'])
        self.assertIn('relative', early['host_action'])
        for now in (120, 120.5):
            late = self.invoke(*args, now=now)['wake']
            self.assertIsNone(late['wait_ms'])
            self.assertIn('completion', late['host_action'])
            self.assertIn('now', late['host_action'])
        self.assertEqual(self.state.read_bytes(), before)
        self.invoke('complete', 'A', now=121)
        fresh = self.invoke(*args, now=121)['wake']
        self.assertEqual((fresh['assignment'], fresh['wait_ms']), ('B', 21000))
        self.assertIn('wait_ms', fresh['host_action'])

    def test_budget_exposes_latest_start_for_a_delayed_host(self):
        self.register('A', '12')
        self.register('B', '45')
        before = self.state.read_bytes()
        args = ('budget', '--minimum-ms', '1000', '--reserve-ms', '1000')
        wake = self.invoke(*args, now=105.5)['wake']
        self.assertEqual(wake['wait_ms'], 5500)
        self.assertEqual(wake['start_by'], 106.5)
        self.assertIn('start_by', wake['host_action'])
        self.assertIn('shorten', wake['host_action'])
        # At dispatch only five seconds remain even though the returned
        # ceiling permits five and a half seconds.
        self.assertLess(wake['start_by'], 107)
        limited = self.invoke(*args, '--timeout-ms', '2000', now=105.5)['wake']
        self.assertEqual(limited['start_by'], 110)
        for now in (111, 112):
            self.assertIsNone(self.invoke(*args, now=now)['wake'].get('start_by'))
        self.assertEqual(self.state.read_bytes(), before)

    def test_budget_identifies_the_dispatch_limit_for_short_relative_waits(self):
        self.register(duration='20')
        args = ('budget', '--reserve-ms', '2000')
        # The host supports a ten-second worker wait and a shorter timer.
        # A timer still has to account for the next dispatch.
        worker = self.invoke(*args, '--minimum-ms', '10000', now=112)['wake']
        self.assertIsNone(worker['wait_ms'])
        self.assertIn('remaining_ms', worker['host_action'])
        self.assertIn('control gap', worker['host_action'])
        timer = self.invoke(*args, '--minimum-ms', '100', now=113)['wake']
        self.assertEqual(timer['wait_ms'], 5000)
        self.assertIn('5000', timer['host_action'])
        self.assertIn('start_by', timer['host_action'])
        self.assertIn('remaining_ms', timer['host_action'])

    def test_due_progress_reminder_is_not_an_expiry(self):
        self.invoke('register', 'W', 'pending', 'work', '--duration', '40', '--checkpoint', '10')
        wake = self.invoke('budget', now=110)['wake']
        self.assertEqual(wake['reason'], 'progress_reminder')
        self.assertIn('progress', wake['host_action'])
        self.assertNotIn('expiry', wake['host_action'])

    def test_pending_launch_and_simultaneous_completion(self):
        self.register('late-launch', '20')
        self.register('active', '30')
        self.assertEqual(self.invoke('budget', now=119)['wake']['assignment'], 'late-launch')
        self.invoke('complete', 'late-launch', now=120)
        wake = self.invoke('budget', '--timeout-ms', '3000', now=121)['wake']
        self.assertEqual((wake['assignment'], wake['remaining_ms'], wake['wait_ms']),
                         ('active', 9000, 3000))
        self.invoke('complete', 'active', now=122)
        self.assertIsNone(self.invoke('budget', now=122)['wake'])

    def test_extension_uses_only_the_current_reply_eta(self):
        self.register()
        self.invoke('sent', 'W', '--at', '181', now=182)
        self.invoke('checkpoint', 'W', '--eta', '240', now=190)
        before = self.state.read_bytes()
        for eta in ('210', '260'):
            self.invoke('extend', 'W', '--eta', eta, now=191, reject=True)
            self.assertEqual(self.state.read_bytes(), before)
        self.invoke('extend', 'W', '--eta', '240', now=192)
        self.assertEqual(self.invoke('budget', now=193)['wake']['due'], 240)

    def test_progress_eta_cannot_authorize_an_extension_without_a_reply_eta(self):
        self.register()
        self.invoke('checkpoint', 'W', '--eta', '240', now=150)
        self.invoke('sent', 'W', '--at', '181', now=182)
        self.invoke('checkpoint', 'W', now=190)
        before = self.state.read_bytes()
        self.invoke('extend', 'W', '--eta', '240', now=191, reject=True)
        self.assertEqual(self.state.read_bytes(), before)

    def test_dispatch_clock_and_single_extension(self):
        self.register()
        self.invoke('sent', 'W', '--at', '201', now=205)
        self.assertEqual(self.invoke('budget', now=205)['wake']['due'], 251)
        self.invoke('sent', 'W', '--at', '205', now=206, reject=True)
        self.invoke('checkpoint', 'W', '--eta', '280', now=248)
        self.invoke('extend', 'W', '--eta', '280', now=249)
        self.invoke('extend', 'W', '--eta', '320', now=250, reject=True)
        wake = self.invoke('budget', now=281)['wake']
        self.assertEqual((wake['reason'], wake['remaining_ms']), ('extension_expired', 0))
        self.invoke('sent', 'W', '--at', '281', now=281, reject=True)
        self.invoke('transfer', 'W', now=282, reject=True)
        self.invoke('confirm-stopped', 'W', '--confirmation', 'worker-and-writes-stopped', now=283)
        self.invoke('transfer', 'W', now=284)

    def test_earlier_cutoff_and_missed_reply(self):
        self.register()
        self.invoke('sent', 'W', '--at', '201', '--cutoff', '230', now=205)
        self.assertEqual(self.invoke('budget', now=205)['wake']['due'], 230)
        self.invoke('checkpoint', 'W', '--eta', '280', now=230, reject=True)
        self.assertEqual(self.invoke('budget', now=230)['wake']['reason'], 'checkpoint_expired')

    def test_worker_control_survives_extension_until_confirmed_shutdown(self):
        self.register()
        self.invoke('sent', 'W', '--at', '181', now=181)
        self.invoke('checkpoint', 'W', '--eta', '230', now=190)
        extension = self.invoke('extend', 'W', '--eta', '230', now=191)
        self.assertEqual(extension['extended_to'], 230)
        action = extension['on_expiry']
        self.assertIn('completion', action)
        self.assertIn('stop', action)
        self.assertIn('writer', action)
        self.assertIn('before interrupting', action)
        self.assertEqual(self.invoke('budget', now=230)['wake']['host_action'], action)
        self.assertEqual(self.invoke('tick', now=231)['events'][0]['host_action'], action)
        self.invoke('transfer', 'W', now=232, reject=True)
        self.invoke('confirm-stopped', 'W', '--confirmation', 'worker-and-writes-stopped', now=233)
        self.invoke('transfer', 'W', now=234)

    def test_missed_reply_routes_stop_without_a_new_checkpoint(self):
        self.register()
        self.assertNotIn('writer', self.invoke('budget', now=180)['wake']['host_action'])
        self.invoke('sent', 'W', '--at', '181', now=181)
        action = self.invoke('budget', now=231)['wake']['host_action']
        self.assertIn('writer', action)
        self.assertEqual(self.invoke('wait', '--max-wait', '0', now=231)['events'][0]['host_action'], action)
        self.assertIsNone(self.invoke('budget', now=232)['wake'])
        self.invoke('transfer', 'W', now=232, reject=True)

    def test_unobserved_send_uses_upper_bound_without_claiming_actual_time(self):
        self.register()
        self.invoke('sent', 'W', '--by', '204', '--at', '199', now=205, reject=True)
        self.invoke('sent', 'W', '--by', '206', now=205, reject=True)
        self.invoke('sent', 'W', '--by', '204', '--cutoff', '252', now=205)
        state = self.invoke('list', now=None)['assignments'][0]
        self.assertEqual(state['dispatch_by'], 204)
        self.assertNotIn('sent_at', state)
        self.assertEqual(self.invoke('budget', now=205)['wake']['due'], 252)
        self.register('X')
        self.invoke('sent', 'X', '--by', '204', now=205)
        self.invoke('complete', 'W', now=206)
        self.assertEqual(self.invoke('budget', now=206)['wake']['due'], 254)

    def test_host_bounds_dispatch_after_success_without_a_model_clock_estimate(self):
        self.register()
        self.invoke('sent', 'W', '--after-send', '--at', '201', now=205, reject=True)
        self.invoke('sent', 'W', '--after-send', now=179, reject=True)
        self.invoke('sent', 'W', '--after-send', now=205)
        state = self.invoke('list', now=None)['assignments'][0]
        self.assertEqual(state['dispatch_by'], 205)
        self.assertNotIn('sent_at', state)
        self.assertEqual(self.invoke('budget', now=206)['wake']['due'], 255)

    def test_dispatch_after_tick_anchors_the_reply_window_once(self):
        self.register()
        self.invoke('tick', now=181)
        self.assertEqual(self.invoke('budget', now=182)['wake']['due'], 231)
        self.invoke('sent', 'W', '--after-send', now=185)
        self.assertEqual(self.invoke('budget', now=186)['wake']['due'], 235)
        self.invoke('sent', 'W', '--at', '186', now=187, reject=True)
        self.invoke('sent', 'W', '--after-send', now=187, reject=True)
        self.assertEqual(self.invoke('budget', now=188)['wake']['due'], 235)

    def test_dispatch_after_tick_respects_cutoff_and_cannot_revive_expired_work(self):
        self.register()
        self.register('X')
        self.invoke('tick', now=181)
        self.invoke('sent', 'W', '--at', '184', '--cutoff', '215', now=185)
        self.assertEqual(self.invoke('budget', now=186)['wake']['due'], 215)
        self.invoke('sent', 'W', '--after-send', now=189, reject=True)
        self.invoke('sent', 'X', '--after-send', now=231, reject=True)
        self.invoke('tick', now=232)
        self.invoke('sent', 'X', '--after-send', now=233, reject=True)

    def test_budget_reserves_dispatch_time_before_applying_wait_minimum(self):
        self.register()
        before = self.state.read_bytes()
        args = ('budget', '--minimum-ms', '10000', '--reserve-ms', '3000')
        self.assertEqual(self.invoke(*args, now=165)['wake']['wait_ms'], 12000)
        self.assertEqual(self.invoke(*args, '--timeout-ms', '11000', now=165)['wake']['wait_ms'], 11000)
        self.assertEqual(self.invoke(*args, now=167)['wake']['wait_ms'], 10000)
        for now in (168, 179, 180):
            wake = self.invoke(*args, now=now)['wake']
            self.assertEqual(wake['remaining_ms'], (180 - now) * 1000)
            self.assertIsNone(wake['wait_ms'])
        self.invoke('budget', '--reserve-ms', '-1', reject=True)
        self.assertEqual(self.state.read_bytes(), before)

    def test_invalid_clock_inputs_do_not_change_state(self):
        self.register()
        before = self.state.read_bytes()
        for at in ['179', '206', 'nan']:
            self.invoke('sent', 'W', '--at', at, now=205, reject=True)
        self.invoke('budget', '--minimum-ms', '-1', reject=True)
        self.invoke('budget', '--timeout-ms', '0', reject=True)
        self.invoke('register', 'X', 'pending', 'work', '--duration', '0', reject=True)
        self.assertEqual(self.state.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
