"""Tests for loop-free controller-managed broadcast and unknown unicast."""

import unittest
from collections import deque

from controller.broadcast import (
    broadcast_output_ports,
    is_bum_traffic,
    spanning_forest_edges,
)
from controller.fabric import (
    FABRIC_LINKS,
    HOST_PORTS_BY_DPID,
)
from controller.routing import build_weighted_graph


class ManagedBroadcastTests(unittest.TestCase):
    def setUp(self):
        self.graph, self.link_ports = build_weighted_graph(
            range(1, 7),
            [(*link, 1) for link in FABRIC_LINKS],
        )
        self.tree_edges = spanning_forest_edges(self.graph)

    def test_broadcast_and_unknown_unicast_use_managed_flood_path(self):
        self.assertTrue(is_bum_traffic("ff:ff:ff:ff:ff:ff", True))
        self.assertTrue(is_bum_traffic("01:00:5e:00:00:01", True))
        self.assertTrue(is_bum_traffic("00:00:00:00:00:08", False))
        self.assertFalse(is_bum_traffic("00:00:00:00:00:08", True))

    def test_spanning_forest_broadcast_delivers_once_without_switch_loops(self):
        self.assertEqual(len(self.tree_edges), 5)
        for source_switch, source_port in (
            (dpid, ports[0]) for dpid, ports in HOST_PORTS_BY_DPID.items()
        ):
            pending = deque([(source_switch, source_port)])
            visited_switches = []
            host_deliveries = []
            while pending:
                dpid, ingress_port = pending.popleft()
                self.assertNotIn(dpid, visited_switches, "broadcast revisited a switch")
                visited_switches.append(dpid)
                outputs = broadcast_output_ports(
                    dpid,
                    ingress_port,
                    self.tree_edges,
                    self.link_ports,
                    HOST_PORTS_BY_DPID[dpid],
                )
                self.assertNotIn(ingress_port, outputs)
                for port in outputs:
                    if port in HOST_PORTS_BY_DPID[dpid]:
                        host_deliveries.append((dpid, port))
                        continue
                    neighbor = next(
                        neighbor
                        for neighbor in self.graph[dpid]
                        if self.link_ports[(dpid, neighbor)][0] == port
                    )
                    neighbor_ingress = self.link_ports[(neighbor, dpid)][0]
                    pending.append((neighbor, neighbor_ingress))

            expected_hosts = {
                (dpid, port)
                for dpid, ports in HOST_PORTS_BY_DPID.items()
                for port in ports
                if (dpid, port) != (source_switch, source_port)
            }
            self.assertEqual(set(host_deliveries), expected_hosts)
            self.assertEqual(len(host_deliveries), len(expected_hosts))
            self.assertEqual(set(visited_switches), set(range(1, 7)))

    def test_broadcast_tree_never_uses_an_unavailable_fabric_port(self):
        unavailable = (2, 3)
        graph, ports = build_weighted_graph(
            range(1, 7),
            [(*link, 1) for link in FABRIC_LINKS],
            unavailable_ports={unavailable},
        )
        tree_edges = spanning_forest_edges(graph)
        self.assertTrue(all(
            (src, dst) != (2, 4) and (src, dst) != (4, 2)
            for src, dst in tree_edges
        ))
        outputs = broadcast_output_ports(2, 1, tree_edges, ports, (1,))
        self.assertNotIn(3, outputs)
        self.assertNotIn(1, outputs)
        self.assertIn(4, outputs)


if __name__ == "__main__":
    unittest.main()
