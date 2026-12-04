"""Offline tests for parsing congestion-probe evidence."""

import unittest

from scripts.congestion_reroute_probe import (
    parse_port_tx_bytes,
    parse_rate_bps,
    route_from_flow_tables,
)


def flow(switch, in_port, out_port, destination_port):
    return (
        "cookie=0xd15a5701, duration=1s, table=0, priority=100,udp,"
        "in_port=%d,dl_src=00:00:00:00:00:02,"
        "dl_dst=00:00:00:00:00:08,nw_src=10.0.0.4,"
        "nw_dst=10.0.0.8,tp_src=41000,tp_dst=%d "
        "actions=set_field:0->ip_dscp,set_queue:3,output:%d"
        % (in_port, destination_port, out_port)
    )


class CongestionProbeParsingTests(unittest.TestCase):
    def test_ovs_rate_parser_requires_positive_integer_rate(self):
        self.assertEqual(parse_rate_bps('"100000000"\n'), 100_000_000)
        with self.assertRaises(ValueError):
            parse_rate_bps("[]")
        with self.assertRaises(ValueError):
            parse_rate_bps("0")

    def test_openflow_port_counter_parser_selects_the_requested_tx_counter(self):
        output = (
            "OFPST_PORT reply (OF1.3):\n"
            "  port  3: rx pkts=2, bytes=20, drop=0, errs=0\n"
            "           tx pkts=4, bytes=400, drop=0, errs=0\n"
            "  port  4: rx pkts=1, bytes=10, drop=0, errs=0\n"
            "           tx pkts=3, bytes=300, drop=0, errs=0\n"
        )
        self.assertEqual(parse_port_tx_bytes(output, 3), 400)
        with self.assertRaises(ValueError):
            parse_port_tx_bytes(output, 5)

    def test_route_parser_reconstructs_both_candidate_paths(self):
        tests = (
            (3, 5, 3, ["s2", "s4", "s6"]),
            (4, 4, 4, ["s2", "s5", "s6"]),
        )
        for s2_out, middle_out, s6_in, expected_path in tests:
            with self.subTest(path=expected_path):
                middle = "s4" if s2_out == 3 else "s5"
                middle_in = 2
                tables = {
                    "s2": flow("s2", 1, s2_out, 55101),
                    middle: flow(middle, middle_in, middle_out, 55101),
                    "s6": flow("s6", s6_in, 1, 55101),
                }
                route = route_from_flow_tables(tables, 55101)
                self.assertEqual(route["path"], expected_path)
                self.assertEqual(route["s2_egress_port"], s2_out)

    def test_route_parser_rejects_mixed_or_incomplete_hops(self):
        tables = {
            "s2": flow("s2", 1, 3, 55101),
            "s4": flow("s4", 2, 4, 55101),
            "s6": flow("s6", 3, 1, 55101),
        }
        with self.assertRaises(ValueError):
            route_from_flow_tables(tables, 55101)


if __name__ == "__main__":
    unittest.main()
