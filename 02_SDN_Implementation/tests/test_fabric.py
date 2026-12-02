"""Tests for full-fabric route eligibility and alternate-path selection."""

import unittest

from controller.congestion import congestion_weighted_graph
from controller.fabric import (
    FABRIC_LINKS,
    FABRIC_PORTS_BY_DPID,
    HOST_PORTS_BY_DPID,
    usable_fabric_links,
)
from controller.routing import (
    FlowPathSelector,
    build_weighted_graph,
    dijkstra_shortest_path,
    ecmp_shortest_paths,
    path_to_port_rules,
)


CONNECTED_SWITCHES = set(range(1, 7))
DISCOVERED_LINKS = tuple(
    direction
    for src, src_port, dst, dst_port in FABRIC_LINKS
    for direction in (
        (src, src_port, dst, dst_port),
        (dst, dst_port, src, src_port),
    )
)
KNOWN_PORTS = {
    (dpid, port)
    for dpid, ports in FABRIC_PORTS_BY_DPID.items()
    for port in ports
} | {
    (dpid, port)
    for dpid, ports in HOST_PORTS_BY_DPID.items()
    for port in ports
}


def graph_from(discovered=DISCOVERED_LINKS, known=KNOWN_PORTS, unavailable=()):
    usable = usable_fabric_links(
        discovered, CONNECTED_SWITCHES, known, unavailable
    )
    return build_weighted_graph(
        CONNECTED_SWITCHES,
        [(*link, 1) for link in usable],
    )


class FabricRoutingTests(unittest.TestCase):
    def test_full_configured_mesh_provides_equal_cost_paths_for_s2_to_s6(self):
        self.assertEqual(len(FABRIC_LINKS), 9)
        graph, ports = graph_from()
        paths, cost = ecmp_shortest_paths(graph, 2, 6)
        self.assertEqual(paths, [[2, 4, 6], [2, 5, 6]])
        self.assertEqual(cost, 2)
        self.assertEqual(ports[(2, 4)], (3, 2))
        self.assertEqual(ports[(2, 5)], (4, 2))

    def test_s2_to_s6_ecmp_spreads_sticks_and_recalculates_after_path_failure(self):
        graph, ports = graph_from()
        paths, cost = ecmp_shortest_paths(graph, 2, 6)
        self.assertEqual(paths, [[2, 4, 6], [2, 5, 6]])
        self.assertEqual(cost, 2)

        flow_keys = (
            ("ipv4", "h2-mac", "srv2-mac", "10.0.0.4", "10.0.0.8",
             17, "udp", 41000, 9000),
            ("ipv4", "h2-mac", "srv2-mac", "10.0.0.4", "10.0.0.8",
             17, "udp", 41001, 9000),
        )
        selector = FlowPathSelector()
        selected = [selector.select(paths, flow_key) for flow_key in flow_keys]
        self.assertNotEqual(selected[0], selected[1])
        self.assertEqual(selector.select(paths, flow_keys[0]), selected[0])
        first_hop_rules = [
            path_to_port_rules(path, ports, source_port=1, destination_port=1)[0]
            for path in selected
        ]
        self.assertEqual({rule[0] for rule in first_hop_rules}, {2})
        self.assertEqual({rule[2] for rule in first_hop_rules}, {3, 4})

        failed_egress = ports[(2, selected[0][1])][0]
        surviving_graph, _ = graph_from(unavailable={(2, failed_egress)})
        surviving_paths, _ = ecmp_shortest_paths(surviving_graph, 2, 6)
        self.assertEqual(surviving_paths, [selected[1]])
        self.assertEqual(
            selector.select(surviving_paths, flow_keys[0]), surviving_paths[0]
        )
        self.assertTrue(all(
            right in surviving_graph.get(left, {})
            for left, right in zip(surviving_paths[0], surviving_paths[0][1:])
        ))

    def test_known_unicast_rule_ports_follow_selected_full_mesh_path(self):
        graph, ports = graph_from()
        path = [2, 5, 6]
        self.assertEqual(
            path_to_port_rules(path, ports, source_port=1, destination_port=1),
            [(2, 1, 4), (5, 2, 4), (6, 4, 1)],
        )
        self.assertTrue(all(
            right in graph.get(left, {})
            for left, right in zip(path, path[1:])
        ))

    def test_congestion_selects_less_loaded_equal_cost_path(self):
        graph, _ = graph_from()
        metrics = {
            (src, dst): {"base_cost": 1, "utilization": 0.1}
            for src, neighbors in graph.items()
            for dst in neighbors
        }
        for edge in ((2, 4), (4, 2), (4, 6), (6, 4)):
            metrics[edge]["utilization"] = 0.95

        weighted = congestion_weighted_graph(graph, metrics)
        route = dijkstra_shortest_path(weighted, 2, 6)
        self.assertEqual(route[0], [2, 5, 6])

    def test_physically_down_or_unconfirmed_link_is_excluded(self):
        failed_port_graph, _ = graph_from(unavailable={(2, 3)})
        self.assertNotIn(4, failed_port_graph[2])
        self.assertEqual(
            dijkstra_shortest_path(failed_port_graph, 2, 6)[0],
            [2, 5, 6],
        )

        unknown_peer_graph, _ = graph_from(known=KNOWN_PORTS - {(4, 2)})
        self.assertNotIn(2, unknown_peer_graph[4])

    def test_discovery_cannot_admit_an_unconfigured_or_disconnected_link(self):
        unexpected = (1, 6, 6, 5)
        usable = usable_fabric_links(
            DISCOVERED_LINKS + (unexpected,),
            CONNECTED_SWITCHES - {6},
            KNOWN_PORTS,
            (),
        )
        expected = tuple(
            link for link in FABRIC_LINKS if 6 not in (link[0], link[2])
        )
        self.assertEqual(usable, expected)


if __name__ == "__main__":
    unittest.main()
