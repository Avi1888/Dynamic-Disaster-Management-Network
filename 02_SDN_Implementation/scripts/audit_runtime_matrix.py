"""Read and summarize the captured phase9 runtime-matrix evidence."""

import json
from pathlib import Path
import re
import sys


folder = Path(sys.argv[1]).resolve()
data = json.loads((folder / "runtime_matrix_results.json").read_text(encoding="utf-8"))
lines = ["# Runtime matrix evidence audit", "", "Evidence folder: `%s`" % folder, ""]

lines.extend(["## Ping results", "", "| Phase | loss | elapsed seconds | interpretation |", "|---|---:|---:|---|"])
for mode in ("dijkstra", "ecmp", "congestion", "hybrid"):
    ping = data["algorithms"][mode]["pingall"]
    note = "mode baseline all-host probe"
    if mode == "ecmp" and ping["loss_percent"] == 100:
        note = "all-host probe failed during ECMP; inspect controller log for exception"
    lines.append("| %s | %.2f%% | %.3f | %s |" % (
        mode, ping["loss_percent"], ping["duration_seconds"], note
    ))
for phase, key in (("failure after S1-S2 down", "after_down_pingall"),
                   ("after S1-S2 restoration", "after_restore_pingall")):
    ping = data["link_failure"].get(key)
    if ping:
        note = "reduced reachability; not a recovery PASS" if ping["loss_percent"] else "all-host reachability"
        lines.append("| %s | %.2f%% | %.3f | %s |" % (
            phase, ping["loss_percent"], ping["duration_seconds"], note
        ))

def flow_summary(snapshot):
    rows = []
    for switch, result in snapshot.get("flows", {}).items():
        flows = [line for line in result.get("stdout", "").splitlines() if "cookie=" in line]
        app = [line for line in flows if "cookie=0xd15a5701" in line]
        queue_actions = [line for line in app if "set_queue:" in line]
        qids = sorted({int(value) for line in queue_actions for value in re.findall(r"set_queue:(\d+)", line)})
        emerg = [line for line in flows if re.search(r"priority=300(?:,|\s)", line)]
        normal = [line for line in app if re.search(r"priority=(100|200)(?:,|\s)", line)]
        packets = sum(int(value) for line in emerg for value in re.findall(r"n_packets=(\d+)", line))
        rows.append((switch, result.get("returncode"), len(app), len(normal), len(queue_actions), qids, len(emerg), packets))
    return rows

def queue_totals(snapshot):
    totals = {queue: {"packets": 0, "bytes": 0, "errors": 0} for queue in range(4)}
    for result in snapshot.get("queues", {}).values():
        for line in result.get("stdout", "").splitlines():
            match = re.search(r"queue (\d+): bytes=(\d+), pkts=(\d+), errors=(\d+)", line)
            if match:
                queue, byte_count, packets, errors = map(int, match.groups())
                item = totals.setdefault(queue, {"packets": 0, "bytes": 0, "errors": 0})
                item["bytes"] += byte_count
                item["packets"] += packets
                item["errors"] += errors
    return totals

def show_snapshot(name, snapshot):
    rows = flow_summary(snapshot)
    lines.extend(["", "### %s" % name, "", "| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |", "|---|---:|---:|---:|---:|---|---:|---:|"])
    for row in sorted(rows):
        lines.append("| %s | %s | %d | %d | %d | %s | %d | %d |" % (
            row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7]
        ))
    queues = queue_totals(snapshot)
    lines.append("")
    lines.append("Queue totals: " + "; ".join(
        "q%d=%d pkts/%d bytes/%d errors" % (qid, value["packets"], value["bytes"], value["errors"])
        for qid, value in sorted(queues.items())
    ))

for mode, entry in sorted(data["algorithms"].items()):
    show_snapshot("algorithm: " + mode, entry.get("switch_snapshot", {}))
for name in ("flows_before_load", "flows_after_load", "flows_after_off",
             "qos_disabled_before", "qos_disabled_snapshot"):
    snapshot = data["emergency_qos"].get(name)
    if snapshot:
        show_snapshot("emergency/QoS: " + name, snapshot)
for name in ("after_down_switch_snapshot", "after_restore_switch_snapshot"):
    snapshot = data["link_failure"].get(name)
    if snapshot:
        show_snapshot("link: " + name, snapshot)

lines.extend(["", "## Ryu log audit", ""])
for path in sorted(folder.glob("*_ryu.log")):
    text = path.read_text(errors="replace")
    exceptions = re.findall(r"([A-Za-z]+Error): ([^\n]+)", text)
    type2 = len(re.findall(r"OpenFlow error type=2 code=10", text))
    flow_errors = len(re.findall(r"OpenFlow error type=\d+ code=\d+", text))
    connected = sorted(set(re.findall(r"Switch ([0-9a-f]+) connected using OpenFlow 1\.3", text)))
    selected = {tag: len(re.findall(re.escape(tag), text)) for tag in (
        "DIJKSTRA selected route", "ECMP selected route", "CONGESTION selected route",
        "CONGESTION route", "HYBRID decision", "HYBRID route",
    )}
    topo = [line for line in text.splitlines() if "Topology change reason=" in line]
    lines.append("- `%s`: connected=%d, flow_errors=%d (type2/code10=%d), exceptions=%d, decisions=%s, topology_events=%d" % (
        path.name, len(connected), flow_errors, type2, len(exceptions), selected, len(topo)
    ))
    for error, message in sorted(set(exceptions)):
        if error == "UnboundLocalError":
            lines.append("  - Exception: `%s: %s`" % (error, message))

lines.extend(["", "## Emergency traffic and QoS load results", ""])
emergency = data["emergency_qos"]
for field in ("rest_on", "rest_off", "rest_final"):
    lines.append("- %s: %s" % (field, emergency.get(field)))
for field in ("class_traffic_concurrent", "qos_disabled_load"):
    load = emergency.get(field, {})
    lines.append("- %s: status=%s concurrent=%s" % (field, load.get("status"), load.get("concurrent")))
    for client in load.get("clients", []):
        client_text = client.get("output", "") + "\n" + client.get("server_output", "")
        rates = re.findall(r"([0-9.]+) Mbits/sec", client_text)
        loss = re.findall(r"(\d+)/(\d+) \(([^)]+)\)", client_text)
        lines.append("  - %s/%s port %s expected=%s client_rates_Mbps=%s receiver_loss=%s warnings=%s" % (
            client.get("source"), client.get("destination"), client.get("destination_port"),
            client.get("expected_class"), rates, loss,
            "yes" if "WARNING:" in client_text else "no",
        ))

lines.extend(["", "## Link event sequence", ""])
for line in (folder / "link_failure_ryu.log").read_text(errors="replace").splitlines():
    if "Topology change reason=" in line or "Confirmed link" in line or "port unavailable" in line:
        lines.append("- " + line)
lines.extend(["", "## Interpretation limits", "",
              "Ping loss is an observed result, not a pass criterion satisfied by controller reconnection. The ECMP controller exceptions directly explain its total ping failure. The S1-S2-down and post-restoration pingall results show partial loss; they do not establish successful failover or recovery. Queue counters and configured queues alone do not establish bandwidth enforcement. See raw JSON/snapshots and per-mode logs for full command output.", ""])
out = folder / "matrix_audit.md"
out.write_text("\n".join(lines), encoding="utf-8")
print(out)
