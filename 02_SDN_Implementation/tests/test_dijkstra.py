"""Unit tests for the controller's standalone routing helpers."""

import unittest

from controller.routing import dijkstra_shortest_path, path_to_port_rules


class DijkstraTests(unittest.TestCase):
    def test_simple_shortest_path(self):
        graph = {
            "s1": {"s2": 1},
            "s2": {"s1": 1, "s3": 1},
            "s3": {"s2": 1},
        }
        self.assertEqual(
            dijkstra_shortest_path(graph, "s1", "s3"),
            (["s1", "s2", "s3"], 2),
        )

    def test_alternative_paths_choose_lower_cost(self):
        graph = {
            1: {2: 2, 3: 1},
            2: {1: 2, 4: 2},
            3: {1: 1, 4: 8},
            4: {2: 2, 3: 8},
        }
        self.assertEqual(dijkstra_shortest_path(graph, 1, 4), ([1, 2, 4], 4))

    def test_disconnected_destination_returns_none(self):
        graph = {1: {2: 1}, 2: {1: 1}, 3: {}}
        self.assertIsNone(dijkstra_shortest_path(graph, 1, 3))

    def test_link_failure_changes_shortest_path(self):
        graph = {
            1: {2: 1, 3: 5},
            2: {1: 1, 4: 1},
            3: {1: 5, 4: 1},
            4: {2: 1, 3: 1},
        }
        self.assertEqual(dijkstra_shortest_path(graph, 1, 4), ([1, 2, 4], 2))
        del graph[1][2]
        del graph[2][1]
        self.assertEqual(dijkstra_shortest_path(graph, 1, 4), ([1, 3, 4], 6))

    def test_equal_cost_tie_break_is_deterministic(self):
        graph = {
            "s1": {"s2": 1, "s3": 1},
            "s2": {"s1": 1, "s4": 1},
            "s3": {"s1": 1, "s4": 1},
            "s4": {"s2": 1, "s3": 1},
        }
        expected = (["s1", "s2", "s4"], 2)
        self.assertEqual(dijkstra_shortest_path(graph, "s1", "s4"), expected)
        self.assertEqual(dijkstra_shortest_path(graph, "s1", "s4"), expected)

    def test_route_to_port_mapping_across_switches(self):
        links = {
            (1, 2): (4, 2),
            (2, 1): (2, 4),
            (2, 4): (3, 2),
            (4, 2): (2, 3),
        }
        self.assertEqual(
            path_to_port_rules([1, 2, 4], links, source_port=1, destination_port=1),
            [(1, 1, 4), (2, 2, 3), (4, 2, 1)],
        )

    def test_route_to_port_mapping_on_one_switch(self):
        self.assertEqual(
            path_to_port_rules([1], {}, source_port=2, destination_port=1),
            [(1, 2, 1)],
        )

    def test_negative_link_weight_is_rejected(self):
        with self.assertRaises(ValueError):
            dijkstra_shortest_path({1: {2: -1}, 2: {}}, 1, 2)


if __name__ == "__main__":
    unittest.main()
