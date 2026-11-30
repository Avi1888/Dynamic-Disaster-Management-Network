"""Unit tests for parsers used by live QoS validation probes."""

import unittest

from scripts.validation_metrics import (
    parse_iperf_udp_receiver,
    parse_ovs_queue_stats,
    queue_counter_deltas,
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


if __name__ == "__main__":
    unittest.main()
