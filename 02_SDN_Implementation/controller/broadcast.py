"""Loop-free controller-managed broadcast forwarding helpers."""

from collections import deque


def is_bum_traffic(destination_mac, destination_known):
    """Identify multicast/broadcast and unknown-unicast frames for safe flooding."""
    first_octet = int(destination_mac.split(":", 1)[0], 16)
    return bool(first_octet & 1) or not destination_known


def _node_key(node):
    return type(node).__name__, repr(node)


def spanning_forest_edges(graph):
    """Return deterministic directed edges of a spanning forest for the graph."""
    visited = set()
    tree_edges = []
    for root in sorted(graph, key=_node_key):
        if root in visited:
            continue
        visited.add(root)
        pending = deque([root])
        while pending:
            node = pending.popleft()
            for neighbor in sorted(graph.get(node, ()), key=_node_key):
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                pending.append(neighbor)
                tree_edges.append((node, neighbor))
    return tuple(tree_edges)


def broadcast_output_ports(
    dpid, ingress_port, tree_edges, link_ports, host_ports
):
    """Select only tree-neighbor and live host ports, excluding the ingress."""
    outputs = set(host_ports)
    for src, dst in tree_edges:
        if src == dpid:
            mapping = link_ports.get((src, dst))
            if mapping is None:
                raise ValueError("Missing directed port mapping for broadcast tree edge")
            outputs.add(mapping[0])
        elif dst == dpid:
            mapping = link_ports.get((dpid, src))
            if mapping is None:
                raise ValueError("Missing reverse port mapping for broadcast tree edge")
            outputs.add(mapping[0])
    outputs.discard(ingress_port)
    return tuple(sorted(outputs))
