"""Traffic-classification and OVS queue helper tests (no live OVS required)."""

import unittest

from controller.qos import (
    DEFAULT_LINK_CAPACITY_BPS,
    DSCP_VALUES,
    QUEUE_IDS,
    build_forward_actions,
    classify_traffic,
    default_queue_settings,
    normal_match_fields,
    validate_queue_bandwidth,
)


class FakeAction:
    def __init__(self, kind, **values):
        self.kind = kind
        self.values = values


class FakeParser:
    def OFPActionSetField(self, **values):
        return FakeAction("set_field", **values)

    def OFPActionSetQueue(self, queue_id):
        return FakeAction("set_queue", queue_id=queue_id)

    def OFPActionOutput(self, port):
        return FakeAction("output", port=port)


class QosTests(unittest.TestCase):
    def test_hospital_emergency_exact_match(self):
        traffic = classify_traffic("10.0.0.2", "10.0.0.1", 17, 40000, 5001)
        self.assertEqual((traffic.name, traffic.queue_id), ("emergency", 1))

    def test_ordinary_hospital_traffic_is_best_effort(self):
        traffic = classify_traffic("10.0.0.4", "10.0.0.1", 6, 40000, 443)
        self.assertEqual((traffic.name, traffic.queue_id), ("public", QUEUE_IDS["best_effort"]))

    def test_rescue_endpoint_traffic_uses_rescue_queue(self):
        traffic = classify_traffic("10.0.0.5", "10.0.0.7", 17, 45000, 5202)
        self.assertEqual((traffic.name, traffic.queue_id), ("rescue", 2))

    def test_public_endpoint_traffic_is_best_effort(self):
        traffic = classify_traffic("10.0.0.3", "10.0.0.4", 6, 41000, 443)
        self.assertEqual((traffic.name, traffic.queue_id), ("public", 3))

    def test_service_traffic_remains_reachable_best_effort(self):
        traffic = classify_traffic("10.0.0.7", "10.0.0.8", 17, 43000, 9000)
        self.assertEqual((traffic.name, traffic.queue_id), ("services", 3))

    def test_unrelated_udp_is_not_emergency(self):
        for args in (("10.0.0.2", "10.0.0.1", 17, 4000, 5002),
                     ("10.0.0.3", "10.0.0.1", 17, 4000, 5001)):
            self.assertNotEqual(classify_traffic(*args).name, "emergency")

    def test_dscp_values_are_explicit(self):
        self.assertEqual(classify_traffic("10.0.0.2", "10.0.0.1", 17, 1, 5001).dscp, 46)
        self.assertEqual(classify_traffic("10.0.0.5", "10.0.0.7", 6, 1, 80).dscp, 34)
        self.assertEqual(classify_traffic("10.0.0.3", "10.0.0.4", 6, 1, 80).dscp, 0)

    def test_correct_queue_id_selection(self):
        expected = {"10.0.0.2": 2, "10.0.0.5": 2, "10.0.0.1": 3, "10.0.0.7": 3}
        for address, queue_id in expected.items():
            traffic = classify_traffic(address, "10.0.0.6", 6, 1, 443)
            self.assertEqual(traffic.queue_id, queue_id)

    def test_default_minimum_bandwidth_fits_capacity(self):
        config = default_queue_settings()
        self.assertTrue(validate_queue_bandwidth(DEFAULT_LINK_CAPACITY_BPS, config))
        self.assertEqual(sum(row[1] for row in config.values()), 60_000_000)

    def test_invalid_overallocated_minimums_are_rejected(self):
        config = {"emergency": (1, 50, 100), "rescue": (2, 40, 100), "best_effort": (3, 20, 100)}
        with self.assertRaises(ValueError):
            validate_queue_bandwidth(100, config)

    def test_invalid_bandwidth_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_queue_bandwidth(100, {"emergency": (1, 20, 101), "rescue": (2, 20, 100), "best_effort": (3, 20, 100)})
        with self.assertRaises(ValueError):
            validate_queue_bandwidth(-1, default_queue_settings(-1))

    def test_set_queue_is_followed_by_output(self):
        actions = build_forward_actions(FakeParser(), 7, 2, 34)
        self.assertEqual([action.kind for action in actions], ["set_field", "set_queue", "output"])
        self.assertEqual(actions[-2].values["queue_id"], 2)
        self.assertEqual(actions[-1].values["port"], 7)

    def test_unconfirmed_queue_falls_back_to_dscp_and_output(self):
        actions = build_forward_actions(FakeParser(), 7, None, 46)
        self.assertEqual([action.kind for action in actions], ["set_field", "output"])

    def test_qos_disabled_actions_are_output_only_while_classification_remains(self):
        traffic = classify_traffic("10.0.0.5", "10.0.0.7", 6, 1, 80)
        self.assertEqual(
            (traffic.name, traffic.queue_id, traffic.dscp), ("rescue", 2, 34)
        )
        actions = build_forward_actions(
            FakeParser(), 7, 2, 34, mark_dscp=False, queue_enabled=False
        )
        self.assertEqual([action.kind for action in actions], ["output"])
        self.assertEqual(actions[0].values["port"], 7)

    def test_ipv4_dscp_fallback_match_includes_ipv4_ethertype(self):
        class IPv4:
            src = "10.0.0.5"
            dst = "10.0.0.1"

        fields = normal_match_fields(
            3, "00:00:00:00:00:05", "00:00:00:00:00:01",
            IPv4(), ip_protocol=17, src_port=40000, dst_port=5001,
            transport="udp",
        )
        self.assertEqual(fields["eth_type"], 0x0800)
        self.assertEqual(fields["ipv4_src"], "10.0.0.5")
        self.assertEqual(fields["ipv4_dst"], "10.0.0.1")
        self.assertEqual(fields["udp_dst"], 5001)

    def test_non_ip_fallback_match_remains_l2_only(self):
        fields = normal_match_fields(3, "00:00:00:00:00:05", "00:00:00:00:00:01")
        self.assertEqual(set(fields), {"in_port", "eth_src", "eth_dst"})


if __name__ == "__main__":
    unittest.main()
