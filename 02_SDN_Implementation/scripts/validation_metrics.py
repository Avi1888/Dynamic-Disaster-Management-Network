"""Parsers for live validation evidence (iperf 2 and OpenFlow queue counters)."""

import re


_IPERF_UDP_RECEIVER = re.compile(
    r"(?P<rate>\d+(?:\.\d+)?)\s+(?P<unit>[KMG]bits/sec)\s+"
    r"(?:(?P<jitter>\d+(?:\.\d+)?)\s+ms\s+)?"
    r"(?P<lost>\d+)\s*/\s*(?P<total>\d+)\s*\((?P<loss>\d+(?:\.\d+)?)%\)",
    re.IGNORECASE,
)
_QUEUE_LINE = re.compile(
    r"\bqueue\s+(?P<queue>\d+)\s*:\s*"
    r"bytes=(?P<bytes>\d+)\s+packets=(?P<packets>\d+)\s+errors=(?P<errors>\d+)",
    re.IGNORECASE,
)


def parse_iperf_udp_receiver(output):
    """Parse the final iperf2 UDP server summary into Mbps and loss metrics."""
    matches = list(_IPERF_UDP_RECEIVER.finditer(output or ""))
    if not matches:
        return None
    match = matches[-1]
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
    """Return nonnegative per-queue counter deltas, omitting absent queues."""
    deltas = {}
    for queue_id, current in after.items():
        previous = before.get(queue_id, {"bytes": 0, "packets": 0, "errors": 0})
        deltas[queue_id] = {
            key: current[key] - previous.get(key, 0)
            for key in ("bytes", "packets", "errors")
        }
    return deltas
