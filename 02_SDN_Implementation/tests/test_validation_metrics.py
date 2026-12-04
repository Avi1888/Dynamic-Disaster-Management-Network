"""Unit tests for parsers used by live QoS validation probes."""

import unittest

from scripts.validation_metrics import (
    hybrid_decision_attribution,
    parse_iperf_udp_receiver,
    parse_ovs_queue_stats,
    queue_counter_deltas,
    queue_counter_regressions,
)


class ValidationMetricsTests(unittest.TestCase):
    def test_parse_iperf_udp_receiver_summary(self):
        output = """
[  3] local 10.0.0.1 port 5001 connected with 10.0.0.2 port 40000
[  3]  0.0-20.0 sec  47.7 MBytes  20.0 Mbits/sec  0.012 ms 0/34000 (0%)
"""
        result = parse_iperf_udp_receiver(output)
        self.assertAlmostEqual(result["received_mbps"], 20.0)
        self.assertAlmostEqual(result["jitter_ms"], .012)
        self.assertEqual(result["lost_datagrams"], 0)
        self.assertEqual(result["total_datagrams"], 34000)
        self.assertEqual(result["loss_percent"], 0.0)

    def test_parse_iperf_kilobit_rate(self):
        result = parse_iperf_udp_receiver(
            "[  3] 0.0-1.0 sec 100 KBytes 800 Kbits/sec 0.1 ms 1/100 (1%)"
        )
        self.assertAlmostEqual(result["received_mbps"], .8)
        self.assertEqual(result["loss_percent"], 1.0)

    def test_missing_iperf_receiver_summary_returns_none(self):
        self.assertIsNone(parse_iperf_udp_receiver("client sent 50 Mbits/sec"))

    def test_parse_ovs_queue_counters(self):
        output = """
OFPST_QUEUE reply (OF1.3) (xid=0x4):
  port 1:
    queue 1: bytes=1000 packets=10 errors=0
    queue 2: bytes=2000 packets=20 errors=1
    queue 3: bytes=3000 packets=30 errors=0
"""
        result = parse_ovs_queue_stats(output)
        self.assertEqual(result[1], {"bytes": 1000, "packets": 10, "errors": 0})
        self.assertEqual(result[2]["errors"], 1)
        self.assertEqual(result[3]["packets"], 30)

    def test_queue_counter_deltas(self):
        before = {1: {"bytes": 100, "packets": 1, "errors": 0}}
        after = {
            1: {"bytes": 900, "packets": 9, "errors": 0},
            2: {"bytes": 300, "packets": 3, "errors": 0},
        }
        self.assertEqual(queue_counter_deltas(before, after), {
            1: {"bytes": 800, "packets": 8, "errors": 0},
            2: {"bytes": 300, "packets": 3, "errors": 0},
        })

    def test_queue_counter_reset_is_clamped_but_reported(self):
        before = {1: {"bytes": 900, "packets": 9, "errors": 2}}
        after = {1: {"bytes": 100, "packets": 1, "errors": 0}}

        self.assertEqual(
            queue_counter_deltas(before, after),
            {1: {"bytes": 0, "packets": 0, "errors": 0}},
        )
        self.assertEqual(
            queue_counter_regressions(before, after),
            {1: ["bytes", "packets", "errors"]},
        )


class HybridDecisionAttributionTests(unittest.TestCase):
    def test_probe_records_candidate_utilization_not_only_fabric_maximum(self):
        status = {
            "max_utilization": .95,
            "hybrid_congestion_active": False,
            "hybrid_last_decision": {
                "source_dpid": "0000000000000001",
                "destination_dpid": "0000000000000004",
                "candidate_utilization": .12,
                "fabric_max_utilization": .95,
                "candidate_paths": [[1, 2, 4], [1, 3, 4]],
                "algorithm": "ecmp",
                "reason": "multiple equal-cost paths and congestion is below threshold",
                "fallback_used": False,
            },
        }

        attribution = hybrid_decision_attribution(status)

        self.assertEqual(attribution["candidate_utilization"], .12)
        self.assertEqual(attribution["fabric_max_utilization"], .95)
        self.assertEqual(attribution["candidate_paths"], [[1, 2, 4], [1, 3, 4]])
        self.assertEqual(attribution["algorithm"], "ecmp")
        self.assertFalse(attribution["fallback_used"])

    def test_missing_decision_snapshot_is_safe(self):
        attribution = hybrid_decision_attribution({"max_utilization": .4})

        self.assertEqual(attribution["max_utilization"], .4)
        self.assertIsNone(attribution["candidate_utilization"])
        self.assertIsNone(attribution["candidate_paths"])
        self.assertIsNone(hybrid_decision_attribution(None)["max_utilization"])


if __name__ == "__main__":
    unittest.main()
