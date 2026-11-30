"""ECMP shortest-path enumeration, affinity, and port mapping tests."""

import unittest

from controller.routing import (
    FlowPathSelector,
    build_weighted_graph,
    ecmp_shortest_paths,
    path_to_port_rules,
    select_ecmp_route,
)


class EcmpTests(unittest.TestCase):
    def test_exactly_one_shortest_path(self):
        graph = {1: {2: 1}, 2: {1: 1, 3: 1}, 3: {2: 1, 4: 1}, 4: {3: 1}}
        self.assertEqual(ecmp_shortest_paths(graph, 1, 4), ([[1, 2, 3, 4]], 3))

    def test_two_equal_cost_shortest_paths(self):
        graph = {
            1: {2: 1, 3: 1},
            2: {1: 1, 4: 1},
            3: {1: 1, 4: 1},
            4: {2: 1, 3: 1},
        }
        paths, cost = ecmp_shortest_paths(graph, 1, 4)
        self.assertEqual(paths, [[1, 2, 4], [1, 3, 4]])
        self.assertEqual(cost, 2)
        for path in paths:
            self.assertEqual(len(path), len(set(path)))
            self.assertTrue(all(dst in graph[src] for src, dst in zip(path, path[1:])))

    def test_three_equal_cost_shortest_paths(self):
        graph = {
            1: {2: 1, 3: 1, 4: 1},
            2: {1: 1, 5: 1},
            3: {1: 1, 5: 1},
            4: {1: 1, 5: 1},
            5: {2: 1, 3: 1, 4: 1},
        }
        paths, cost = ecmp_shortest_paths(graph, 1, 5)
        self.assertEqual(paths, [[1, 2, 5], [1, 3, 5], [1, 4, 5]])
        self.assertEqual(cost, 2)

    def test_longer_path_is_not_included(self):
        graph = {
            1: {2: 1, 3: 1},
            2: {1: 1, 4: 1},
            3: {1: 1, 4: 5},
            4: {2: 1, 3: 5},
        }
        paths, cost = ecmp_shortest_paths(graph, 1, 4)
        self.assertEqual(paths, [[1, 2, 4]])
        self.assertEqual(cost, 2)

    def test_disconnected_destination(self):
        graph = {1: {2: 1}, 2: {1: 1}, 3: {}}
        self.assertIsNone(ecmp_shortest_paths(graph, 1, 3))

    def test_link_failure_removes_equal_cost_path(self):
        graph = {
            1: {2: 1, 3: 1},
            2: {1: 1, 4: 1},
            3: {1: 1, 4: 1},
            4: {2: 1, 3: 1},
        }
        initial_paths, _ = ecmp_shortest_paths(graph, 1, 4)
        self.assertEqual(len(initial_paths), 2)
        selector = FlowPathSelector()
        selector.select(initial_paths, "pinned-flow")
        del graph[1][2]
        del graph[2][1]
        paths, cost = ecmp_shortest_paths(graph, 1, 4)
        self.assertEqual(paths, [[1, 3, 4]])
        self.assertEqual(cost, 2)
        self.assertEqual(selector.select(paths, "pinned-flow"), [1, 3, 4])

    def test_flow_selection_is_deterministic_and_sticky(self):
        paths = [[1, 2, 4], [1, 3, 4]]
        first = FlowPathSelector()
        second = FlowPathSelector()
        flows = [("10.0.0.1", "10.0.0.4", 17, port, 5001) for port in range(5000, 5010)]
        assignments_a = [first.select(paths, flow) for flow in flows]
        assignments_b = [second.select(paths, flow) for flow in flows]
        self.assertEqual(assignments_a, assignments_b)
        self.assertEqual(first.select(paths, flows[0]), assignments_a[0])

    def test_selected_ecmp_route_carries_shortest_cost(self):
        paths = [[1, 2, 4], [1, 3, 4]]
        selector = FlowPathSelector()
        selected_path, selected_cost = select_ecmp_route(
            paths, 2.5, selector, ("udp", 1000, 5001)
        )
        self.assertIn(selected_path, paths)
        self.assertEqual(selected_cost, 2.5)

    def test_distinct_flows_are_distributed_across_equal_paths(self):
        paths = [[1, 2, 4], [1, 3, 4], [1, 5, 4]]
        selector = FlowPathSelector()
        selected = [
            tuple(selector.select(paths, ("flow", index)))
            for index in range(9)
        ]
        self.assertEqual(set(selected), {tuple(path) for path in paths})
        self.assertEqual(
            sorted(selector.path_loads[path] for path in map(tuple, paths)),
            [3, 3, 3],
        )

    def test_every_selected_path_maps_to_correct_output_ports(self):
        link_records = [
            (1, 11, 2, 21, 1),
            (2, 22, 4, 41, 1),
            (1, 12, 3, 31, 1),
            (3, 32, 4, 42, 1),
            (1, 13, 5, 51, 1),
            (5, 52, 4, 43, 1),
        ]
        graph, port_map = build_weighted_graph([1, 2, 3, 4, 5], link_records)
        paths, _ = ecmp_shortest_paths(graph, 1, 4)
        expected_first_ports = {2: 11, 3: 12, 5: 13}
        for path in paths:
            rules = path_to_port_rules(path, port_map, source_port=1, destination_port=1)
            self.assertEqual(rules[0][2], expected_first_ports[path[1]])
            self.assertEqual(rules[-1][2], 1)
            self.assertEqual(len(rules), len(path))

    def test_down_and_blocked_ports_are_excluded_from_paths(self):
        links = [
            (1, 11, 2, 21, 1),
            (2, 22, 4, 41, 1),
            (1, 12, 3, 31, 1),
            (3, 32, 4, 42, 1),
            (1, 13, 5, 51, 1),
            (5, 52, 4, 43, 1),
        ]
        graph, port_map = build_weighted_graph(
            [1, 2, 3, 4, 5],
            links,
            unavailable_ports={(1, 11), (5, 52)},
        )
        paths, _ = ecmp_shortest_paths(graph, 1, 4)
        self.assertEqual(paths, [[1, 3, 4]])
        self.assertNotIn((1, 2), port_map)
        self.assertNotIn((5, 4), port_map)
        self.assertTrue(all(2 not in path and 5 not in path for path in paths))

    def test_stp_forwarding_tree_has_only_one_path_between_switches(self):
        forwarding_tree = [
            (1, 14, 2, 21, 1),
            (2, 23, 4, 42, 1),
            (3, 33, 4, 43, 1),
            (2, 24, 5, 52, 1),
            (5, 54, 6, 64, 1),
        ]
        graph, _ = build_weighted_graph(range(1, 7), forwarding_tree)
        paths, cost = ecmp_shortest_paths(graph, 1, 6)
        self.assertEqual(paths, [[1, 2, 5, 6]])
        self.assertEqual(cost, 3)


if __name__ == "__main__":
    unittest.main()
