"""Pure congestion-cost, counter, fallback, and route helper tests."""

import unittest

from controller.congestion import (
    candidate_path_utilization,
    congestion_change_is_significant,
    congestion_edge_cost,
    congestion_weighted_graph,
    fresh_edge_metrics,
    path_utilization,
    sample_is_fresh,
    utilization_from_counters,
)
from controller.routing import build_weighted_graph, dijkstra_shortest_path, path_to_port_rules


class CongestionTests(unittest.TestCase):
    def test_lower_utilization_path_is_preferred(self):
        graph = {1: {2: 1, 3: 1}, 2: {1: 1, 4: 1}, 3: {1: 1, 4: 1}, 4: {2: 1, 3: 1}}
        metrics = {(1, 2): {"utilization": .8}, (2, 4): {"utilization": .8},
                   (1, 3): {"utilization": .1}, (3, 4): {"utilization": .1}}
        route = dijkstra_shortest_path(congestion_weighted_graph(graph, metrics), 1, 4)
        self.assertEqual(route[0], [1, 3, 4])

    def test_shorter_path_wins_when_utilization_is_equal(self):
        graph = {1: {2: 1, 3: 1}, 2: {1: 1, 4: 1}, 3: {1: 1, 5: 1}, 5: {3: 1, 4: 1}, 4: {2: 1, 5: 1}}
        metrics = {(u, v): {"utilization": .2} for u, ns in graph.items() for v in ns}
        self.assertEqual(dijkstra_shortest_path(congestion_weighted_graph(graph, metrics), 1, 4)[0], [1, 2, 4])

    def test_congested_shortest_path_avoided(self):
        graph = {1: {2: 1, 3: 1}, 2: {1: 1, 4: 1}, 3: {1: 1, 5: 1}, 5: {3: 1, 4: 1}, 4: {2: 1, 5: 1}}
        metrics = {(u, v): {"utilization": .0} for u, ns in graph.items() for v in ns}
        metrics[(1, 2)]["utilization"] = .95
        metrics[(2, 1)]["utilization"] = .95
        self.assertEqual(dijkstra_shortest_path(congestion_weighted_graph(graph, metrics), 1, 4)[0], [1, 3, 5, 4])

    def test_down_or_blocked_links_are_excluded(self):
        graph, _ = build_weighted_graph([1, 2, 3], [(1, 11, 2, 21, 1), (1, 12, 3, 31, 1), (3, 32, 2, 22, 1)], {(1, 11)})
        metrics = {(1, 3): {"utilization": .1}, (3, 1): {"utilization": .1}, (3, 2): {"utilization": .1}, (2, 3): {"utilization": .1}}
        route = dijkstra_shortest_path(congestion_weighted_graph(graph, metrics), 1, 2)
        self.assertEqual(route[0], [1, 3, 2])

    def test_missing_statistics_omit_edge_for_safe_fallback(self):
        graph = {1: {2: 1}, 2: {1: 1}}
        self.assertEqual(congestion_weighted_graph(graph, {}), {1: {}, 2: {}})
        self.assertIsNone(dijkstra_shortest_path(congestion_weighted_graph(graph, {}), 1, 2))

    def test_stale_statistics_are_rejected(self):
        self.assertFalse(sample_is_fresh(1, 20, 15))
        self.assertTrue(sample_is_fresh(10, 20, 15))

    def test_congestion_metrics_require_fresh_stats_for_every_active_edge(self):
        links = [
            (1, 11, 2, 21), (2, 21, 1, 11),
            (1, 12, 3, 31), (3, 31, 1, 12),
        ]
        graph = {1: {2: 1, 3: 1}, 2: {1: 1}, 3: {1: 1}}
        samples = {
            (1, 11): {"utilization": .2, "time": 9.5},
            (2, 21): {"utilization": .2, "time": 9.5},
            (1, 12): {"utilization": .1, "time": 9.5},
            (3, 31): {"utilization": .1, "time": 9.5},
        }
        metrics, missing = fresh_edge_metrics(
            links, graph, samples, 10, 2, {}, 1
        )
        self.assertFalse(missing)
        self.assertEqual(len(metrics), 4)

        del samples[(3, 31)]
        metrics, missing = fresh_edge_metrics(
            links, graph, samples, 10, 2, {}, 1
        )
        self.assertIn((3, 1), missing)
        self.assertEqual(len(metrics), 3)

    def test_stale_edge_stats_are_reported_as_missing(self):
        links = [(1, 11, 2, 21), (2, 21, 1, 11)]
        graph = {1: {2: 1}, 2: {1: 1}}
        samples = {
            (1, 11): {"utilization": .2, "time": 1},
            (2, 21): {"utilization": .2, "time": 10},
        }
        metrics, missing = fresh_edge_metrics(
            links, graph, samples, 20, 5, {}, 1
        )
        self.assertEqual(metrics, {})
        self.assertEqual(set(missing), {(1, 2), (2, 1)})

    def test_counter_reset_is_unavailable(self):
        self.assertIsNone(utilization_from_counters({"tx_bytes": 100}, {"tx_bytes": 10}, 1, 1000))

    def test_invalid_or_nonfinite_counters_and_rates_are_unavailable(self):
        self.assertIsNone(utilization_from_counters(None, {"tx_bytes": 10}, 1, 1000))
        self.assertIsNone(utilization_from_counters({"tx_bytes": 0}, {"tx_bytes": 1}, float("nan"), 1000))
        self.assertIsNone(utilization_from_counters({"tx_bytes": 0}, {"tx_bytes": 1}, 1, float("inf")))
        self.assertIsNone(utilization_from_counters({"tx_bytes": -1}, {"tx_bytes": 1}, 1, 1000))

    def test_zero_elapsed_time_is_unavailable(self):
        self.assertIsNone(utilization_from_counters({"tx_bytes": 0}, {"tx_bytes": 10}, 0, 1000))

    def test_bandwidth_setting_changes_utilization(self):
        old, current = {"tx_bytes": 0}, {"tx_bytes": 1_000_000}
        slow = utilization_from_counters(old, current, 1, 10_000_000)
        fast = utilization_from_counters(old, current, 1, 100_000_000)
        self.assertAlmostEqual(slow, 0.8)
        self.assertAlmostEqual(fast, 0.08)

    def test_optional_delay_metric_is_not_used_without_measurement(self):
        graph = {1: {2: 1, 3: 1}, 2: {1: 1, 4: 1}, 3: {1: 1, 4: 1}, 4: {2: 1, 3: 1}}
        metrics = {(u, v): {"utilization": .2, "delay_ms": None} for u, ns in graph.items() for v in ns}
        self.assertEqual(dijkstra_shortest_path(congestion_weighted_graph(graph, metrics), 1, 4)[0], [1, 2, 4])

    def test_optional_loss_metric_is_not_used_without_measurement(self):
        graph = {1: {2: 1}, 2: {1: 1}}
        weighted = congestion_weighted_graph(graph, {(1, 2): {"utilization": .2, "packet_loss": None}, (2, 1): {"utilization": .2, "packet_loss": None}})
        self.assertEqual(weighted[1][2], congestion_edge_cost(1, .2))

    def test_small_metric_changes_do_not_trigger_recalculation(self):
        self.assertFalse(congestion_change_is_significant({"a": .2}, {"a": .25}, .1))

    def test_significant_metric_change_triggers_recalculation(self):
        self.assertTrue(congestion_change_is_significant({"a": .2}, {"a": .35}, .1))

    def test_measurement_coverage_change_triggers_recalculation(self):
        self.assertTrue(
            congestion_change_is_significant({"a": .2}, {"a": .2, "b": .1}, .1)
        )
        self.assertTrue(
            congestion_change_is_significant({"a": .2, "b": .1}, {"a": .2}, .1)
        )

    def test_route_to_output_port_conversion(self):
        graph, ports = build_weighted_graph([1, 2, 3], [(1, 11, 2, 21, 1), (2, 22, 3, 31, 1)])
        route = dijkstra_shortest_path(graph, 1, 3)[0]
        self.assertEqual(path_to_port_rules(route, ports, 1, 1), [(1, 1, 11), (2, 21, 22), (3, 31, 1)])


class PathUtilizationTests(unittest.TestCase):
    def test_path_utilization_uses_only_edges_on_the_path(self):
        metrics = {
            (1, 2): {"utilization": .2},
            (2, 4): {"utilization": .5},
            (1, 3): {"utilization": .9},
        }

        self.assertEqual(path_utilization(metrics, [1, 2, 4]), .5)

    def test_candidate_path_utilization_ignores_hot_unrelated_edge(self):
        metrics = {
            (1, 2): {"utilization": .2},
            (2, 4): {"utilization": .3},
            (1, 3): {"utilization": .25},
            (3, 4): {"utilization": .3},
            (5, 6): {"utilization": .95},
        }

        self.assertEqual(
            candidate_path_utilization(metrics, [[1, 2, 4], [1, 3, 4]]), .3
        )

    def test_candidate_path_utilization_uses_max_across_candidate_paths(self):
        metrics = {
            (1, 2): {"utilization": .9},
            (2, 4): {"utilization": .1},
            (1, 3): {"utilization": .1},
            (3, 4): {"utilization": .1},
        }

        self.assertEqual(
            candidate_path_utilization(metrics, [[1, 2, 4], [1, 3, 4]]), .9
        )

    def test_candidate_path_utilization_missing_edge_returns_none(self):
        metrics = {(1, 2): {"utilization": .2}}

        self.assertIsNone(candidate_path_utilization(metrics, [[1, 2, 4]]))
        self.assertIsNone(candidate_path_utilization(metrics, []))

    def test_candidate_path_utilization_handles_trivial_path(self):
        self.assertEqual(candidate_path_utilization({}, [[1]]), 0.0)


if __name__ == "__main__":
    unittest.main()
