"""Explicit traffic classes and OVS queue configuration helpers."""

from dataclasses import dataclass
import ipaddress
import os


QUEUE_IDS = {"emergency": 1, "rescue": 2, "best_effort": 3}
DSCP_VALUES = {"emergency": 46, "rescue": 34, "public": 0, "services": 0}
def _configured_ipv4(variable, default):
    values = os.environ.get(variable, ",".join(default)).split(",")
    try:
        return frozenset(str(ipaddress.IPv4Address(value.strip())) for value in values if value.strip())
    except ipaddress.AddressValueError as exc:
        raise ValueError("%s must contain comma-separated IPv4 addresses" % variable) from exc


HOSPITAL_IPS = _configured_ipv4("SDN_HOSPITAL_IPS", ("10.0.0.1", "10.0.0.4"))
RESCUE_IPS = _configured_ipv4("SDN_RESCUE_IPS", ("10.0.0.2", "10.0.0.5"))
PUBLIC_IPS = _configured_ipv4("SDN_PUBLIC_IPS", ("10.0.0.3", "10.0.0.6"))
SERVICE_IPS = _configured_ipv4("SDN_SERVICE_IPS", ("10.0.0.7", "10.0.0.8"))
DEFAULT_LINK_CAPACITY_BPS = 100_000_000


def default_queue_settings(capacity_bps=DEFAULT_LINK_CAPACITY_BPS):
    """Return (queue ID, minimum bps, maximum bps) for the three OVS queues."""
    return {
        "emergency": (1, 20_000_000, capacity_bps),
        "rescue": (2, 30_000_000, capacity_bps),
        "best_effort": (3, 10_000_000, capacity_bps),
    }


@dataclass(frozen=True)
class TrafficClass:
    name: str
    queue_id: int
    dscp: int
    reason: str


def classify_traffic(src_ip=None, dst_ip=None, protocol=None, src_port=None, dst_port=None):
    """Classify a packet using explicit endpoints and transport fields.

    Emergency is deliberately limited to R1 -> H1 UDP/5001. Rescue IPs are
    explicitly configured endpoints; other hospital/service/public traffic is
    best effort (services are named separately for logs/documentation).
    """
    if (src_ip, dst_ip, protocol, dst_port) == ("10.0.0.2", "10.0.0.1", 17, 5001):
        return TrafficClass("emergency", QUEUE_IDS["emergency"], DSCP_VALUES["emergency"], "exact R1-to-H1 UDP/5001 match")
    if src_ip in RESCUE_IPS or dst_ip in RESCUE_IPS:
        return TrafficClass("rescue", QUEUE_IDS["rescue"], DSCP_VALUES["rescue"], "configured rescue endpoint IP")
    if src_ip in SERVICE_IPS or dst_ip in SERVICE_IPS:
        return TrafficClass("services", QUEUE_IDS["best_effort"], DSCP_VALUES["services"], "configured service endpoint; best-effort queue")
    if src_ip in HOSPITAL_IPS or dst_ip in HOSPITAL_IPS:
        return TrafficClass("public", QUEUE_IDS["best_effort"], DSCP_VALUES["public"], "ordinary hospital traffic; best effort")
    if src_ip in PUBLIC_IPS or dst_ip in PUBLIC_IPS:
        return TrafficClass("public", QUEUE_IDS["best_effort"], DSCP_VALUES["public"], "configured public endpoint")
    return TrafficClass("public", QUEUE_IDS["best_effort"], DSCP_VALUES["public"], "default best effort")


def validate_queue_bandwidth(capacity_bps, queue_settings):
    """Validate ``{name: (queue_id, minimum_bps, maximum_bps)}`` settings."""
    if not isinstance(capacity_bps, int) or capacity_bps <= 0:
        raise ValueError("link capacity must be a positive integer in bits per second")
    if set(queue_settings) != {"emergency", "rescue", "best_effort"}:
        raise ValueError("queue settings must define emergency, rescue, and best_effort")
    ids = set()
    minimum_total = 0
    for name, setting in queue_settings.items():
        if len(setting) != 3:
            raise ValueError("%s queue must specify id, minimum, maximum" % name)
        queue_id, minimum_bps, maximum_bps = setting
        if not isinstance(queue_id, int) or queue_id <= 0 or queue_id in ids:
            raise ValueError("queue IDs must be unique positive integers")
        ids.add(queue_id)
        if any(not isinstance(value, int) for value in (minimum_bps, maximum_bps)):
            raise ValueError("queue rates must be integer bits per second")
        if minimum_bps < 0 or maximum_bps <= 0 or minimum_bps > maximum_bps:
            raise ValueError("%s queue has invalid minimum/maximum bandwidth" % name)
        if maximum_bps > capacity_bps:
            raise ValueError("%s queue maximum exceeds link capacity" % name)
        minimum_total += minimum_bps
    if minimum_total > capacity_bps:
        raise ValueError("sum of queue minimums exceeds link capacity")
    return True


def build_forward_actions(
    parser, output_port, queue_id, dscp=None, mark_dscp=True, queue_enabled=True
):
    """Build forwarding actions, optionally omitting per-class queue selection."""
    actions = []
    if mark_dscp and dscp is not None:
        actions.append(parser.OFPActionSetField(ip_dscp=dscp))
    if queue_enabled and queue_id is not None:
        actions.append(parser.OFPActionSetQueue(queue_id))
    actions.append(parser.OFPActionOutput(output_port))
    return actions


def normal_match_fields(in_port, eth_src, eth_dst, ipv4_packet=None,
                        ip_protocol=None, src_port=None, dst_port=None,
                        transport=None):
    """Return safe learned-flow match fields for L2 or parsed IPv4 traffic.

    IPv4 actions such as ``set_field(ip_dscp=...)`` require IPv4-constrained
    matches. Keep L2-only packets from receiving those actions accidentally.
    """
    fields = {"in_port": in_port, "eth_src": eth_src, "eth_dst": eth_dst}
    if ipv4_packet is None:
        return fields
    fields.update({
        "eth_type": 0x0800,
        "ipv4_src": ipv4_packet.src,
        "ipv4_dst": ipv4_packet.dst,
        "ip_proto": ip_protocol,
    })
    if transport == "udp":
        fields.update({"udp_src": src_port, "udp_dst": dst_port})
    elif transport == "tcp":
        fields.update({"tcp_src": src_port, "tcp_dst": dst_port})
    return fields
