"""Small topology-state helpers for confirmed link failure and restoration."""

import re

from .fabric import FABRIC_LINKS, SWITCH_NAME_BY_DPID


def directed_pair(link):
    """Canonical physical link key from ``(src, src_port, dst, dst_port)``."""
    src, src_port, dst, dst_port = link
    return tuple(sorted(((src, src_port), (dst, dst_port))))


def cookie_delete_filter(cookie):
    """Return an exact OpenFlow cookie selector for app-owned flow deletion."""
    return cookie, 0xFFFFFFFFFFFFFFFF


class LinkRegistry:
    """Track bidirectional discovered links without trusting empty snapshots.

    A LinkDelete event immediately tombstones both directions. An explicit
    LinkAdd clears the tombstone. Topology snapshots may add confirmed links,
    but never erase links merely because discovery returned a partial/empty
    result; PortStatus and switch-disconnect events remove unusable links.
    """

    def __init__(self):
        self.links = set()
        self.deleted = set()
        self.known_switch_ports = set()

    @staticmethod
    def _directions(link):
        src, src_port, dst, dst_port = link
        return {
            (src, src_port, dst, dst_port),
            (dst, dst_port, src, src_port),
        }

    def add(self, link, confirmed_event=False):
        key = directed_pair(link)
        if confirmed_event:
            self.deleted.discard(key)
        if key in self.deleted:
            return set()
        before = set(self.links)
        self.links.update(self._directions(link))
        self.known_switch_ports.update(((link[0], link[1]), (link[2], link[3])))
        return self.links - before

    def remove(self, link, tombstone=True):
        key = directed_pair(link)
        if tombstone:
            self.deleted.add(key)
        before = set(self.links)
        self.links.difference_update(self._directions(link))
        return before - self.links

    def remove_port(self, dpid, port_no):
        removed = {
            link for link in self.links
            if (link[0], link[1]) == (dpid, port_no)
            or (link[2], link[3]) == (dpid, port_no)
        }
        for link in list(removed):
            self.remove(link)
        self.known_switch_ports.discard((dpid, port_no))
        return removed

    def remove_switch(self, dpid):
        removed = {
            link for link in self.links if link[0] == dpid or link[2] == dpid
        }
        self.links.difference_update(removed)
        self.deleted = {
            key for key in self.deleted
            if all(endpoint[0] != dpid for endpoint in key)
        }
        self.known_switch_ports = {
            endpoint for endpoint in self.known_switch_ports if endpoint[0] != dpid
        }
        return removed

    def is_switch_port(self, dpid, port_no):
        return (dpid, port_no) in self.known_switch_ports

    def restore_port(self, dpid, port_no, observed_links):
        """Restore a tombstoned link only when discovery sees it on the active port."""
        added = set()
        for link in observed_links:
            if ((link[0], link[1]) == (dpid, port_no)
                    or (link[2], link[3]) == (dpid, port_no)):
                added.update(self.add(link, confirmed_event=True))
        return added

    def reconcile(self, observed_links, connected_switches):
        """Add observed links between connected switches; preserve absent edges."""
        added = set()
        for link in observed_links:
            if link[0] in connected_switches and link[2] in connected_switches:
                added.update(self.add(link, confirmed_event=False))
        return added


def affected_flow_keys(flow_records, failed_edges=(), failed_ports=(), failed_switches=()):
    """Return learned flow keys whose cached per-hop route intersects failure."""
    failed_edges = set(failed_edges)
    failed_ports = set(failed_ports)
    failed_switches = set(failed_switches)
    affected = []
    for flow_key, record in flow_records.items():
        path = record["path"]
        route_edges = set(zip(path, path[1:]))
        route_ports = {
            (dpid, port)
            for dpid, in_port, out_port, _, _ in record["rules"]
            for port in (in_port, out_port)
        }
        if (failed_edges.intersection(route_edges)
                or failed_ports.intersection(route_ports)
                or failed_switches.intersection(path)):
            affected.append(flow_key)
    return affected


def invalidate_link_measurements(samples, baselines, signature, ports):
    """Drop stale counter/utilization data for ports whose links changed."""
    for key in ports:
        samples.pop(key, None)
        baselines.pop(key, None)
        signature.pop(key, None)


def unavailable_topology_ports(ports, unavailable_state_mask, unavailable_config_mask):
    """Return ports OVS currently reports blocked, down, or administratively disabled."""
    return {
        port.port_no
        for port in ports
        if (
            getattr(port, "state", getattr(port, "_state", 0)) & unavailable_state_mask
            or getattr(port, "config", getattr(port, "_config", 0)) & unavailable_config_mask
        )
    }


def topology_observation_ready(active_directed_links, connected_switches,
                              expected_switches, expected_directed_links):
    """Whether discovery reports a complete expected fabric snapshot.

    This is used by runtime validation to distinguish a settled topology from
    a transient STP/LLDP view. It does not itself prove host connectivity.
    """
    return (
        active_directed_links == expected_directed_links
        and len(set(connected_switches)) == expected_switches
    )


def managed_fabric_status(
    switch_names,
    mininet_links,
    stp_enabled,
    stp_ports=None,
    expected_down_links=(),
    expected_switches=6,
    expected_links=9,
):
    """Validate controller-managed forwarding over live physical fabric links."""
    switches = set(switch_names)
    expected_down = {frozenset(link) for link in expected_down_links}
    found_expected_down = set()
    graph = {switch: set() for switch in switches}
    inter_switch_count = 0
    reasons = []
    stp_ports = stp_ports or {}
    expected_physical_links = {
        frozenset((
            "%s-eth%d" % (SWITCH_NAME_BY_DPID[src], src_port),
            "%s-eth%d" % (SWITCH_NAME_BY_DPID[dst], dst_port),
        ))
        for src, src_port, dst, dst_port in FABRIC_LINKS
    }
    observed_physical_links = set()

    if len(switches) != expected_switches:
        reasons.append(
            "Mininet reports %d switches; expected %d"
            % (len(switches), expected_switches)
        )
    for switch in switches:
        if stp_enabled.get(switch) is not False:
            reasons.append(
                "OVS STP state is missing or enabled on %s" % switch
            )

    for link in mininet_links:
        node1, node2 = link.get("node1"), link.get("node2")
        if node1 not in switches or node2 not in switches:
            continue
        inter_switch_count += 1
        intf1, intf2 = link.get("intf1"), link.get("intf2")
        link_key = frozenset((intf1, intf2))
        observed_physical_links.add(link_key)
        if link_key not in expected_physical_links:
            reasons.append(
                "unexpected physical inter-switch link %s/%s" % (intf1, intf2)
            )
        is_expected_down = link_key in expected_down
        if is_expected_down:
            found_expected_down.add(link_key)

        states = []
        for intf_name in (intf1, intf2):
            port = stp_ports.get(intf_name)
            raw_state = port.get("stp_state") if port else None
            state = raw_state.lower() if isinstance(raw_state, str) else None
            states.append(state)
            if state in ("listening", "learning", "blocking"):
                reasons.append(
                    "inter-switch port %s has incompatible STP state %s"
                    % (intf_name, state)
                )

        up1, up2 = link.get("intf1_up"), link.get("intf2_up")
        if is_expected_down:
            if up1 is not False or up2 is not False:
                reasons.append(
                    "expected-down inter-switch link %s/%s is not fully down"
                    % (intf1, intf2)
                )
        elif up1 is not True or up2 is not True:
            reasons.append(
                "inter-switch link %s/%s has a down or unavailable interface"
                % (intf1, intf2)
            )

        if (
            link_key in expected_physical_links
            and not is_expected_down
            and up1 is True
            and up2 is True
            and all(state in (None, "disabled", "forwarding") for state in states)
        ):
            graph[node1].add(node2)
            graph[node2].add(node1)

    if inter_switch_count != expected_links:
        reasons.append(
            "Mininet reports %d/%d physical inter-switch links"
            % (inter_switch_count, expected_links)
        )
    for missing_link in expected_physical_links - observed_physical_links:
        reasons.append(
            "physical inter-switch link is missing: %s"
            % "/".join(sorted(missing_link))
        )
    for missing_link in expected_down - found_expected_down:
        reasons.append(
            "expected-down inter-switch link was not found: %s"
            % ", ".join(sorted(missing_link))
        )

    connected = set()
    if switches:
        pending = [min(switches)]
        while pending:
            switch = pending.pop()
            if switch in connected:
                continue
            connected.add(switch)
            pending.extend(graph[switch] - connected)
    if connected != switches:
        reasons.append(
            "usable inter-switch graph connects %d/%d switches"
            % (len(connected), len(switches))
        )

    return {
        "ready": not reasons,
        "reasons": reasons,
        "inter_switch_links": inter_switch_count,
        "forwarding_switches": sorted(connected),
    }


def pairwise_ping_summary(pairwise_results):
    """Calculate a single-packet pairwise aggregate without Mininet pingAll heuristics."""
    failed = [
        row for row in pairwise_results
        if row.get("sent") is not None
        and row.get("received") is not None
        and row["received"] != row["sent"]
    ]
    transmitted = sum(
        row["sent"] for row in pairwise_results
        if row.get("sent") is not None
    )
    received = sum(
        row["received"] for row in pairwise_results
        if row.get("received") is not None
    )
    loss_percent = (
        100.0 * (transmitted - received) / transmitted
        if transmitted else None
    )
    return {
        "loss_percent": loss_percent,
        "pair_failures": len(failed),
        "failed_pairs": [
            {"src": row["src"], "dst": row["dst"]}
            for row in failed
        ],
        "transmitted": transmitted,
        "received": received,
    }


def read_log_segment(path, offset):
    """Read only text appended after an observation start offset."""
    with open(str(path), "rb") as handle:
        handle.seek(max(0, int(offset)))
        return handle.read().decode("utf-8", errors="replace")


def controller_log_observation(full_text, segment_text, switch_re):
    """Separate baseline switch facts from probe-scoped topology events."""
    active_matches = re.findall(r"active_directed_links=(\d+)", segment_text)
    if not active_matches:
        active_matches = re.findall(r"active_directed_links=(\d+)", full_text)
    events = [
        line for line in segment_text.splitlines()
        if "Topology change reason=" in line
    ]
    routes = [
        line for line in segment_text.splitlines()
        if any(token in line for token in (
            "DIJKSTRA selected route", "ECMP selected route",
            "CONGESTION selected route", "CONGESTION route",
            "HYBRID decision", "HYBRID route", "No active route",
        ))
    ]
    return {
        "connected_switches": sorted(set(switch_re.findall(full_text))),
        "active_directed_links": (
            int(active_matches[-1]) if active_matches else None
        ),
        "topology_events": events,
        "route_decisions": routes[-250:],
        "no_active_route_count": sum("No active route" in line for line in routes),
    }
