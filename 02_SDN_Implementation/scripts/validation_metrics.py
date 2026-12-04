"""Parsers for live validation evidence (iperf 2 and OpenFlow queue counters)."""

import re


_IPERF_UDP_RECEIVER = re.compile(
    r"(?P<rate>\d+(?:\.\d+)?)\s+(?P<unit>[KMG]bits/sec)\s+"
    r"(?:(?P<jitter>\d+(?:\.\d+)?)\s+ms\s+)?"
    r"(?P<lost>\d+)\s*/\s*(?P<total>\d+)\s*\((?P<loss>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)%\)",
    re.IGNORECASE,
)
_QUEUE_LINE = re.compile(r"\bqueue\s+(?P<queue>\d+)\s*:\s*bytes=(?P<bytes>\d+),?\s+(?:packets|pkts)=(?P<packets>\d+),?\s+errors=(?P<errors>\d+)", re.IGNORECASE)


def parse_iperf_udp_receiver(output):
    """Parse the final iperf2 UDP server summary into Mbps and loss metrics."""
    matches = list(_IPERF_UDP_RECEIVER.finditer(output or ""))
    if not matches:
        return None
    # Final datagram retries can generate tiny, spurious receiver reports.
    # Prefer the report with most received datagrams, then the last tie.
    match = max(enumerate(matches), key=lambda item: (int(item[1].group("total")) - int(item[1].group("lost")), item[0]))[1]
    rate = float(match.group("rate"))
    unit = match.group("unit").lower()
    if unit.startswith("k"):
        rate /= 1000.0
    elif unit.startswith("g"):
        rate *= 1000.0
    total = int(match.group("total"))
    lost = int(match.group("lost"))
    return {
        "received_mbps": rate,
        "jitter_ms": float(match.group("jitter")) if match.group("jitter") else None,
        "lost_datagrams": lost,
        "total_datagrams": total,
        "loss_percent": float(match.group("loss")),
    }


def parse_ovs_queue_stats(output):
    """Parse queue IDs and cumulative byte/packet/error counters."""
    result = {}
    for match in _QUEUE_LINE.finditer(output or ""):
        result[int(match.group("queue"))] = {
            "bytes": int(match.group("bytes")),
            "packets": int(match.group("packets")),
            "errors": int(match.group("errors")),
        }
    return result


def queue_counter_deltas(before, after):
    """Return nonnegative per-queue counter deltas, omitting absent queues.

    A counter reset would otherwise produce a negative delta. Clamping keeps
    the documented return contract, while ``queue_counter_regressions`` lets a
    validation caller reject the reset instead of treating it as fresh traffic.
    """
    deltas = {}
    for queue_id, current in after.items():
        previous = before.get(queue_id, {"bytes": 0, "packets": 0, "errors": 0})
        deltas[queue_id] = {
            key: max(0, current[key] - previous.get(key, 0))
            for key in ("bytes", "packets", "errors")
        }
    return deltas


def queue_counter_regressions(before, after):
    """Return queue IDs and counter names that decreased between samples."""
    regressions = {}
    for queue_id, current in after.items():
        previous = before.get(queue_id, {})
        changed = [
            key for key in ("bytes", "packets", "errors")
            if key in previous and current[key] < previous[key]
        ]
        if changed:
            regressions[queue_id] = changed
    return regressions


def hybrid_decision_attribution(status):
    """Extract route-scoped hybrid evidence from a /topology/status snapshot.

    The fabric-wide maximum is retained for compatibility, but the candidate
    utilization and candidate paths are what drove the hysteresis decision.
    """
    status = status if isinstance(status, dict) else {}
    decision = status.get("hybrid_last_decision")
    decision = decision if isinstance(decision, dict) else {}
    return {
        "max_utilization": status.get("max_utilization"),
        "hybrid_congestion_active": status.get("hybrid_congestion_active"),
        "candidate_utilization": decision.get("candidate_utilization"),
        "fabric_max_utilization": decision.get("fabric_max_utilization"),
        "candidate_paths": decision.get("candidate_paths"),
        "algorithm": decision.get("algorithm"),
        "reason": decision.get("reason"),
        "fallback_used": decision.get("fallback_used"),
        "source_dpid": decision.get("source_dpid"),
        "destination_dpid": decision.get("destination_dpid"),
    }
