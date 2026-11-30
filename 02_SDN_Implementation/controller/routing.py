"""Pure Dijkstra, ECMP, flow-selection, and port-mapping helpers.

Graphs are represented as ``{node: {neighbor: nonnegative_weight}}``. Dijkstra
returns one deterministic path; ECMP enumerates every equal-cost shortest
path. Neither algorithm considers congestion.
"""

import hashlib
import heapq
import math
from collections import defaultdict
from itertools import count


def _node_key(node):
    """Provide stable ordering for heterogeneous, hashable node identifiers."""
    return type(node).__name__, repr(node)


def _same_cost(left, right):
    return math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-12)


def dijkstra_shortest_path(graph, source, destination):
    """Return ``(path, cost)`` for one least-cost path, or ``None`` if absent.

    Equal-cost paths are resolved by lexicographic node-key sequence, making
    the selected route repeatable without implementing ECMP.
    """
    if source == destination:
        return [source], 0
    if source not in graph or destination not in graph:
        return None

    serial = count()
    source_path = (source,)
    source_key = (_node_key(source),)
    best_cost = {source: 0}
    best_key = {source: source_key}
    queue = [(0, source_key, next(serial), source, source_path)]

    while queue:
        cost, path_key, _, node, path = heapq.heappop(queue)
        if cost != best_cost.get(node) or path_key != best_key.get(node):
            continue
        if node == destination:
            return list(path), cost

        neighbors = sorted(graph.get(node, {}).items(), key=lambda item: _node_key(item[0]))
        for neighbor, weight in neighbors:
            if not math.isfinite(weight) or weight < 0:
                raise ValueError("Dijkstra link weights must be finite and nonnegative")
            if neighbor in path:
                continue
            candidate_cost = cost + weight
            candidate_path = path + (neighbor,)
            candidate_key = path_key + (_node_key(neighbor),)
            old_cost = best_cost.get(neighbor, math.inf)
            old_key = best_key.get(neighbor)
            if candidate_cost < old_cost or (
                candidate_cost == old_cost and (old_key is None or candidate_key < old_key)
            ):
                best_cost[neighbor] = candidate_cost
                best_key[neighbor] = candidate_key
                heapq.heappush(
                    queue,
                    (candidate_cost, candidate_key, next(serial), neighbor, candidate_path),
                )

    return None


def _shortest_distances(graph, source):
    """Return shortest costs from source to all reachable nodes."""
    for neighbors in graph.values():
        for weight in neighbors.values():
            if not math.isfinite(weight) or weight < 0:
                raise ValueError("Dijkstra link weights must be finite and nonnegative")

    if source not in graph:
        return {}
    serial = count()
    distances = {source: 0}
    queue = [(0, _node_key(source), next(serial), source)]
    while queue:
        cost, _, _, node = heapq.heappop(queue)
        if cost != distances.get(node):
            continue
        for neighbor, weight in sorted(
            graph.get(node, {}).items(), key=lambda item: _node_key(item[0])
        ):
            candidate = cost + weight
            if candidate < distances.get(neighbor, math.inf):
                distances[neighbor] = candidate
                heapq.heappush(
                    queue,
                    (candidate, _node_key(neighbor), next(serial), neighbor),
                )
    return distances


def ecmp_shortest_paths(graph, source, destination):
    """Return ``(all_equal_cost_paths, cost)`` or ``None`` if unreachable.

    Dijkstra distance maps identify the shortest-path subgraph. A deterministic
    depth-first walk enumerates its simple source-to-destination paths.
    """
    if source not in graph or destination not in graph:
        return None
    if source == destination:
        return [[source]], 0

    from_source = _shortest_distances(graph, source)
    if destination not in from_source:
        return None
    reverse = {node: {} for node in graph}
    for node, neighbors in graph.items():
        for neighbor, weight in neighbors.items():
            reverse.setdefault(neighbor, {})[node] = weight
    to_destination = _shortest_distances(reverse, destination)
    shortest_cost = from_source[destination]

    paths = []
    path = [source]
    visited = {source}

    def walk(node, accumulated_cost):
        if node == destination:
            if _same_cost(accumulated_cost, shortest_cost):
                paths.append(list(path))
            return
        for neighbor, weight in sorted(
            graph.get(node, {}).items(), key=lambda item: _node_key(item[0])
        ):
            if neighbor in visited or neighbor not in to_destination:
                continue
            if not _same_cost(
                accumulated_cost + weight + to_destination[neighbor], shortest_cost
            ):
                continue
            visited.add(neighbor)
            path.append(neighbor)
            walk(neighbor, accumulated_cost + weight)
            path.pop()
            visited.remove(neighbor)

    walk(source, 0)
    return paths, shortest_cost


def build_weighted_graph(nodes, links, unavailable_ports=()):
    """Build an undirected weighted graph and directed OpenFlow port map.

    Link records have the form ``(src, src_port, dst, dst_port, weight)``.
    A link is omitted if either endpoint port is unavailable.
    """
    graph = {node: {} for node in nodes}
    link_ports = {}
    unavailable = set(unavailable_ports)

    def add_direction(src, src_port, dst, dst_port, weight):
        previous = link_ports.get((src, dst))
        candidate = (weight, src_port, dst_port)
        if previous is None or candidate < previous:
            graph[src][dst] = weight
            link_ports[(src, dst)] = candidate

    for src, src_port, dst, dst_port, weight in links:
        if not math.isfinite(weight) or weight < 0:
            raise ValueError("Dijkstra link weights must be finite and nonnegative")
        if src not in graph or dst not in graph or src == dst:
            continue
        if (src, src_port) in unavailable or (dst, dst_port) in unavailable:
            continue
        add_direction(src, src_port, dst, dst_port, weight)
        add_direction(dst, dst_port, src, src_port, weight)

    return (
        graph,
        {edge: (ports[1], ports[2]) for edge, ports in link_ports.items()},
    )


class FlowPathSelector:
    """Assign each flow to a least-used ECMP path and keep it sticky.

    Path-load counts distribute successive new flows over the least-used
    shortest paths. A stable SHA-256 tie-break makes assignments repeatable
    for the same ordered flow arrivals. Existing assignments remain pinned
    while their path is still available.
    """

    def __init__(self):
        self.assignments = {}
        self.path_loads = defaultdict(int)

    def select(self, paths, flow_key):
        normalized_paths = [tuple(path) for path in paths]
        if not normalized_paths:
            raise ValueError("At least one ECMP path is required")

        existing = self.assignments.get(flow_key)
        if existing in normalized_paths:
            return list(existing)
        if existing is not None:
            self.path_loads[existing] = max(0, self.path_loads[existing] - 1)

        least_load = min(self.path_loads[path] for path in normalized_paths)
        candidates = [
            path for path in normalized_paths if self.path_loads[path] == least_load
        ]
        digest = hashlib.sha256(repr(flow_key).encode("utf-8")).digest()
        selected = candidates[int.from_bytes(digest, "big") % len(candidates)]
        self.assignments[flow_key] = selected
        self.path_loads[selected] += 1
        return list(selected)

    def clear(self):
        """Forget flow affinity after a topology or host-location change."""
        self.assignments.clear()
        self.path_loads.clear()

    def forget(self, flow_key):
        """Forget one flow after its selected path becomes unavailable."""
        path = self.assignments.pop(flow_key, None)
        if path is not None:
            self.path_loads[path] = max(0, self.path_loads[path] - 1)


def select_ecmp_route(paths, path_cost, selector, flow_key):
    """Select a sticky equal-cost path and retain its shared shortest cost."""
    if not paths:
        raise ValueError("At least one ECMP path is required")
    return selector.select(paths, flow_key), path_cost


def path_to_port_rules(path, link_ports, source_port, destination_port):
    """Convert a switch path into ``(dpid, in_port, out_port)`` tuples.

    ``link_ports[(u, v)]`` is ``(u_egress_port, v_ingress_port)`` for a
    directed switch link. The source and destination ports are host-facing
    ports on the first and last switches, respectively.
    """
    if not path:
        raise ValueError("A route must contain at least one switch")
    if len(path) == 1:
        return [(path[0], source_port, destination_port)]

    rules = []
    for index, switch in enumerate(path):
        if index == 0:
            in_port = source_port
        else:
            previous = path[index - 1]
            if (previous, switch) not in link_ports:
                raise ValueError("Missing directed port mapping for route link")
            in_port = link_ports[(previous, switch)][1]

        if index == len(path) - 1:
            out_port = destination_port
        else:
            following = path[index + 1]
            if (switch, following) not in link_ports:
                raise ValueError("Missing directed port mapping for route link")
            out_port = link_ports[(switch, following)][0]
        rules.append((switch, in_port, out_port))

    return rules
