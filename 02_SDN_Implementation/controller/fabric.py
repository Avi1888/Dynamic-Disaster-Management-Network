"""Static port roles for the six-switch disaster-management fabric."""

SWITCH_DPID_BY_NAME = {
    "s1": 1,
    "s2": 2,
    "s3": 3,
    "s4": 4,
    "s5": 5,
    "s6": 6,
}
SWITCH_NAME_BY_DPID = {dpid: name for name, dpid in SWITCH_DPID_BY_NAME.items()}

FABRIC_LINKS = (
    (1, 4, 2, 2),
    (1, 5, 3, 2),
    (2, 3, 4, 2),
    (3, 3, 4, 3),
    (2, 4, 5, 2),
    (3, 4, 6, 2),
    (4, 4, 5, 3),
    (4, 5, 6, 3),
    (5, 4, 6, 4),
)

HOST_PORTS_BY_DPID = {
    1: (1, 2, 3),
    2: (1,),
    3: (1,),
    4: (1,),
    5: (1,),
    6: (1,),
}

FABRIC_PORTS_BY_DPID = {}
for _src, _src_port, _dst, _dst_port in FABRIC_LINKS:
    FABRIC_PORTS_BY_DPID.setdefault(_src, set()).add(_src_port)
    FABRIC_PORTS_BY_DPID.setdefault(_dst, set()).add(_dst_port)
FABRIC_PORTS_BY_DPID = {
    dpid: frozenset(ports) for dpid, ports in FABRIC_PORTS_BY_DPID.items()
}


def canonical_link(src, src_port, dst, dst_port):
    return tuple(sorted(((src, src_port), (dst, dst_port))))


def usable_fabric_links(
    discovered_links, connected_switches, known_ports, unavailable_ports
):
    """Return configured links confirmed by discovery and both live port states."""
    discovered = {
        canonical_link(src, src_port, dst, dst_port)
        for src, src_port, dst, dst_port in discovered_links
    }
    connected = set(connected_switches)
    known = set(known_ports)
    unavailable = set(unavailable_ports)
    usable = []
    for link in FABRIC_LINKS:
        src, src_port, dst, dst_port = link
        if (
            src not in connected
            or dst not in connected
            or canonical_link(*link) not in discovered
            or (src, src_port) not in known
            or (dst, dst_port) not in known
            or (src, src_port) in unavailable
            or (dst, dst_port) in unavailable
        ):
            continue
        usable.append(link)
    return tuple(usable)
