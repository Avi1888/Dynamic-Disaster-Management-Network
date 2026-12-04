"""Congestion metrics and route-cost helpers independent of Dijkstra/ECMP."""

import math


def utilization_from_counters(previous, current, elapsed_seconds, bandwidth_bps):
    """Return utilization [0, inf) from TX-byte deltas, or None if invalid.

    A port's TX counter measures bytes sent from that switch onto the link.
    RX/TX packet, drop, and error counters are retained for observability but
    do not constitute end-to-end loss measurements.
    """
    if previous is None or current is None:
        return None
    if not _finite_number(elapsed_seconds) or elapsed_seconds <= 0:
        return None
    if not _finite_number(bandwidth_bps) or bandwidth_bps <= 0:
        return None
    old_tx = previous.get("tx_bytes")
    new_tx = current.get("tx_bytes")
    if (
        not _finite_number(old_tx)
        or not _finite_number(new_tx)
        or old_tx < 0
        or new_tx < old_tx
    ):
        return None
    return ((new_tx - old_tx) * 8.0) / (elapsed_seconds * bandwidth_bps)


def _finite_number(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def sample_is_fresh(sample_time, now, max_age):
    """Whether a monotonic-time sample is usable for route selection."""
    return (
        _finite_number(sample_time)
        and _finite_number(now)
        and _finite_number(max_age)
        and max_age >= 0
        and now >= sample_time
        and now - sample_time <= max_age
    )


def fresh_edge_metrics(
    switch_links, graph, port_stats, now, max_age, link_weights, default_weight
):
    """Return utilization metrics for every active directed graph edge.

    The result is complete only when ``missing`` is empty. Callers must fall
    back to static routing rather than weight a partial view of the network.
    """
    metrics = {}
    missing = []
    for src, src_port, dst, _dst_port in switch_links:
        if dst not in graph.get(src, {}):
            continue
        sample = port_stats.get((src, src_port))
        utilization = sample.get("utilization") if sample else None
        sample_time = sample.get("time") if sample else None
        if (
            not _finite_number(utilization)
            or utilization < 0
            or not sample_is_fresh(sample_time, now, max_age)
        ):
            missing.append((src, dst))
            continue
        edge = tuple(sorted((src, dst)))
        metrics[(src, dst)] = {
            "base_cost": link_weights.get(edge, default_weight),
            "utilization": utilization,
        }
    return metrics, missing


def path_utilization(edge_metrics, path):
    """Return the maximum utilization on a directed path, or None if unknown.

    A one-node path has no edges and therefore no utilization. A missing or
    invalid metric on any path edge returns None so callers can retain the
    safe static fallback instead of treating an unknown edge as idle.
    """
    if path is None:
        return None
    if len(path) < 2:
        return 0.0
    values = []
    for left, right in zip(path, path[1:]):
        metrics = edge_metrics.get((left, right))
        if not metrics:
            return None
        utilization = metrics.get("utilization")
        if not _finite_number(utilization) or utilization < 0:
            return None
        values.append(utilization)
    return max(values)


def candidate_path_utilization(edge_metrics, candidate_paths):
    """Return utilization scoped to the candidate routes for one decision.

    The maximum over all equal-cost candidate path edges is used so that a hot
    sibling path still triggers congestion routing. Edges outside the candidates
    are ignored, which prevents an unrelated fabric link from moving the
    hysteresis state. Returns None if coverage is insufficient.
    """
    if not candidate_paths:
        return None
    maxima = []
    for path in candidate_paths:
        value = path_utilization(edge_metrics, path)
        if value is None:
            return None
        maxima.append(value)
    return max(maxima)


def congestion_change_is_significant(previous, current, threshold):
    """Detect changed measurement coverage or utilization beyond a threshold."""
    if threshold < 0:
        raise ValueError("threshold must be nonnegative")
    if set(previous) != set(current):
        return True
    keys = set(previous) & set(current)
    return any(abs(current[key] - previous[key]) >= threshold for key in keys)


def congestion_edge_cost(base_cost, utilization, congestion_weight=10.0):
    """Return hop baseline plus convex utilization penalty.

    ``cost = base_cost + congestion_weight * u / (1-u)``; saturation at
    99.9% prevents division by zero while still heavily penalizing saturation.
    """
    if not math.isfinite(base_cost) or base_cost < 0:
        raise ValueError("base cost must be finite and nonnegative")
    if utilization is None or not math.isfinite(utilization) or utilization < 0:
        raise ValueError("a finite, nonnegative utilization is required")
    u = min(utilization, 0.999)
    return base_cost + congestion_weight * u / (1.0 - u)


def congestion_weighted_graph(graph, edge_metrics, congestion_weight=10.0):
    """Create a weighted graph using measured utilization for each directed edge.

    ``edge_metrics[(u, v)]`` is a mapping containing ``base_cost`` and
    ``utilization``. Edges lacking fresh valid statistics are omitted so the
    caller can explicitly choose a safe fallback instead of fabricating data.
    """
    result = {node: {} for node in graph}
    for source, neighbors in graph.items():
        for destination, _static_cost in neighbors.items():
            metrics = edge_metrics.get((source, destination))
            if not metrics or metrics.get("utilization") is None:
                continue
            base = metrics.get("base_cost", _static_cost)
            result[source][destination] = congestion_edge_cost(
                base, metrics["utilization"], congestion_weight
            )
    return result
