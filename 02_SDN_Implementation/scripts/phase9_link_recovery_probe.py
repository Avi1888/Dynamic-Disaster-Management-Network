"""Focused S1-S2 failover/recovery probe using the controller status API.

Run at the existing Mininet prompt from 02_SDN_Implementation:
    py exec(open('scripts/phase9_link_recovery_probe.py').read(), dict(globals(), net=net))

The probe does not restart Ryu or Mininet. It temporarily disables only the
configured S1-S2 link, waits for both Mininet and Ryu to report a stable
six-switch fabric (16 directed links while down), measures all 56 directed
host pairs, restores the link in a finally block, and measures again.

The controller must be running the package version that exposes GET
/topology/status. The API is read-only. Measurements are post-convergence
steady-state checks; they do not claim zero packet loss during the transition.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from controller.failures import managed_fabric_status, pairwise_ping_summary

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / "phase9" / (STAMP + "_link_recovery_probe")
OUT.mkdir(parents=True, exist_ok=False)
STATUS_URL = "http://127.0.0.1:8080/topology/status"
EXPECTED_HOSTS = {"h1", "h2", "r1", "r2", "p1", "p2", "srv1", "srv2"}
EXPECTED_SWITCHES = {"s1", "s2", "s3", "s4", "s5", "s6"}


def command(args, timeout=15):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, timeout=timeout, check=False)
    return {"argv": args, "returncode": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr}


def find_controller_pid():
    matches = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv = (proc / "cmdline").read_bytes().decode(errors="replace")
            if "ryu-manager" in argv and "controller/emergency_controller.py" in argv:
                matches.append(int(proc.name))
        except (OSError, PermissionError):
            continue
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one project Ryu process; found %d" % len(matches))
    return matches[0]


def controller_observation():
    request = Request(STATUS_URL, method="GET")
    with urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("Controller topology API returned HTTP %s" % response.status)
        payload = json.loads(response.read().decode("utf-8"))
    required = ("connected_switches", "connected_switch_count", "active_directed_links")
    missing = [key for key in required if key not in payload]
    if missing:
        raise RuntimeError("Controller topology API is missing fields: %s" % ", ".join(missing))
    return payload


def port_snapshot(details=True):
    ports = command(["ovs-vsctl", "--columns=name,status", "list", "Port"])
    bridges = command(["ovs-vsctl", "--columns=name,stp_enable", "list", "Bridge"])
    states, current = {}, None
    for line in ports["stdout"].splitlines():
        if line.startswith("name "):
            current = line.split(":", 1)[1].strip().strip('"')
        elif line.startswith("status ") and current:
            value = line.split(":", 1)[1].strip()
            match = re.search(r"stp_state=(\w+)", value)
            states[current] = {"raw": value, "stp_state": match.group(1) if match else None}
    bridge_states, current_bridge = {}, None
    for line in bridges["stdout"].splitlines():
        if line.startswith("name "):
            current_bridge = line.split(":", 1)[1].strip().strip('"')
        elif line.startswith("stp_enable ") and current_bridge:
            value = line.split(":", 1)[1].strip().lower()
            bridge_states[current_bridge] = value == "true" if value in ("true", "false") else None
    link_rows = []
    for link in net.links:
        item = {"intf1": link.intf1.name, "node1": link.intf1.node.name,
                "intf2": link.intf2.name, "node2": link.intf2.node.name}
        for key, intf in (("intf1_up", link.intf1), ("intf2_up", link.intf2)):
            try:
                item[key] = bool(intf.isUp())
            except Exception as exc:
                item[key] = "unavailable: %s" % exc
        link_rows.append(item)
    flows = {}
    if details:
        flows = {sw.name: command(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", sw.name])
                 for sw in net.switches}
    return {"ovs_port_command": ports, "stp_ports": states,
            "stp_enabled": bridge_states, "mininet_link_interfaces": link_rows,
            "flows": flows}


def wait_stable(edge, expected_link_up, timeout=120, required_samples=8):
    deadline = time.monotonic() + timeout
    previous, stable = None, 0
    latest = {}
    while time.monotonic() < deadline:
        ports = port_snapshot(details=False)
        observed = controller_observation()
        active = observed.get("active_directed_links")
        connected = observed.get("connected_switches", [])
        interface_states = (bool(edge.intf1.isUp()), bool(edge.intf2.isUp()))
        expected_down = () if expected_link_up else ((edge.intf1.name, edge.intf2.name),)
        topology_status = managed_fabric_status(
            [switch.name for switch in net.switches],
            ports["mininet_link_interfaces"],
            ports["stp_enabled"],
            ports["stp_ports"],
            expected_down_links=expected_down,
        )
        expected_directed_links = 18 if expected_link_up else 16
        connected_ready = (
            observed.get("connected_switch_count") == 6 and len(set(connected)) == 6
        )
        discovery_ready = active == expected_directed_links
        signature = (
            active,
            tuple(sorted(connected)),
            tuple(sorted((row.get("src_dpid"), row.get("src_port"),
                          row.get("dst_dpid"), row.get("dst_port"))
                         for row in observed.get("links", []))),
            tuple(sorted(ports["stp_enabled"].items())),
            tuple(sorted((name, value.get("stp_state"))
                         for name, value in ports["stp_ports"].items())),
            interface_states,
        )
        ready = topology_status["ready"] and connected_ready and discovery_ready
        stable = stable + 1 if ready and signature == previous else (1 if ready else 0)
        previous = signature
        reasons = list(topology_status["reasons"])
        if not connected_ready:
            reasons.append("Ryu has not connected all six switches")
        if not discovery_ready:
            reasons.append("Ryu reports %s directed links; expected %d" %
                           (active if active is not None else "unknown", expected_directed_links))
        if ready and stable < required_samples:
            reasons.append("waiting for stable controller/topology samples (%d/%d)" %
                           (stable, required_samples))
        latest = {
            "stable": stable >= required_samples,
            "stable_samples": stable,
            "active_directed_links": active,
            "connected_switches": connected,
            "controller_status": observed,
            "stp_ports": ports["stp_ports"],
            "stp_enabled": ports["stp_enabled"],
            "target_link_interfaces": [edge.intf1.name, edge.intf2.name],
            "target_link_up": interface_states,
            "controller_discovery_ready": discovery_ready,
            "topology_status": topology_status,
            "convergence_reasons": reasons,
        }
        if latest["stable"]:
            latest["wait_seconds"] = round(timeout - max(0, deadline - time.monotonic()), 2)
            return latest
        time.sleep(1)
    latest.update({"stable": False, "wait_seconds": timeout})
    return latest


def pairwise_pings(warmup=True, count=3):
    pattern = re.compile(r"(\d+) packets transmitted,\s*(\d+) received")
    results = []
    for source in net.hosts:
        for destination in net.hosts:
            if source is destination:
                continue
            if warmup:
                source.cmd("ping -n -c 1 -W 1 %s >/dev/null 2>&1" % destination.IP())
            output = source.cmd(
                "ping -n -c %d -W 1 %s" % (count, destination.IP())
            )
            match = pattern.search(output)
            sent = int(match.group(1)) if match else None
            received = int(match.group(2)) if match else None
            results.append({
                "src": source.name, "src_ip": source.IP(),
                "dst": destination.name, "dst_ip": destination.IP(),
                "sent": sent, "received": received,
                "loss_percent": (100.0 * (sent - received) / sent) if sent else None,
                "output": output,
            })
    return results


def phase_summary(convergence, pairwise):
    aggregate = pairwise_ping_summary(pairwise)
    complete = len(pairwise) == 56 and all(
        row.get("sent") == 3 and isinstance(row.get("received"), int)
        for row in pairwise
    )
    return {
        **aggregate,
        "metrics_complete": complete,
        "zero_loss_after_convergence": (
            convergence.get("stable") is True
            and complete
            and aggregate.get("loss_percent") == 0
        ),
    }


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")


if {host.name for host in net.hosts} != EXPECTED_HOSTS:
    raise RuntimeError("Unexpected Mininet hosts; refusing to change link state")
if {switch.name for switch in net.switches} != EXPECTED_SWITCHES:
    raise RuntimeError("Unexpected Mininet switches; refusing to change link state")

controller_pid = find_controller_pid()
initial_controller_status = controller_observation()  # fail before any link change if API is unavailable
if initial_controller_status.get("connected_switch_count") != 6:
    raise RuntimeError("Controller does not report all six switches connected")
if initial_controller_status.get("active_directed_links") != 18:
    raise RuntimeError("Controller does not report all 18 directed links; refusing to start failover test")

edge = next((link for link in net.links
             if {link.intf1.node.name, link.intf2.node.name} == {"s1", "s2"}), None)
if edge is None:
    raise RuntimeError("S1-S2 link is absent; refusing to continue")

link_state = {
    "started_utc": datetime.now(timezone.utc).isoformat(),
    "controller_pid": controller_pid,
    "controller_status_url": STATUS_URL,
    "initial_controller_status": initial_controller_status,
    "link": [edge.intf1.name, edge.intf2.name],
    "measurement_note": "Pairwise measurements are taken after stable convergence; transient outage loss is not measured by these phases.",
    "phases": {},
}
is_down = False
probe_error = None
restore_error = None

try:
    for phase in ("before", "down", "restored"):
        if phase == "down":
            is_down = True
            net.configLinkStatus("s1", "s2", "down")
            link_state["down_requested_utc"] = datetime.now(timezone.utc).isoformat()
        elif phase == "restored":
            net.configLinkStatus("s1", "s2", "up")
            is_down = False
            link_state["restore_requested_utc"] = datetime.now(timezone.utc).isoformat()

        convergence = wait_stable(edge, phase != "down")
        if not convergence["stable"]:
            probe_error = RuntimeError("Controller-managed fabric did not converge for phase %s" % phase)
            phase_data = {
                "captured_utc": datetime.now(timezone.utc).isoformat(),
                "convergence": convergence,
                "link_state": port_snapshot(details=True),
                "measurement_skipped": str(probe_error),
                "pingall": pairwise_ping_summary([]),
                "pairwise_pings": [],
                "controller": controller_observation(),
            }
            link_state["phases"][phase] = phase_data
            save("%s.json" % phase, phase_data)
            break

        pairwise = pairwise_pings(warmup=True, count=3)
        phase_data = {
            "captured_utc": datetime.now(timezone.utc).isoformat(),
            "convergence": convergence,
            "link_state": port_snapshot(details=True),
            "pingall": pairwise_ping_summary(pairwise),
            "pairwise_pings": pairwise,
            "phase_summary": phase_summary(convergence, pairwise),
            "controller": controller_observation(),
        }
        link_state["phases"][phase] = phase_data
        save("%s.json" % phase, phase_data)
finally:
    if is_down:
        try:
            net.configLinkStatus("s1", "s2", "up")
            is_down = False
            link_state["cleanup_restore_utc"] = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            restore_error = exc
            link_state["cleanup_restore_error"] = "%s: %s" % (type(exc).__name__, exc)

link_state["finished_utc"] = datetime.now(timezone.utc).isoformat()
if probe_error is not None:
    link_state["error"] = str(probe_error)
link_state["phase_summary"] = {
    name: data.get("phase_summary", {"status": "NOT TESTED"})
    for name, data in link_state["phases"].items()
}
save("link_recovery_results.json", link_state)
print("Link recovery evidence: %s" % OUT)
for phase, item in link_state["phases"].items():
    summary = item.get("phase_summary", {})
    print("%s: stable=%s loss=%s pair_failures=%s/56 zero_loss=%s" % (
        phase,
        item.get("convergence", {}).get("stable"),
        summary.get("loss_percent"),
        summary.get("pair_failures"),
        summary.get("zero_loss_after_convergence"),
    ))
if probe_error is not None:
    raise probe_error
if restore_error is not None:
    raise RuntimeError("CRITICAL: failed to restore S1-S2 link; inspect Mininet/OVS immediately") from restore_error
