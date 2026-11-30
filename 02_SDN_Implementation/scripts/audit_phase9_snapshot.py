"""Summarize captured phase9 flow and queue counters without touching a live switch."""

import json
from pathlib import Path
import sys


snapshot = Path(sys.argv[1]).resolve()
data = json.loads((snapshot / "live_diagnostics.json").read_text(encoding="utf-8"))
summary_path = snapshot / "final_validation_summary.json"
summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
rows = [
    "# Phase 9 flow and queue snapshot audit",
    "",
    "- Evidence: `%s`" % snapshot,
    "- Hosts / switches / discovered links: %d / %d / %d" % (
        len(data["hosts"]), len(data["switches"]), len(data["links"])
    ),
    "- Pingall packet loss: %s%%" % data["pingall"].get("packet_loss_percent", "not measured"),
    "- Captured Ryu OpenFlow errors: %s (BAD_ACTION/MATCH_INCONSISTENT: %s)" % (
        sum(proc.get("flow_error_count", 0) for proc in summary.get("ryu_processes", [])),
        sum(proc.get("match_inconsistent_count", 0) for proc in summary.get("ryu_processes", [])),
    ),
    "",
    "## Flow tables",
    "",
    "| Switch | command | learned IPv4 DSCP flows | L2-only learned flows | priority 300 |",
    "|---|---:|---:|---:|---:|",
]
for switch, result in sorted(data["flow_tables_after_ping"].items()):
    lines = result.get("stdout", "").splitlines()
    learned = [line for line in lines if "cookie=0xd15a5701" in line]
    ipv4_dscp = [line for line in learned if "ip_dscp" in line and "nw_src=" in line]
    l2_only = [line for line in learned if "nw_src=" not in line]
    emergency = [line for line in lines if "priority=300" in line]
    rows.append("| %s | %s | %d | %d | %d |" % (
        switch, result.get("returncode"), len(ipv4_dscp), len(l2_only), len(emergency)
    ))

totals = {queue: {"bytes": 0, "packets": 0, "errors": 0} for queue in range(4)}
rows.extend([
    "",
    "## Queue statistics",
    "",
    "| Switch | command | queue 0 packets | queue 1 packets | queue 2 packets | queue 3 packets | errors |",
    "|---|---:|---:|---:|---:|---:|---:|",
])
for switch, result in sorted(data["queue_stats"].items()):
    local = {queue: 0 for queue in range(4)}
    errors = 0
    for line in result.get("stdout", "").splitlines():
        if " queue " not in line or ": bytes=" not in line:
            continue
        try:
            queue = int(line.split(" queue ", 1)[1].split(":", 1)[0])
            values = dict(part.split("=", 1) for part in line.split(": ", 1)[1].split(", "))
            packets = int(values["pkts"])
            byte_count = int(values["bytes"])
            queue_errors = int(values["errors"])
        except (ValueError, KeyError, IndexError):
            continue
        local[queue] = local.get(queue, 0) + packets
        totals.setdefault(queue, {"bytes": 0, "packets": 0, "errors": 0})
        totals[queue]["bytes"] += byte_count
        totals[queue]["packets"] += packets
        totals[queue]["errors"] += queue_errors
        errors += queue_errors
    rows.append("| %s | %s | %d | %d | %d | %d | %d |" % (
        switch, result.get("returncode"), local.get(0, 0), local.get(1, 0),
        local.get(2, 0), local.get(3, 0), errors
    ))
rows.extend(["", "Cumulative counters across the six captured switches:", ""])
for queue, values in sorted(totals.items()):
    rows.append("- Queue %d: %d packets, %d bytes, %d errors" % (
        queue, values["packets"], values["bytes"], values["errors"]
    ))
rows.extend([
    "",
    "Counters are cumulative snapshot values, not before/after deltas. The "
    "captured traffic was the ICMP all-host probe. Queue 1 therefore has no "
    "emergency UDP evidence. Nonzero queues show application, but do not "
    "establish bandwidth enforcement.",
    "",
])
output = snapshot / "flow_queue_audit.md"
output.write_text("\n".join(rows), encoding="utf-8")
print(output)
