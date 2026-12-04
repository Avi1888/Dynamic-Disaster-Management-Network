"""Small, deterministic policy for selecting among the routing algorithms."""

ROUTING_ALGORITHMS = ("dijkstra", "ecmp", "congestion", "hybrid")


class HybridRoutingPolicy:
    """Choose a strategy with high/low threshold hysteresis.

    Missing or stale measurements always select a safe static strategy and do
    not change the remembered congestion state.
    """

    def __init__(self, congestion_threshold=0.70, hysteresis=0.10):
        if not 0 <= congestion_threshold <= 1:
            raise ValueError("congestion threshold must be between 0 and 1")
        if not 0 <= hysteresis <= congestion_threshold:
            raise ValueError("hysteresis must be between 0 and congestion threshold")
        self.congestion_threshold = congestion_threshold
        self.hysteresis = hysteresis
        self.congestion_active = False
        self._route_states = {}

    def select_route(self, source, destination, equal_path_count, utilization=None, stats_valid=False):
        """Keep independent hysteresis for each directed switch pair."""
        key = (source, destination)
        self.congestion_active = self._route_states.get(key, False)
        decision = self.select(equal_path_count, utilization, stats_valid)
        self._route_states[key] = self.congestion_active
        return decision

    def select(self, equal_path_count, utilization=None, stats_valid=False):
        """Return ``(algorithm, reason, fallback_used)`` for a new flow."""
        if not stats_valid or utilization is None:
            algorithm = "ecmp" if equal_path_count > 1 else "dijkstra"
            return algorithm, "missing or stale utilization; safe static fallback", True

        exit_threshold = self.congestion_threshold - self.hysteresis
        if self.congestion_active:
            if utilization < exit_threshold:
                self.congestion_active = False
        elif utilization >= self.congestion_threshold:
            self.congestion_active = True

        if self.congestion_active:
            return "congestion", "utilization is above hybrid congestion threshold/hysteresis state", False
        if equal_path_count > 1:
            return "ecmp", "multiple equal-cost paths and congestion is below threshold", False
        return "dijkstra", "normal conditions; one shortest path", False
