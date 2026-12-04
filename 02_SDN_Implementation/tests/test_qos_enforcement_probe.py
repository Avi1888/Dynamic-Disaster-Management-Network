"""Pure decision-logic tests for the live QoS enforcement probe."""

import unittest

from scripts.qos_enforcement_probe import QUEUE_ERROR_POLICY, evaluate_class


TRAFFIC = {
    "name": "emergency",
    "queue_id": 1,
    "minimum_mbps": 20.0,
}
RECORD = {
    "client_returncode": 0,
    "receiver": {"received_mbps": 20.0},
}
FLOW = "priority=300,ipv4_src=10.0.0.2,ipv4_dst=10.0.0.1,udp_dst=5001,actions=set_queue:1,output:1"


class QosEnforcementProbeTests(unittest.TestCase):
    def test_positive_queue_growth_with_zero_errors_passes(self):
        check = evaluate_class(
            TRAFFIC,
            RECORD,
            {"bytes": 1000, "packets": 10, "errors": 0},
            [FLOW],
        )

        self.assertTrue(check["pass"])
        self.assertTrue(check["queue_counter_increased"])
        self.assertTrue(check["queue_errors_zero"])
        self.assertEqual(check["queue_error_delta"], 0)
        self.assertEqual(check["queue_error_policy"], QUEUE_ERROR_POLICY)

    def test_nonzero_queue_error_delta_fails_validation(self):
        check = evaluate_class(
            TRAFFIC,
            RECORD,
            {"bytes": 1000, "packets": 10, "errors": 1},
            [FLOW],
        )

        self.assertFalse(check["pass"])
        self.assertTrue(check["queue_counter_increased"])
        self.assertFalse(check["queue_errors_zero"])
        self.assertEqual(check["queue_error_delta"], 1)

    def test_missing_queue_counters_cannot_pass(self):
        check = evaluate_class(TRAFFIC, RECORD, {}, [FLOW])

        self.assertFalse(check["pass"])
        self.assertFalse(check["queue_counter_available"])
        self.assertFalse(check["queue_counter_increased"])
        self.assertFalse(check["queue_errors_zero"])
        self.assertIsNone(check["queue_error_delta"])

    def test_failed_queue_stats_command_cannot_pass(self):
        check = evaluate_class(
            TRAFFIC,
            RECORD,
            {"bytes": 1000, "packets": 10, "errors": 0},
            [FLOW],
            queue_stats_valid=False,
        )

        self.assertFalse(check["pass"])
        self.assertFalse(check["queue_counter_available"])
        self.assertFalse(check["queue_errors_zero"])

    def test_counter_reset_cannot_pass_even_when_clamped_delta_is_positive(self):
        check = evaluate_class(
            TRAFFIC,
            RECORD,
            {"bytes": 1000, "packets": 10, "errors": 0},
            [FLOW],
            counter_reset=True,
        )

        self.assertFalse(check["pass"])
        self.assertTrue(check["queue_counter_available"])
        self.assertFalse(check["queue_counter_increased"])
        self.assertFalse(check["queue_errors_zero"])

    def test_existing_throughput_and_flow_checks_are_retained(self):
        slow = evaluate_class(
            TRAFFIC,
            {"client_returncode": 0, "receiver": {"received_mbps": 10.0}},
            {"bytes": 1000, "packets": 10, "errors": 0},
            [FLOW],
        )
        unmarked = evaluate_class(
            TRAFFIC,
            RECORD,
            {"bytes": 1000, "packets": 10, "errors": 0},
            [],
        )

        self.assertFalse(slow["minimum_throughput_check"])
        self.assertFalse(slow["pass"])
        self.assertFalse(unmarked["matching_set_queue_flow_found"])
        self.assertFalse(unmarked["pass"])


if __name__ == "__main__":
    unittest.main()
