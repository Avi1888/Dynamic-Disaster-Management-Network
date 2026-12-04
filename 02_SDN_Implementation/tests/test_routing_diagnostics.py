"""Focused tests for temporary route-installation diagnostics."""

import json
import importlib.util
import logging
import sys
import unittest
from collections import defaultdict
from types import ModuleType, SimpleNamespace
from unittest.mock import patch


def _install_minimal_ryu_stubs():
    def package(name):
        module = ModuleType(name)
        module.__path__ = []
        sys.modules[name] = module
        return module

    def module(name):
        result = ModuleType(name)
        sys.modules[name] = result
        return result

    package("ryu")
    package("ryu.app")
    wsgi = module("ryu.app.wsgi")
    wsgi.ControllerBase = type("ControllerBase", (), {})
    class FakeResponse:
        def __init__(self, status=200, content_type=None, body=""):
            self.status = status
            self.content_type = content_type
            self.body = body

    wsgi.Response = FakeResponse
    wsgi.WSGIApplication = type("WSGIApplication", (), {})
    wsgi.route = lambda *args, **kwargs: lambda function: function

    package("ryu.base")
    app_manager = module("ryu.base.app_manager")
    app_manager.RyuApp = type("RyuApp", (), {})

    package("ryu.controller")
    ofp_event = module("ryu.controller.ofp_event")
    for event_name in (
        "EventOFPQueueGetConfigReply",
        "EventOFPPortStatsReply",
        "EventOFPSwitchFeatures",
        "EventOFPErrorMsg",
        "EventOFPBarrierReply",
        "EventOFPFlowRemoved",
        "EventOFPStateChange",
        "EventOFPPortStatus",
        "EventOFPPacketIn",
    ):
        setattr(ofp_event, event_name, type(event_name, (), {}))
    handler = module("ryu.controller.handler")
    handler.CONFIG_DISPATCHER = "config"
    handler.DEAD_DISPATCHER = "dead"
    handler.MAIN_DISPATCHER = "main"
    handler.set_ev_cls = lambda *args, **kwargs: lambda function: function

    package("ryu.lib")
    module("ryu.lib.hub")
    packet = package("ryu.lib.packet")
    for packet_name in ("arp", "ethernet", "ether_types", "ipv4", "packet", "tcp", "udp"):
        setattr(packet, packet_name, module("ryu.lib.packet." + packet_name))

    package("ryu.ofproto")
    ofproto = module("ryu.ofproto.ofproto_v1_3")
    ofproto.OFP_VERSION = 4

    package("ryu.topology")
    topology_events = module("ryu.topology.event")
    topology_events.EventLinkAdd = type("EventLinkAdd", (), {})
    topology_events.EventLinkDelete = type("EventLinkDelete", (), {})
    topology_api = module("ryu.topology.api")
    topology_api.get_link = lambda *args, **kwargs: []
    topology_api.get_switch = lambda *args, **kwargs: []


if importlib.util.find_spec("ryu") is None:
    _install_minimal_ryu_stubs()

from controller.emergency_controller import (
    DEAD_DISPATCHER,
    MAIN_DISPATCHER,
    EmergencyRestController,
    EmergencySDNController,
)
from controller.fabric import FABRIC_LINKS, FABRIC_PORTS_BY_DPID, canonical_link
from controller.hybrid import HybridRoutingPolicy
from controller.routing import FlowPathSelector, build_weighted_graph


def _discovered_directions(omitted=()):
    omitted = set(omitted)
    return tuple(
        direction
        for src, src_port, dst, dst_port in FABRIC_LINKS
        for direction in (
            (src, src_port, dst, dst_port),
            (dst, dst_port, src, src_port),
        )
        if canonical_link(*direction) not in omitted
    )


class _Action:
    def __init__(self, kind, **values):
        self.kind = kind
        self.values = values


class _ActionParser:
    def OFPActionSetField(self, **values):
        return _Action("set_field", **values)

    def OFPActionSetQueue(self, queue_id):
        return _Action("set_queue", queue_id=queue_id)

    def OFPActionOutput(self, port):
        return _Action("output", port=port)

    def OFPInstructionActions(self, instruction_type, actions):
        return SimpleNamespace(instruction_type=instruction_type, actions=actions)

    def OFPFlowMod(self, **values):
        return SimpleNamespace(**values)

    def OFPMatch(self, **values):
        return values


class _Datapath:
    def __init__(self, dpid=1):
        self.id = dpid
        self.ofproto_parser = _ActionParser()
        self.ofproto = SimpleNamespace(OFPIT_APPLY_ACTIONS="apply-actions")

    def send_msg(self, message):
        raise AssertionError("unexpected direct send: %r" % (message,))


def _controller():
    controller = EmergencySDNController.__new__(EmergencySDNController)
    controller.datapaths = {dpid: object() for dpid in range(1, 7)}
    controller.switch_links = _discovered_directions()
    controller.port_status_known = defaultdict(set)
    for dpid, ports in FABRIC_PORTS_BY_DPID.items():
        controller.port_status_known[dpid].update(ports)
    controller.blocked_ports = defaultdict(set)
    controller.emergency_enabled = False
    controller.logger = logging.getLogger("routing-diagnostics-test")
    return controller


def _fresh_fabric_samples(controller, utilization, sample_time):
    return {
        (src, src_port): {"utilization": utilization, "time": sample_time}
        for src, src_port, _dst, _dst_port in controller.switch_links
    }


def _diagnostic_payload(log_record):
    return json.loads(log_record.split("ROUTING_DIAGNOSTIC ", 1)[1])


def _hybrid_controller():
    controller = _controller()
    controller.routing_algorithm = "hybrid"
    controller.STATS_MAX_AGE = 2
    controller.CONGESTION_WEIGHT = 10
    controller.DEFAULT_LINK_WEIGHT = 1
    controller.LINK_WEIGHTS = {}
    controller.hybrid_policy = HybridRoutingPolicy(.70, .10)
    controller.hybrid_last_decision = None
    controller.flow_path_selector = FlowPathSelector()
    controller.congestion_paths = {}
    controller.port_stats = _fresh_fabric_samples(controller, .1, 9.5)
    controller._weighted_network = lambda: build_weighted_graph(
        controller.datapaths,
        [
            (src, src_port, dst, dst_port, 1)
            for src, src_port, dst, dst_port in FABRIC_LINKS
        ],
    )
    return controller


class RoutingDiagnosticTests(unittest.TestCase):
    def test_datapath_state_change_without_id_is_ignored_safely(self):
        controller = _controller()
        original_datapaths = dict(controller.datapaths)
        controller._topology_changed = lambda *args, **kwargs: self.fail(
            "state change without an ID must not alter topology state"
        )
        event = SimpleNamespace(
            datapath=SimpleNamespace(id=None),
            state=DEAD_DISPATCHER,
        )

        with self.assertLogs("routing-diagnostics-test", level="WARNING") as captured:
            controller.datapath_state_change_handler(event)

        self.assertIn("without an ID", "\n".join(captured.output))
        self.assertEqual(controller.datapaths, original_datapaths)

    def test_main_state_change_without_id_is_ignored_safely(self):
        controller = _controller()
        controller._record_port_availability = lambda *args: self.fail(
            "datapath without an ID cannot update port inventory"
        )
        event = SimpleNamespace(
            datapath=SimpleNamespace(id=None, ports={}),
            state=MAIN_DISPATCHER,
        )

        with self.assertLogs("routing-diagnostics-test", level="WARNING"):
            controller.datapath_state_change_handler(event)


    def test_qos_disabled_forwarding_omits_dscp_and_queue_for_normal_and_emergency_flows(self):
        controller = _controller()
        controller.qos_enabled = False
        controller.port_queues = {(1, 7): {1, 2, 3}}
        controller._queue_warning_once = set()
        datapath = _Datapath()
        captured = []
        controller._queue_flow_mod = lambda dp, flow_mod, transaction=None: captured.append(
            (dp, flow_mod, transaction)
        )

        for priority, cookie, queue_id, dscp in (
            (controller.NORMAL_PRIORITY, controller.NORMAL_COOKIE, 2, 34),
            (controller.EMERGENCY_PRIORITY, controller.EMERGENCY_COOKIE, 1, 46),
        ):
            controller._add_flow(
                datapath, priority, {"in_port": 1}, 7, cookie,
                queue_id=queue_id, dscp=dscp,
            )

        self.assertEqual(len(captured), 2)
        for _dp, flow_mod, transaction in captured:
            self.assertIsNone(transaction)
            actions = flow_mod.instructions[0].actions
            self.assertEqual([action.kind for action in actions], ["output"])
            self.assertEqual(actions[0].values["port"], 7)

    def test_hybrid_ignores_hot_edge_outside_candidate_paths(self):
        controller = _hybrid_controller()
        destination_mac = "00:00:00:00:00:44"
        controller.host_locations = {destination_mac: (4, 1, "10.0.0.6")}
        controller.port_stats[(5, 4)] = {"utilization": .95, "time": 9.5}

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            rules, path, cost, path_count = controller._route_from_switch(
                1, 1, destination_mac, ("flow", 1)
            )

        self.assertFalse(controller.hybrid_policy.congestion_active)
        self.assertIn(path, ([1, 2, 4], [1, 3, 4]))
        self.assertEqual(path_count, 2)
        self.assertTrue(rules)
        self.assertEqual(
            controller.hybrid_last_decision["candidate_utilization"], .1
        )
        self.assertEqual(
            controller.hybrid_last_decision["fabric_max_utilization"], .95
        )

    def test_hybrid_hot_candidate_edge_enters_congestion_and_avoids_it(self):
        controller = _hybrid_controller()
        destination_mac = "00:00:00:00:00:66"
        controller.host_locations = {destination_mac: (6, 1, "10.0.0.8")}
        controller.port_stats[(1, 5)] = {"utilization": .9, "time": 9.5}
        controller.port_stats[(3, 4)] = {"utilization": .9, "time": 9.5}

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            rules, path, cost, path_count = controller._route_from_switch(
                1, 1, destination_mac, ("flow", 2)
            )

        self.assertTrue(controller.hybrid_policy.congestion_active)
        self.assertNotEqual(path, [1, 3, 6])
        self.assertEqual(path_count, 1)
        self.assertTrue(rules)
        self.assertEqual(
            controller.hybrid_last_decision["candidate_utilization"], .9
        )

    def test_hybrid_falls_back_when_unrelated_active_edge_sample_is_missing(self):
        controller = _hybrid_controller()
        destination_mac = "00:00:00:00:00:44"
        controller.host_locations = {destination_mac: (4, 1, "10.0.0.6")}
        del controller.port_stats[(5, 4)]

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            rules, path, cost, path_count = controller._route_from_switch(
                1, 1, destination_mac, ("flow", 3)
            )

        self.assertFalse(controller.hybrid_policy.congestion_active)
        self.assertIn(path, ([1, 2, 4], [1, 3, 4]))
        self.assertEqual(path_count, 2)
        self.assertTrue(rules)
        self.assertTrue(controller.hybrid_last_decision["fallback_used"])
        self.assertFalse(controller.hybrid_last_decision["stats_valid"])
        self.assertIsNone(controller.hybrid_last_decision["candidate_utilization"])

    def test_congestion_signature_tracks_only_fresh_fabric_egress_ports(self):
        controller = _controller()
        controller.STATS_MAX_AGE = 2
        controller.CONGESTION_THRESHOLD = .1
        controller._congestion_signature = {}
        controller.port_stats = _fresh_fabric_samples(controller, .2, 9.5)
        controller.port_stats[(1, 1)] = {"utilization": .99, "time": 9.5}
        invalidations = []
        controller._flush_normal_flows = lambda: invalidations.append(True)
        controller.congestion_paths = {"old": [1, 2]}

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            controller._maybe_invalidate_congestion_routes()

        expected = {
            (src, src_port)
            for src, src_port, _dst, _dst_port in controller.switch_links
        }
        self.assertEqual(set(controller._congestion_signature), expected)
        self.assertNotIn((1, 1), controller._congestion_signature)
        self.assertEqual(invalidations, [])
        self.assertEqual(controller.congestion_paths, {})

        controller.port_stats[(1, 1)]["utilization"] = .01
        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            controller._maybe_invalidate_congestion_routes()
        self.assertEqual(invalidations, [])
        self.assertEqual(controller.congestion_paths, {})

    def test_stale_fabric_measurement_clears_decision_cache_without_flushing_live_routes(self):
        controller = _controller()
        controller.STATS_MAX_AGE = 2
        controller.CONGESTION_THRESHOLD = .1
        controller._congestion_signature = {
            key: .2 for key in _fresh_fabric_samples(controller, .2, 9.5)
        }
        controller.port_stats = _fresh_fabric_samples(controller, .2, 9.5)
        stale_key = next(iter(controller._congestion_signature))
        controller.port_stats[stale_key]["time"] = 1
        invalidations = []
        controller._flush_normal_flows = lambda: invalidations.append(True)
        controller.congestion_paths = {"old": [1, 2]}

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            controller._maybe_invalidate_congestion_routes()

        self.assertEqual(invalidations, [])
        self.assertEqual(controller.congestion_paths, {})
        self.assertNotIn(stale_key, controller._congestion_signature)

    def test_read_only_runtime_status_reports_discovery_and_fresh_utilization(self):
        controller = _controller()
        controller.routing_algorithm = "hybrid"
        controller.qos_enabled = True
        controller.port_stats = _fresh_fabric_samples(controller, .72, 9.5)
        controller.STATS_MAX_AGE = 2
        controller.HYBRID_CONGESTION_THRESHOLD = .70
        controller.HYBRID_HYSTERESIS = .10
        controller.hybrid_policy = SimpleNamespace(congestion_active=True)
        controller.emergency_enabled = False

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            status = controller.runtime_status()

        self.assertEqual(status["routing_algorithm"], "hybrid")
        self.assertTrue(status["qos_enabled"])
        self.assertEqual(status["connected_switch_count"], 6)
        self.assertEqual(status["active_physical_links"], 9)
        self.assertEqual(status["active_directed_links"], 18)
        self.assertEqual(status["active_inter_switch_egress_ports"], 18)
        self.assertEqual(status["usable_utilization_ports"], 18)
        self.assertAlmostEqual(status["max_utilization"], .72)
        self.assertTrue(status["hybrid_congestion_active"])
        self.assertAlmostEqual(status["hybrid_exit_threshold"], .60)
        self.assertEqual(status["emergency_mode"], "OFF")

    def test_read_only_topology_rest_endpoint_returns_json_status(self):
        app = EmergencyRestController.__new__(EmergencyRestController)
        app.sdn_app = SimpleNamespace(runtime_status=lambda: {
            "routing_algorithm": "hybrid",
            "active_directed_links": 18,
            "hybrid_congestion_active": True,
        })
        response = app.topology_status(None)
        body = response.body.decode("utf-8") if isinstance(response.body, bytes) else response.body
        payload = json.loads(body)
        # Ryu normalizes an integer status to its HTTP reason string.
        self.assertIn(str(response.status), ("200", "200 OK"))
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(payload["active_directed_links"], 18)
        self.assertTrue(payload["hybrid_congestion_active"])

    def test_runtime_status_excludes_stale_utilization_samples(self):
        controller = _controller()
        controller.routing_algorithm = "congestion"
        controller.qos_enabled = True
        controller.port_stats = _fresh_fabric_samples(controller, .8, 1)
        controller.STATS_MAX_AGE = 2
        controller.HYBRID_CONGESTION_THRESHOLD = .70
        controller.HYBRID_HYSTERESIS = .10
        controller.hybrid_policy = SimpleNamespace(congestion_active=False)
        controller.emergency_enabled = False

        with patch("controller.emergency_controller.time.monotonic", return_value=10):
            status = controller.runtime_status()

        self.assertEqual(status["usable_utilization_ports"], 0)
        self.assertIsNone(status["max_utilization"])

    def test_weighted_network_logs_fabric_exclusion_reason_and_runtime_state(self):
        omitted_link = (1, 4, 2, 2)
        controller = _controller()
        controller.switch_links = _discovered_directions(
            omitted=(canonical_link(*omitted_link),)
        )
        controller.blocked_ports[4].add(2)

        with patch.object(controller, "_refresh_switch_links"), patch.object(
            controller, "_refresh_blocked_ports_from_topology"
        ), self.assertLogs(controller.logger, level="WARNING") as captured:
            controller._weighted_network()

        payload = _diagnostic_payload(captured.output[0])
        excluded = {
            tuple(item["link"]): item["reasons"]
            for item in payload["excluded_links"]
        }
        reasons = excluded[omitted_link]
        self.assertIn({"condition": "link_not_discovered"}, reasons)
        blocked_link_reasons = excluded[(2, 3, 4, 2)]
        self.assertIn({
            "condition": "port_in_blocked_ports",
            "switch": 4,
            "port": 2,
        }, blocked_link_reasons)
        self.assertEqual(payload["event"], "fabric_links_excluded")
        self.assertEqual(payload["runtime_state"]["connected_datapaths"], [1, 2, 3, 4, 5, 6])
        self.assertFalse(any(
            canonical_link(*link) == canonical_link(*omitted_link)
            for link in payload["runtime_state"]["discovered_switch_links"]
        ))
        self.assertEqual(payload["runtime_state"]["blocked_ports"]["4"], [2])
        self.assertEqual(payload["runtime_state"]["port_status_known"]["2"], [2, 3, 4])

    def test_normal_path_rejection_logs_exact_port_condition_and_mapping(self):
        controller = _controller()
        controller.datapaths = {2: object(), 4: object()}
        controller.port_status_known[2].update((1, 3))
        controller.port_status_known[4].update((1, 2))
        controller.blocked_ports[2].add(3)
        graph = {2: {4: 1}, 4: {2: 1}}
        link_ports = {(2, 4): (3, 2), (4, 2): (2, 3)}
        rules = [(2, 1, 3), (4, 2, 1)]
        controller._weighted_network = lambda: (graph, link_ports)

        with self.assertLogs(controller.logger, level="WARNING") as captured:
            available = controller._normal_path_is_available(rules)

        self.assertFalse(available)
        payload = _diagnostic_payload(captured.output[0])
        self.assertEqual(payload["event"], "normal_path_rejected")
        self.assertEqual(payload["validation_condition"], "port_blocked")
        self.assertEqual(payload["details"], {
            "switch": 2,
            "port": 3,
            "role": "egress",
            "route_rule": [2, 1, 3],
        })
        self.assertEqual(payload["route_rules"], [[2, 1, 3], [4, 2, 1]])
        self.assertEqual(payload["expected_link_port_mappings"][0]["ports"], [3, 2])
        self.assertEqual(payload["actual_link_port_mappings"][0]["ports"], [3, 2])
        self.assertEqual(payload["runtime_state"]["connected_datapaths"], [2, 4])
        self.assertEqual(payload["runtime_state"]["blocked_ports"]["2"], [3])

    def test_normal_path_rejection_logs_port_mapping_mismatch(self):
        controller = _controller()
        controller.datapaths = {2: object(), 4: object()}
        controller.port_status_known[2].update((1, 3))
        controller.port_status_known[4].update((1, 2))
        graph = {2: {4: 1}, 4: {2: 1}}
        link_ports = {(2, 4): (4, 2), (4, 2): (2, 4)}
        rules = [(2, 1, 3), (4, 2, 1)]
        controller._weighted_network = lambda: (graph, link_ports)

        with self.assertLogs(controller.logger, level="WARNING") as captured:
            available = controller._normal_path_is_available(rules)

        self.assertFalse(available)
        payload = _diagnostic_payload(captured.output[0])
        self.assertEqual(
            payload["validation_condition"], "link_port_mapping_mismatch"
        )
        self.assertEqual(payload["details"], {
            "switches": [2, 4],
            "expected_ports": [3, 2],
            "actual_ports": [4, 2],
        })
        self.assertEqual(payload["expected_link_port_mappings"][0]["ports"], [3, 2])
        self.assertEqual(payload["actual_link_port_mappings"][0]["ports"], [4, 2])


    def test_weighted_network_uses_cached_events_without_topology_rpc(self):
        controller = _controller()
        with patch.object(controller, "_refresh_switch_links", side_effect=AssertionError("synchronous link RPC")), patch.object(controller, "_refresh_blocked_ports_from_topology", side_effect=AssertionError("synchronous port RPC")):
            graph, ports = controller._weighted_network()
        self.assertIn(2, graph[1])
        self.assertEqual(ports[(1, 2)], (4, 2))

    def test_congestion_signature_preserves_installed_flow_records(self):
        controller = _controller()
        controller.STATS_MAX_AGE = 2
        controller.CONGESTION_THRESHOLD = .1
        controller._congestion_signature = {}
        controller.port_stats = _fresh_fabric_samples(controller, .8, 9.5)
        controller.normal_flow_records = {"active": {"path": (1, 2), "rules": []}}
        controller.congestion_paths = {"active": [1, 2]}
        with patch.object(controller, "_flush_normal_flows", side_effect=AssertionError("must not flush active flows")), patch("controller.emergency_controller.time.monotonic", return_value=10):
            controller._maybe_invalidate_congestion_routes()
        self.assertIn("active", controller.normal_flow_records)
        self.assertEqual(controller.congestion_paths, {})


if __name__ == "__main__":
    unittest.main()
