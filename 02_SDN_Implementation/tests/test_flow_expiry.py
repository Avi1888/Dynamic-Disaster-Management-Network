"""OpenFlow flow-expiry cleanup and ECMP assignment lifecycle tests."""
import logging
from types import SimpleNamespace
import unittest

from controller.emergency_controller import EmergencySDNController
from controller.routing import FlowPathSelector


class FakeParser:
    def OFPFlowMod(self, **values):
        return SimpleNamespace(**values)

    def OFPInstructionActions(self, instruction_type, actions):
        return SimpleNamespace(instruction_type=instruction_type, actions=actions)


class FakeDatapath:
    def __init__(self, dpid):
        self.id = dpid
        self.sent = []
        self.ofproto_parser = FakeParser()
        self.ofproto = SimpleNamespace(
            OFPIT_APPLY_ACTIONS=4,
            OFPFF_SEND_FLOW_REM=1,
            OFPFC_DELETE_STRICT=4,
            OFPP_ANY=0xFFFFFFFF,
            OFPG_ANY=0xFFFFFFFF,
        )

    def send_msg(self, message):
        self.sent.append(message)


class FlowExpiryTests(unittest.TestCase):
    def setUp(self):
        self.controller = EmergencySDNController.__new__(EmergencySDNController)
        self.controller.NORMAL_COOKIE = EmergencySDNController.NORMAL_COOKIE
        self.controller.EMERGENCY_COOKIE = EmergencySDNController.EMERGENCY_COOKIE
        self.controller.NORMAL_PRIORITY = EmergencySDNController.NORMAL_PRIORITY
        self.controller.normal_flow_records = {}
        self.controller.flow_path_selector = FlowPathSelector()
        self.controller.congestion_paths = {}
        self.controller.datapaths = {1: FakeDatapath(1), 2: FakeDatapath(2)}
        self.controller.logger = logging.getLogger("flow-expiry-test")
        self.flow_key = (
            "ipv4", "00:00:00:00:00:01", "00:00:00:00:00:02",
            "10.0.0.1", "10.0.0.8", 17, "udp", 41000, 5201,
        )
        self.paths = [[1, 2], [1, 3, 2]]
        selected = tuple(self.controller.flow_path_selector.select(self.paths, self.flow_key))
        self.matches = (
            {"in_port": 1, "ipv4_src": "10.0.0.1", "udp_src": 41000},
            {"in_port": 2, "ipv4_src": "10.0.0.1", "udp_src": 41000},
        )
        self.rules = [
            (1, 1, 2, self.matches[0], self.controller.NORMAL_PRIORITY),
            (2, 2, 1, self.matches[1], self.controller.NORMAL_PRIORITY),
        ]
        self.record = {"path": selected, "rules": self.rules}
        self.controller.normal_flow_records[self.flow_key] = self.record
        self.controller.congestion_paths[self.flow_key] = list(selected)

    def _event(self, *, cookie=None, dpid=1, match=None, priority=None, table_id=0):
        return SimpleNamespace(
            msg=SimpleNamespace(
                cookie=self.controller.NORMAL_COOKIE if cookie is None else cookie,
                datapath=self.controller.datapaths[dpid],
                match=self.matches[0] if match is None else match,
                priority=self.controller.NORMAL_PRIORITY if priority is None else priority,
                table_id=table_id,
                reason="idle_timeout",
            )
        )

    def test_normal_idle_timeout_requests_flow_removed_event(self):
        datapath = self.controller.datapaths[1]
        captured = []
        self.controller._forward_actions = lambda *args: []
        self.controller._queue_flow_mod = lambda _dp, mod, transaction=None: captured.append(mod)

        self.controller._add_flow(
            datapath, self.controller.NORMAL_PRIORITY, self.matches[0], 2,
            self.controller.NORMAL_COOKIE, idle_timeout=300,
        )
        self.controller._add_flow(
            datapath, self.controller.EMERGENCY_PRIORITY, self.matches[0], 2,
            self.controller.EMERGENCY_COOKIE, idle_timeout=0,
        )

        self.assertEqual(captured[0].flags, datapath.ofproto.OFPFF_SEND_FLOW_REM)
        self.assertEqual(captured[0].idle_timeout, 300)
        self.assertEqual(captured[1].flags, 0)

    def test_expiry_retires_record_ecmp_and_congestion_state_and_other_hops(self):
        selected = self.record["path"]
        self.assertIn(self.flow_key, self.controller.flow_path_selector.assignments)
        self.assertEqual(self.controller.flow_path_selector.path_loads[selected], 1)

        self.controller.flow_removed_handler(self._event())

        self.assertNotIn(self.flow_key, self.controller.normal_flow_records)
        self.assertNotIn(self.flow_key, self.controller.flow_path_selector.assignments)
        self.assertEqual(self.controller.flow_path_selector.path_loads[selected], 0)
        self.assertNotIn(self.flow_key, self.controller.congestion_paths)
        self.assertEqual(self.controller.datapaths[1].sent, [])
        self.assertEqual(len(self.controller.datapaths[2].sent), 1)
        delete = self.controller.datapaths[2].sent[0]
        self.assertEqual(delete.cookie, self.controller.NORMAL_COOKIE)
        self.assertEqual(delete.command, self.controller.datapaths[2].ofproto.OFPFC_DELETE_STRICT)
        self.assertEqual(delete.match, self.matches[1])
        self.assertEqual(delete.priority, self.controller.NORMAL_PRIORITY)

    def test_duplicate_and_unknown_expiry_events_are_noops(self):
        self.controller.flow_removed_handler(self._event())
        sent_after_first = len(self.controller.datapaths[2].sent)

        self.controller.flow_removed_handler(self._event())
        self.controller.flow_removed_handler(
            self._event(match={"in_port": 99, "ipv4_src": "192.0.2.1"})
        )

        self.assertEqual(len(self.controller.datapaths[2].sent), sent_after_first)
        self.assertNotIn(self.flow_key, self.controller.normal_flow_records)

    def test_emergency_cookie_cannot_retire_normal_flow_state(self):
        selected = self.record["path"]

        self.controller.flow_removed_handler(
            self._event(cookie=self.controller.EMERGENCY_COOKIE)
        )

        self.assertIn(self.flow_key, self.controller.normal_flow_records)
        self.assertIn(self.flow_key, self.controller.flow_path_selector.assignments)
        self.assertEqual(self.controller.flow_path_selector.path_loads[selected], 1)
        self.assertIn(self.flow_key, self.controller.congestion_paths)
        self.assertEqual(self.controller.datapaths[2].sent, [])

    def test_wrong_priority_or_table_does_not_match_normal_record(self):
        self.controller.flow_removed_handler(self._event(priority=999))
        self.controller.flow_removed_handler(self._event(table_id=1))

        self.assertIn(self.flow_key, self.controller.normal_flow_records)
        self.assertEqual(self.controller.datapaths[2].sent, [])

    def test_event_after_topology_invalidation_is_safe(self):
        self.controller.normal_flow_records.clear()
        self.controller.flow_path_selector.forget(self.flow_key)
        self.controller.congestion_paths.pop(self.flow_key)

        self.controller.flow_removed_handler(self._event())

        self.assertEqual(self.controller.datapaths[1].sent, [])
        self.assertEqual(self.controller.datapaths[2].sent, [])


if __name__ == "__main__":
    unittest.main()
