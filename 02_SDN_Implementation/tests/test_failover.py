"""Topology failure state and route recovery helper tests."""

import unittest
import tempfile
import re
from pathlib import Path
from types import SimpleNamespace

from controller.failures import (
    LinkRegistry,
    affected_flow_keys,
    cookie_delete_filter,
    controller_log_observation,
    invalidate_link_measurements,
    managed_fabric_status,
    pairwise_ping_summary,
    read_log_segment,
    topology_observation_ready,
    unavailable_topology_ports,
)
from controller.hybrid import HybridRoutingPolicy
from controller.qos import QUEUE_IDS, build_forward_actions
from controller.routing import (
    FlowPathSelector,
    build_weighted_graph,
    dijkstra_shortest_path,
    ecmp_shortest_paths,
    path_to_port_rules,
)


class ActionParser:
    class Action:
        def __init__(self, kind, value):
            self.kind, self.value = kind, value

    def OFPActionSetField(self, **kwargs):
        return self.Action("set_field", kwargs)

    def OFPActionSetQueue(self, queue_id):
        return self.Action("set_queue", queue_id)

    def OFPActionOutput(self, port):
        return self.Action("output", port)


class FailoverTests(unittest.TestCase):
    def setUp(self):
        self.links = [
            (1, 14, 2, 21, 1), (1, 15, 3, 32, 1),
            (3, 33, 4, 42, 1), (4, 43, 2, 22, 1),
        ]
        self.s1_s5_links = [
            (1, 4, 2, 2, 1),
            (2, 3, 4, 2, 1),
            (2, 4, 5, 2, 1),
            (1, 5, 3, 2, 1),
            (3, 3, 4, 3, 1),
            (4, 3, 5, 3, 1),
        ]

    def _graph(self, unavailable=()):
        return build_weighted_graph([1, 2, 3, 4], self.links, unavailable)

    def test_link_down_event_removes_both_directed_edge_records(self):
        registry = LinkRegistry()
        registry.add(self.links[0][:4])
        removed = registry.remove(self.links[0][:4])
        self.assertEqual(len(removed), 2)
        self.assertFalse(registry.links)

    def test_port_down_excludes_edge_and_invalidates_only_using_route(self):
        key = ("flow-through-port-14",)
        unaffected = ("unrelated-flow",)
        records = {
            key: {"path": (1, 2), "rules": [(1, 1, 14, None, 100), (2, 21, 1, None, 100)]},
            unaffected: {"path": (3, 4), "rules": [(3, 1, 33, None, 100), (4, 42, 1, None, 100)]},
        }
        self.assertEqual(affected_flow_keys(records, failed_ports={(1, 14)}), [key])
        graph, _ = self._graph({(1, 14)})
        self.assertNotIn(2, graph[1])

    def test_switch_disconnect_removes_incident_links(self):
        registry = LinkRegistry()
        for link in self.links:
            registry.add(link[:4])
        removed = registry.remove_switch(3)
        self.assertTrue(removed)
        self.assertTrue(all(3 not in (edge[0], edge[2]) for edge in registry.links))

    def test_alternate_path_selected_after_primary_failure(self):
        graph, _ = self._graph({(1, 14)})
        self.assertEqual(dijkstra_shortest_path(graph, 1, 2)[0], [1, 3, 4, 2])

    def test_no_route_uses_a_failed_link(self):
        graph, _ = build_weighted_graph([1, 2], [(1, 14, 2, 21, 1)], {(1, 14)})
        self.assertIsNone(dijkstra_shortest_path(graph, 1, 2))

    def test_confirmed_link_restoration_readds_edge(self):
        registry = LinkRegistry()
        link = self.links[0][:4]
        registry.add(link)
        registry.remove(link)
        self.assertFalse(registry.reconcile([link], {1, 2}))
        restored = registry.add(link, confirmed_event=True)
        self.assertEqual(len(restored), 2)

    def test_port_restoration_requires_a_discovered_link(self):
        registry = LinkRegistry()
        link = self.links[0][:4]
        registry.add(link)
        registry.remove_port(1, 14)
        self.assertFalse(registry.restore_port(1, 14, []))
        self.assertEqual(len(registry.restore_port(1, 14, [link])), 2)

    def test_s2_to_s5_uses_s2_port_four(self):
        graph, ports = build_weighted_graph(
            [1, 2, 3, 4, 5], self.s1_s5_links
        )
        self.assertIn(5, graph[2])
        self.assertEqual(ports[(2, 5)], (4, 2))

    def test_s1_s2_s5_route_uses_correct_per_switch_ports(self):
        graph, ports = build_weighted_graph(
            [1, 2, 3, 4, 5], self.s1_s5_links
        )
        path = dijkstra_shortest_path(graph, 1, 5)[0]
        self.assertEqual(path, [1, 2, 5])
        self.assertEqual(
            path_to_port_rules(path, ports, source_port=1, destination_port=1),
            [(1, 1, 4), (2, 2, 4), (5, 2, 1)],
        )

    def test_stp_blocked_s4_port_two_excludes_s2_s4_route(self):
        graph, ports = build_weighted_graph(
            [1, 2, 3, 4, 5],
            self.s1_s5_links,
            unavailable_ports={(4, 2)},
        )
        path = dijkstra_shortest_path(graph, 1, 5)[0]
        rules = path_to_port_rules(path, ports, source_port=1, destination_port=1)
        self.assertEqual(path, [1, 2, 5])
        self.assertNotIn((2, 4), ports)
        self.assertEqual(rules[1][2], 4)

    def test_link_restoration_rebuilds_route_with_restored_port_mapping(self):
        registry = LinkRegistry()
        for src, src_port, dst, dst_port, _weight in self.s1_s5_links:
            registry.add((src, src_port, dst, dst_port))

        restored_link = (1, 4, 2, 2)
        registry.remove(restored_link)
        failed_graph, _ = build_weighted_graph(
            [1, 2, 3, 4, 5],
            [
                (src, src_port, dst, dst_port, 1)
                for src, src_port, dst, dst_port in registry.links
            ],
            unavailable_ports={(4, 2)},
        )
        self.assertEqual(
            dijkstra_shortest_path(failed_graph, 1, 5)[0], [1, 3, 4, 5]
        )

        restored = registry.add(restored_link, confirmed_event=True)
        self.assertEqual(len(restored), 2)
        restored_graph, restored_ports = build_weighted_graph(
            [1, 2, 3, 4, 5],
            [
                (src, src_port, dst, dst_port, 1)
                for src, src_port, dst, dst_port in registry.links
            ],
            unavailable_ports={(4, 2)},
        )
        path = dijkstra_shortest_path(restored_graph, 1, 5)[0]
        self.assertEqual(path, [1, 2, 5])
        self.assertEqual(restored_ports[(2, 5)], (4, 2))

    def test_failed_link_invalidates_a_route_that_uses_it(self):
        flow_key = ("h1", "srv1", "icmp")
        records = {
            flow_key: {
                "path": (1, 2, 5),
                "rules": [
                    (1, 1, 4, None, 100),
                    (2, 2, 4, None, 100),
                    (5, 2, 1, None, 100),
                ],
            }
        }
        self.assertEqual(
            affected_flow_keys(records, failed_edges={(1, 2)}),
            [flow_key],
        )

    def test_ecmp_recalculates_after_equal_cost_path_failure(self):
        links = [(1, 11, 2, 21, 1), (2, 22, 4, 41, 1),
                 (1, 12, 3, 31, 1), (3, 32, 4, 42, 1)]
        graph, _ = build_weighted_graph([1, 2, 3, 4], links)
        self.assertEqual(len(ecmp_shortest_paths(graph, 1, 4)[0]), 2)
        graph, _ = build_weighted_graph([1, 2, 3, 4], links, {(1, 11)})
        self.assertEqual(ecmp_shortest_paths(graph, 1, 4)[0], [[1, 3, 4]])

    def test_congestion_statistics_are_cleared_for_changed_ports(self):
        samples, baselines, signature = {(1, 14): {"utilization": .8}}, {(1, 14): 10}, {(1, 14): .8}
        invalidate_link_measurements(samples, baselines, signature, {(1, 14)})
        self.assertFalse(samples)
        self.assertFalse(baselines)
        self.assertFalse(signature)

    def test_hybrid_decision_uses_updated_path_count(self):
        policy = HybridRoutingPolicy(.7, .1)
        self.assertEqual(policy.select(2, .2, True)[0], "ecmp")
        graph, _ = self._graph({(1, 14)})
        path_count = len(ecmp_shortest_paths(graph, 1, 2)[0])
        self.assertEqual(policy.select(path_count, .2, True)[0], "dijkstra")

    def test_emergency_route_helper_selects_alternate_after_failure(self):
        graph, ports = self._graph({(1, 14)})
        path = dijkstra_shortest_path(graph, 1, 2)[0]
        self.assertEqual(path, [1, 3, 4, 2])
        rules = path_to_port_rules(path, ports, source_port=2, destination_port=1)
        self.assertEqual([rule[0] for rule in rules], path)

    def test_emergency_off_cookie_selection_does_not_select_normal_cookie(self):
        emergency_cookie, normal_cookie = 0xD15A57E, 0xD15A5701
        selected_cookie, cookie_mask = cookie_delete_filter(emergency_cookie)
        candidates = (emergency_cookie, normal_cookie, 0)
        matched = [cookie for cookie in candidates if cookie & cookie_mask == selected_cookie]
        self.assertEqual(matched, [emergency_cookie])

    def test_qos_actions_remain_well_formed_after_reroute(self):
        graph, ports = self._graph({(1, 14)})
        path = dijkstra_shortest_path(graph, 1, 2)[0]
        rules = path_to_port_rules(path, ports, 1, 1)
        actions = ActionParser()
        first_hop = build_forward_actions(actions, rules[0][2], QUEUE_IDS["rescue"], 34)
        self.assertEqual([action.kind for action in first_hop], ["set_field", "set_queue", "output"])
        self.assertEqual(first_hop[-1].value, rules[0][2])

    def test_no_alternate_path_is_reported_as_unreachable(self):
        registry = LinkRegistry()
        only_link = (1, 14, 2, 21)
        registry.add(only_link)
        registry.remove(only_link)
        graph, _ = build_weighted_graph(
            [1, 2], [(src, src_port, dst, dst_port, 1) for src, src_port, dst, dst_port in registry.links]
        )
        self.assertIsNone(dijkstra_shortest_path(graph, 1, 2))

    def test_empty_or_partial_discovery_does_not_erase_confirmed_links(self):
        registry = LinkRegistry()
        link = self.links[0][:4]
        registry.add(link)
        self.assertFalse(registry.reconcile([], {1, 2}))
        self.assertEqual(len(registry.links), 2)

    def test_runtime_topology_observation_requires_all_switches_and_fabric_edges(self):
        self.assertTrue(topology_observation_ready(18, {1, 2, 3, 4, 5, 6}, 6, 18))
        self.assertFalse(topology_observation_ready(16, {1, 2, 3, 4, 5, 6}, 6, 18))
        self.assertFalse(topology_observation_ready(18, {1, 2, 3, 4, 5}, 6, 18))

    def test_topology_stp_blocks_are_not_hidden_by_known_port_status(self):
        ports = [
            SimpleNamespace(port_no=14, _state=0b10, _config=0),
            SimpleNamespace(port_no=15, _state=0b1, _config=0),
            SimpleNamespace(port_no=16, _state=0, _config=0b1),
            SimpleNamespace(port_no=17, _state=0, _config=0),
        ]
        self.assertEqual(
            unavailable_topology_ports(ports, 0b11, 0b1),
            {14, 15, 16},
        )

    def test_managed_fabric_recovery_validates_live_links_and_disabled_stp(self):
        names = {1: "s1", 2: "s2", 3: "s3", 4: "s4", 5: "s5", 6: "s6"}
        physical_links = [
            (1, 4, 2, 2), (1, 5, 3, 2), (2, 3, 4, 2),
            (3, 3, 4, 3), (2, 4, 5, 2), (3, 4, 6, 2),
            (4, 4, 5, 3), (4, 5, 6, 3), (5, 4, 6, 4),
        ]
        links = [
            {
                "node1": names[src], "intf1": "%s-eth%d" % (names[src], src_port),
                "intf1_up": True,
                "node2": names[dst], "intf2": "%s-eth%d" % (names[dst], dst_port),
                "intf2_up": True,
            }
            for src, src_port, dst, dst_port in physical_links
        ]
        enabled = {name: False for name in names.values()}
        states = {
            intf: {"stp_state": "disabled"}
            for link in links for intf in (link["intf1"], link["intf2"])
        }
        status = managed_fabric_status(
            names.values(), links, enabled, states
        )
        self.assertTrue(status["ready"], status["reasons"])

        links[0]["intf1_up"] = False
        links[0]["intf2_up"] = False
        failed = managed_fabric_status(
            names.values(),
            links,
            enabled,
            states,
            expected_down_links=(("s1-eth4", "s2-eth2"),),
        )
        self.assertTrue(failed["ready"], failed["reasons"])

        enabled["s3"] = True
        unsafe = managed_fabric_status(names.values(), links, enabled, states)
        self.assertFalse(unsafe["ready"])
        self.assertTrue(any("enabled on s3" in reason for reason in unsafe["reasons"]))

    def test_pairwise_ping_summary_uses_exact_failed_pairs(self):
        results = [
            {"src": "h1", "dst": "h2", "sent": 1, "received": 1},
            {"src": "h2", "dst": "h1", "sent": 1, "received": 0},
            {"src": "h2", "dst": "srv2", "sent": 1, "received": 0},
        ]
        summary = pairwise_ping_summary(results)
        self.assertEqual(summary["transmitted"], 3)
        self.assertEqual(summary["received"], 1)
        self.assertEqual(summary["loss_percent"], 200.0 / 3.0)
        self.assertEqual(summary["pair_failures"], 2)
        self.assertEqual(
            summary["failed_pairs"],
            [{"src": "h2", "dst": "h1"}, {"src": "h2", "dst": "srv2"}],
        )

    def test_log_segment_excludes_pre_probe_content(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "ryu.log"
            content = "old switch connection\nnew probe event\n"
            log_path.write_text(content, encoding="utf-8")
            raw = log_path.read_bytes()
            offset = raw.find(b"\n") + 1
            segment = read_log_segment(log_path, offset).replace("\r\n", "\n")
            self.assertEqual(segment, "new probe event\n")

    def test_controller_log_observation_import_and_probe_scoped_behavior(self):
        switch_re = re.compile(r"Switch ([0-9a-f]+) connected using OpenFlow 1\.3")
        full = (
            "Switch 0000000000000001 connected using OpenFlow 1.3\n"
            "active_directed_links=10\n"
        )
        segment = "Topology change reason=link delete/failure active_directed_links=8\n"
        observation = controller_log_observation(full, segment, switch_re)
        self.assertEqual(observation["connected_switches"], ["0000000000000001"])
        self.assertEqual(observation["active_directed_links"], 8)
        self.assertEqual(observation["topology_events"], [
            "Topology change reason=link delete/failure active_directed_links=8"
        ])

    def test_unaffected_flow_selection_is_retained(self):
        selector = FlowPathSelector()
        paths = [[1, 2, 4], [1, 3, 4]]
        flow = ("keep", 1)
        original = selector.select(paths, flow)
        selector.forget(("failed", 2))
        self.assertEqual(selector.select(paths, flow), original)


if __name__ == "__main__":
    unittest.main()
