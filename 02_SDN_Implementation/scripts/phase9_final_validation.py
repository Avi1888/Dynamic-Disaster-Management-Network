"""Run the final live diagnostics from an already-running Mininet CLI.

Usage at the Mininet prompt (topology is not restarted):
    py exec(open('scripts/phase9_final_validation.py').read(), dict(globals(), net=net))

This collects the existing probe's reachability, flow, queue, topology, and
REST evidence, then snapshots the active Ryu stdout log when it is a file.
It does not restart processes or change links, switches, or emergency state.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import sys


root = Path.cwd()
probe_path = root / "scripts" / "phase9_live_probe.py"
namespace = runpy.run_path(str(probe_path), init_globals={"net": net})
result = namespace["result"]
stamp = datetime.fromisoformat(result["timestamp_utc"]).strftime("%Y%m%dT%H%M%SZ")
evidence_dir = root / "evidence" / "phase9" / stamp

ryu_processes = []
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit():
        continue
    try:
        command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
            errors="replace"
        ).strip()
        if "ryu-manager" not in command:
            continue
        stdout_target = os.readlink(entry / "fd" / "1")
        source_path = Path(stdout_target)
        record = {"pid": int(entry.name), "command": command, "stdout": stdout_target}
        if source_path.is_file():
            log_copy = evidence_dir / "ryu_log_snapshot.log"
            shutil.copyfile(source_path, log_copy)
            record["snapshot"] = log_copy.name
            log_text = log_copy.read_text(errors="replace")
        else:
            log_text = ""
            record["snapshot"] = None
            record["note"] = "Ryu stdout is not a readable regular file."
        record["flow_error_count"] = len(re.findall(
            r"OpenFlow error type=\d+ code=\d+", log_text
        ))
        record["match_inconsistent_count"] = len(re.findall(
            r"OpenFlow error type=2 code=10", log_text
        ))
        ryu_processes.append(record)
    except (OSError, PermissionError):
        continue

summary = {
    "timestamp_utc": result["timestamp_utc"],
    "evidence_dir": str(evidence_dir),
    "host_count": len(result["hosts"]),
    "switch_count": len(result["switches"]),
    "link_count": len(result["links"]),
    "pingall_loss_percent": result["pingall"].get("packet_loss_percent"),
    "pingall_status": (
        "PASS" if result["pingall"].get("packet_loss_percent") == 0.0
        else "FAIL" if result["pingall"].get("packet_loss_percent") is not None
        else "NOT TESTED"
    ),
    "controller_status": result["controller_status"],
    "flow_tables_captured": sum(
        1 for row in result["flow_tables_after_ping"].values()
        if row.get("returncode") == 0
    ),
    "queue_stats_captured": sum(
        1 for row in result["queue_stats"].values()
        if row.get("returncode") == 0
    ),
    "ryu_processes": ryu_processes,
    "scope_note": (
        "This probe does not validate algorithm comparison, QoS bandwidth "
        "enforcement, or link failure/recovery. Flow-table and queue-stat "
        "command failures remain visible in live_diagnostics.json."
    ),
}
(evidence_dir / "final_validation_summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
)
(evidence_dir / "final_validation_summary.md").write_text(
    "# Consolidated Phase 9 live validation\n\n"
    f"- Timestamp (UTC): {summary['timestamp_utc']}\n"
    f"- Hosts / switches / links: {summary['host_count']} / "
    f"{summary['switch_count']} / {summary['link_count']}\n"
    f"- Pingall: {summary['pingall_status']} "
    f"({summary['pingall_loss_percent']}% loss)\n"
    f"- Flow tables captured: {summary['flow_tables_captured']}\n"
    f"- Queue statistics captured: {summary['queue_stats_captured']}\n"
    f"- Ryu process/log inspection: {json.dumps(ryu_processes, sort_keys=True)}\n\n"
    "This is live evidence for the checks listed above only. It does not prove "
    "routing-mode comparisons, emergency UDP counters, QoS bandwidth "
    "enforcement, or link recovery. See `live_diagnostics.json` and "
    "`final_validation_summary.json` for raw command results.\n",
    encoding="utf-8",
)
print("Consolidated Phase 9 validation saved to %s" % evidence_dir)
print("pingall=%s loss=%s%% flow_tables=%d queue_stats=%d" % (
    summary["pingall_status"], summary["pingall_loss_percent"],
    summary["flow_tables_captured"], summary["queue_stats_captured"],
))
