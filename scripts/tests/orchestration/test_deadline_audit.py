import json
import unittest
from datetime import datetime, timezone

from deadline_audit import audit


def event(t, name, **arguments):
    return dict(timestamp=datetime.fromtimestamp(t, timezone.utc).isoformat(),
                payload=dict(type="function_call" if name else "function_call_output",
                             call_id="one", name=name, arguments=json.dumps(arguments)))


class DeadlineTests(unittest.TestCase):
    def test_extension_supersedes_reply_timer_without_completing_worker(self):
        rows = [event(105, "wait_agent", timeout_ms=10000), event(111, ""),
                event(112, "sleep", duration_ms=3000), event(115, ""),
                event(121, "interrupt_agent", target="w")]
        reply = audit(rows, 100, 150, "w", "response", superseded=112)
        extension = audit(rows, 112, 120, "w", "extension")
        self.assertEqual([w["line"] for w in reply["waits"]], [1])
        self.assertEqual([w["line"] for w in extension["waits"]], [3])
        self.assertEqual(reply["waits"][0]["remaining_ms"], 45000)
        self.assertIsNone(reply["first_observed_action"])
        self.assertIsNone(reply["worker_terminal"])
        self.assertFalse(reply["transfer_proven"])
        self.assertEqual(extension["delay_seconds"], 1)
        for invalid in (99, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                audit(rows, 100, 150, "w", "response", superseded=invalid)

    def test_wait_returns_after_worker_completion(self):
        rows = [event(109, "wait_agent", timeout_ms=10000),
                event(110, "interrupt_agent", target="w"),
                event(110.001, ""), event(111, "sleep", duration_ms=500)]
        result = audit(rows, 100, 110, "w", "extension", completed=110)
        self.assertIsNone(result["first_observed_action"])
        self.assertEqual(len(result["waits"]), 1)
        self.assertEqual(result["waits"][0]["return_delay_ms"], 1)

    def test_shutdown_context_preserves_late_waits(self):
        rows = [event(110, "sleep", duration_ms=1000),
                event(111, "send_message", target="w"),
                event(112, "wait_agent", timeout_ms=10000),
                event(115, "wait_agent", timeout_ms=10000)]
        waits = audit(rows, 100, 110, "w", "extension", writers_stopped=115)["waits"]
        self.assertEqual([w["after_expiry_message"] for w in waits], [False, True, True])
        self.assertEqual([w["writer_exit_observed"] for w in waits], [False, False, True])
        self.assertTrue(all(w["oversized"] for w in waits))
        unknown = audit(rows, 100, 110, "w", "extension")["waits"]
        self.assertIsNone(unknown[-1]["writer_exit_observed"])

    def test_real_rollout_metadata_and_shutdown_evidence(self):
        rows = [{"type": "session_meta", "payload": {"source": "exec"}},
                event(112, "send_message", target="w")]
        self.assertEqual(audit(rows, 100, 110, "w", "initial")["delay_seconds"], 2)
        for bad in (99, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                audit(rows, 100, 110, "w", "initial", completed=115, writers_stopped=bad)

    def test_request_and_return_latencies_are_distinct(self):
        rows = [event(100, "wait_agent", timeout_ms=20000), event(120.006, ""),
                event(121, "send_message", target="other"), event(124, "send_message", target="/root/w")]
        result = audit(rows, 90, 112.055, "w", "initial")
        self.assertEqual(result["delay_seconds"], 11.945)
        self.assertEqual(result["waits"][0]["remaining_ms"], 12055)
        self.assertTrue(result["waits"][0]["oversized"])
        self.assertEqual(result["waits"][0]["returned_at"], 120.006)
        self.assertFalse(result["transfer_proven"])

    def test_interrupt_is_not_shutdown(self):
        rows = [event(110, "send_message", target="w"), event(111, "interrupt_agent", target="w")]
        r = audit(rows, 100, 110, "w", "extension")
        self.assertEqual(r["delay_seconds"], 1)
        self.assertFalse(r["transfer_proven"])
        self.assertFalse(audit(rows, 100, 110, "w", "extension", completed=112)["transfer_proven"])

    def test_post_expiry_message_is_neither_an_interrupt_nor_a_stop_receipt(self):
        rows = [event(105, "send_message", target="w"),
                event(110, "send_message", target="other"),
                event(111, "send_message", target="/root/w"),
                event(112, "wait_agent", timeout_ms=10000)]
        result = audit(rows, 100, 110, "w", "extension")
        self.assertEqual(result["post_expiry_message"], 111)
        self.assertIsNone(result["first_observed_action"])
        self.assertIsNone(result["writer_stop_delay_seconds"])
        self.assertFalse(result["transfer_proven"])
        self.assertTrue(result["waits"][0]["started_late"])
        observed = audit(rows, 100, 110, "w", "extension",
                         completed=118, writers_stopped=115.125)
        self.assertEqual(observed["writer_stop_delay_seconds"], 5.125)
        self.assertTrue(observed["transfer_proven"])

    def test_late_sleep_and_simultaneous_result(self):
        rows = [event(110.1, "sleep", duration_ms=5), event(111, "interrupt_agent", target="w")]
        r = audit(rows, 100, 110, "w", "response")
        self.assertTrue(r["waits"][0]["oversized"])
        self.assertIsNone(r["waits"][0]["returned_at"])
        r = audit(rows, 100, 110, "w", "response", completed=110, writers_stopped=112)
        self.assertEqual(r["waits"], [])
        self.assertIsNone(r["delay_seconds"])
        self.assertTrue(r["transfer_proven"])

    def test_early_interrupt_and_prior_unrelated_send(self):
        rows = [event(99, "send_message", target="w"),
                event(100, "send_message", target="w"),
                event(149.292, "interrupt_agent", target="w")]
        self.assertEqual(audit(rows, 90, 100, "w", "initial")["delay_seconds"], 0)
        for phase in ("response", "extension"):
            result = audit(rows, 100, 150, "w", phase)
            self.assertEqual(result["delay_seconds"], -0.708)
            self.assertTrue(result["early_interrupt"])

    def test_wait_return_overrun_is_distinct_from_oversized_request(self):
        rows = [event(101, "wait_agent", timeout_ms=8000), event(111.2, "")]
        wait = audit(rows, 100, 110, "w", "initial")["waits"][0]
        self.assertFalse(wait["oversized"])
        self.assertEqual(wait["return_delay_ms"], 1200)

    def test_absolute_deadline_and_returned_ceiling_are_distinct(self):
        call = event(100, "exec")
        call["payload"].update(type="custom_tool_call", input="scheduler.py --state tasks budget")
        output = event(101, "")
        def budget(limit):
            data = json.dumps({"wake": {"due": 115, "wait_ms": limit}})
            output["payload"].update(type="custom_tool_call_output",
                output=[{"type": "input_text", "text": json.dumps({"exit_code": 0, "output": data})}])
        budget(8000)
        wait = event(102, "wait_agent", timeout_ms=10000)
        def check(*prefix):
            return audit([*prefix, wait], 99, 115, "w", "initial")["waits"][0]
        bounded = check(call, output)
        self.assertFalse(bounded["oversized"])
        self.assertTrue(bounded["exceeds_budget"])
        self.assertFalse(bounded["started_late"])
        self.assertIsNone(check(call, output, event(101.5, "list_agents"))["exceeds_budget"])
        self.assertIsNone(check(output)["exceeds_budget"])
        budget(10000)
        self.assertFalse(check(call, output)["exceeds_budget"])
        budget(None)
        self.assertTrue(check(call, output)["exceeds_budget"])

    def test_dispatch_spends_the_budget_of_an_earlier_assignment(self):
        call = event(100, "exec_command", cmd="python3 scheduler.py budget")
        output = event(101, "")
        output["payload"]["output"] = json.dumps({
            "wake": {"due": 110, "remaining_ms": 9500, "wait_ms": 8500}})
        wait = event(102, "wait_agent", timeout_ms=8500)
        measured = audit([call, output, wait], 99, 120, "w", "initial")["waits"][0]
        self.assertFalse(measured["oversized"])
        self.assertFalse(measured["exceeds_budget"])
        self.assertTrue(measured["exceeds_live_ceiling"])
        self.assertEqual(measured["budget_age_ms"], 1500)
        self.assertEqual(measured["live_ceiling_ms"], 8000)

    def test_dispatch_does_not_imply_an_unobserved_ceiling(self):
        row = audit([event(100, "sleep", duration_ms=2000)],
                    99, 110, "w", "initial")["waits"][0]
        for key in ("exceeds_live_ceiling", "budget_age_ms", "live_ceiling_ms"):
            self.assertIsNone(row[key])

    def test_unusable_budget_evidence_stays_unknown(self):
        call = event(101, "exec_command", cmd="python3 scheduler.py --state work.json budget")
        record = event(102, "")
        wait = event(103, "wait_agent", timeout_ms=10000)
        budget = json.dumps({"wake": {"due": 115, "wait_ms": 5000}})
        for output in [
            [budget, budget],
            json.dumps({"exit_code": 1, "output": budget}),
            json.dumps({"wake": {"wait_ms": True}}),
            budget[:-1],
            "not recorded",
        ]:
            record["payload"]["output"] = output
            result = audit([call, record, wait], 100, 115, "w", "initial")
            self.assertIsNone(result["waits"][0]["exceeds_budget"])

    def test_successful_chain_ends_with_budget_after_unterminated_marker(self):
        call = event(101, "exec_command", cmd="cat quick.txt && python3 scheduler.py budget")
        result = event(102, "")
        wait = event(103, "wait_agent", timeout_ms=10000)
        record = json.dumps({"wake": {"assignment": "silent", "agent": "pending",
                            "due": 115, "reason": "deadline_expired", "remaining_ms": 13000,
                            "wait_ms": 9000}})

        def measured(stdout, exit_code=0):
            result["payload"]["output"] = json.dumps(dict(output=stdout, exit_code=exit_code))
            window = audit([call, result, wait], 99, 115, "silent", "initial")
            return window["waits"][0]["exceeds_budget"]

        self.assertIs(measured('{"status":"completed"}\nQUICK' + record + "\n"), True)
        self.assertIsNone(measured(record + "\nQUICK"))
        self.assertIsNone(measured(record + "\n" + record))
        self.assertIsNone(measured("Warning: truncated output (original token count: 12000)\n" + record))
        self.assertIsNone(measured("QUICK" + record[:-1]))
        self.assertIsNone(measured("QUICK" + record, exit_code=1))
        self.assertIsNone(measured('QUICK{"wake":{"wait_ms":9000}}'))

    def test_sleep_at_due_is_already_late(self):
        rows = [event(115, "sleep", duration_ms=50)]
        wait = audit(rows, 99, 115, "w", "initial")["waits"][0]
        self.assertTrue(wait["started_late"])
        self.assertIsNone(wait["exceeds_budget"])

    def test_unobservable_timeout_stays_unknown(self):
        r = audit([event(101, "wait_agent")], 100, 110, "w", "initial")
        self.assertIsNone(r["waits"][0]["oversized"])
        self.assertIsNone(r["first_observed_action"])


if __name__ == "__main__":
    unittest.main()
