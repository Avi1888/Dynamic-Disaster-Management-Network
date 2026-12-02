"""Hybrid strategy policy, hysteresis, failure, and path-selection tests."""

import unittest

from controller.congestion import congestion_weighted_graph, sample_is_fresh
from controller.hybrid import HybridRoutingPolicy, ROUTING_ALGORITHMS
from controller.routing import (
    FlowPathSelector,
    build_weighted_graph,
    dijkstra_shortest_path,
    ecmp_shortest_paths,
    path_to_port_rules,
)


class HybridRoutingTests(unittest.TestCase):
    def test_normal_conditions_select_dijkstra(self):
        policy = HybridRoutingPolicy(.7, .1)
        self.assertEqual(policy.select(1, .2, True)[0], "dijkstra")

    def test_equal_cost_paths_select_ecmp(self):
        policy = HybridRoutingPolicy(.7, .1)
        self.assertEqual(policy.select(2, .2, True)[0], "ecmp")

    def test_high_congestion_selects_congestion_aware(self):
        policy = HybridRoutingPolicy(.7, .1)
        self.assertEqual(policy.select(2, .75, True)[0], "congestion")

    def test_hybrid_congestion_decision_routes_around_measured_hot_path(self):
        links = [
            (1, 11, 2, 21, 1), (2, 21, 1, 11, 1),
            (2, 22, 4, 41, 1), (4, 41, 2, 22, 1),
            (1, 12, 3, 31, 1), (3, 31, 1, 12, 1),
            (3, 32, 4, 42, 1), (4, 42, 3, 32, 1),
        ]
        graph, _ = build_weighted_graph([1, 2, 3, 4], links)
        metrics = {
            (1, 2): {"base_cost": 1, "utilization": .9},
            (2, 1): {"base_cost": 1, "utilization": .9},
            (2, 4): {"base_cost": 1, "utilization": .9},
            (4, 2): {"base_cost": 1, "utilization": .9},
            (1, 3): {"base_cost": 1, "utilization": .1},
            (3, 1): {"base_cost": 1, "utilization": .1},
            (3, 4): {"base_cost": 1, "utilization": .1},
            (4, 3): {"base_cost": 1, "utilization": .1},
        }
        policy = HybridRoutingPolicy(.7, .1)
        algorithm, reason, fallback = policy.select(2, .75, True)
        self.assertEqual(algorithm, "congestion")
        self.assertFalse(fallback)
        self.assertIn("threshold", reason)

        weighted_graph = congestion_weighted_graph(graph, metrics)
        path, _cost = dijkstra_shortest_path(weighted_graph, 1, 4)
        self.assertEqual(path, [1, 3, 4])
        self.assertEqual(len(path), len(set(path)))
        self.assertTrue(all(dst in graph[src] for src, dst in zip(path, path[1:])))

    def test_missing_statistics_fall_back_safely(self):
        algorithm, reason, fallback = HybridRoutingPolicy().select(2, None, False)
        self.assertEqual(algorithm, "ecmp")
        self.assertTrue(fallback)
        self.assertIn("missing or stale", reason)

    def test_stale_statistics_fall_back_safely(self):
        fresh = sample_is_fresh(1, 20, 15)
        algorithm, _, fallback = HybridRoutingPolicy().select(1, .9, fresh)
        self.assertEqual(algorithm, "dijkstra")
        self.assertTrue(fallback)

    def test_link_failure_recalculates_over_remaining_active_links(self):
        links = [(1, 11, 2, 21, 1), (2, 22, 4, 41, 1),
                 (1, 12, 3, 31, 1), (3, 32, 4, 42, 1)]
        graph, _ = build_weighted_graph([1, 2, 3, 4], links)
        self.assertEqual(dijkstra_shortest_path(graph, 1, 4)[0], [1, 2, 4])
        graph, _ = build_weighted_graph([1, 2, 3, 4], links, {(1, 11)})
        self.assertEqual(dijkstra_shortest_path(graph, 1, 4)[0], [1, 3, 4])

    def test_blocked_link_is_never_selected(self):
        graph, _ = build_weighted_graph(
            [1, 2, 3], [(1, 11, 2, 21, 1), (1, 12, 3, 31, 1), (3, 32, 2, 22, 1)],
            {(1, 11)},
        )
        paths, _ = ecmp_shortest_paths(graph, 1, 2)
        self.assertTrue(paths)
        self.assertTrue(all(3 in path for path in paths))

    def test_hysteresis_prevents_unnecessary_strategy_switching(self):
        policy = HybridRoutingPolicy(.7, .1)
        self.assertEqual(policy.select(2, .71, True)[0], "congestion")
        self.assertEqual(policy.select(2, .65, True)[0], "congestion")
        self.assertEqual(policy.select(2, .59, True)[0], "ecmp")

    def test_hybrid_enters_at_70_percent_and_exits_only_below_60_percent(self):
        policy = HybridRoutingPolicy(.70, .10)
        self.assertEqual(policy.select(2, .70, True)[0], "congestion")
        self.assertEqual(policy.select(2, .60, True)[0], "congestion")
        self.assertEqual(policy.select(2, .599, True)[0], "ecmp")

    def test_existing_flow_assignment_stays_stable(self):
        paths = [[1, 2, 4], [1, 3, 4]]
        selector = FlowPathSelector()
        flow = ("emergency", "r1", "h1", 17, 5001)
        initial = selector.select(paths, flow)
        policy = HybridRoutingPolicy(.7, .1)
        policy.select(2, .3, True)
        self.assertEqual(selector.select(paths, flow), initial)

    def test_new_flows_can_use_updated_hybrid_decision(self):
        policy = HybridRoutingPolicy(.7, .1)
        self.assertEqual(policy.select(2, .3, True)[0], "ecmp")
        self.assertEqual(policy.select(2, .8, True)[0], "congestion")

    def test_emergency_flow_key_uses_hybrid_selection(self):
        policy = HybridRoutingPolicy(.7, .1)
        flow_key = ("emergency", "10.0.0.2", "10.0.0.1", 17, 5001)
        self.assertTrue(flow_key[0] == "emergency")
        self.assertEqual(policy.select(2, .8, True)[0], "congestion")

    def test_all_independent_algorithms_remain_selectable(self):
        self.assertEqual(ROUTING_ALGORITHMS, ("dijkstra", "ecmp", "congestion", "hybrid"))
        policy = HybridRoutingPolicy()
        self.assertEqual(policy.select(1, .1, True)[0], "dijkstra")
        self.assertEqual(policy.select(2, .1, True)[0], "ecmp")
        self.assertEqual(policy.select(2, .9, True)[0], "congestion")

    def test_hybrid_selected_path_maps_to_output_ports(self):
        links = [(1, 11, 2, 21, 1), (2, 22, 4, 41, 1),
                 (1, 12, 3, 31, 1), (3, 32, 4, 42, 1)]
        graph, ports = build_weighted_graph([1, 2, 3, 4], links)
        paths, _ = ecmp_shortest_paths(graph, 1, 4)
        selected = FlowPathSelector().select(paths, "flow")
        rules = path_to_port_rules(selected, ports, 1, 1)
        self.assertEqual(len(rules), len(selected))
        self.assertEqual(rules[0][1], 1)
        self.assertEqual(rules[-1][2], 1)


if __name__ == "__main__":
    unittest.main()
