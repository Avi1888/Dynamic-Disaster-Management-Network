"""Batch live Phase 9 tests from the existing Mininet CLI.

Usage (from 02_SDN_Implementation at the current Mininet prompt):
    py exec(open('scripts/phase9_runtime_matrix.py').read(), dict(globals(), net=net))

This restarts only the detected Ryu process for algorithm/QoS variants. It
does not restart Mininet. The script tests each routing setting, high and low
H1-H2 offered loads, connected emergency ON/OFF with three simultaneous
traffic classes, a QoS-enabled/disabled comparison, and a temporary S1-S2
outage. It restores the link and leaves Ryu on Dijkstra with QoS enabled even
when a test raises.
Allow several minutes for controller reconnections and full-fabric discovery.
"""

from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from urllib.request import Request, urlopen

from controller.failures import managed_fabric_status, topology_observation_ready


ROOT = Path.cwd()
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / "phase9" / (STAMP + "_runtime_matrix")
OUT.mkdir(parents=True, exist_ok=False)
API = "http://127.0.0.1:8080/emergency"
RYU_RE = re.compile(r"Switch ([0-9a-f]+) connected using OpenFlow 1\.3")
FLOW_ERROR_RE = re.compile(r"OpenFlow error type=(\d+) code=(\d+)")
EXPECTED_INTER_SWITCH_LINKS = 9
EXPECTED_DIRECTED_LINKS = 18
EXPECTED_PAIRWISE_PAIRS = 8 * 7
QOS_COMPARISON_OFFERED_RATE = "50M"
QOS_COMPARISON_DURATION_SECONDS = 12
CONTROLLER_SETTING_ENV = (
    "SDN_STATS_INTERVAL",
    "SDN_STATS_MAX_AGE",
    "SDN_CONGESTION_WEIGHT",
    "SDN_CONGESTION_THRESHOLD",
    "SDN_HYBRID_CONGESTION_THRESHOLD",
    "SDN_HYBRID_HYSTERESIS",
    "SDN_DEFAULT_LINK_BPS",
)


def controller_environment(base_environment, running_settings, algorithm, qos_enabled):
    """Keep the live controller's policy settings while changing test modes."""
    env = dict(base_environment)
    for name in CONTROLLER_SETTING_ENV:
        env.pop(name, None)
        if name in running_settings:
            env[name] = running_settings[name]
    env["SDN_ROUTING_ALGORITHM"] = algorithm
    env["SDN_QOS_ENABLED"] = "1" if qos_enabled else "0"
    return env


def proc_info():
    matches = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
            argv = [part.decode(errors="replace") for part in raw.split(b"\0") if part]
            if "ryu-manager" in " ".join(argv) and any(
                arg.endswith("controller/emergency_controller.py") for arg in argv
            ):
                env = {}
                for item in (entry / "environ").read_bytes().split(b"\0"):
                    if b"=" in item:
                        key, value = item.split(b"=", 1)
                        env[key.decode(errors="replace")] = value.decode(errors="replace")
                matches.append({"pid": int(entry.name), "argv": argv, "env": env})
        except (OSError, PermissionError):
            continue
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one running project Ryu process; found %d" % len(matches))
    return matches[0]


original = proc_info()
if hasattr(os, "geteuid") and os.geteuid() != 0:
    raise RuntimeError("Run from the existing root Mininet CLI so controlled Ryu/OVS tests can be restored safely")
host_names = {host.name for host in net.hosts}
switch_names = {switch.name for switch in net.switches}
if host_names != {"h1", "h2", "r1", "r2", "p1", "p2", "srv1", "srv2"} or switch_names != {
    "s1", "s2", "s3", "s4", "s5", "s6"
}:
    raise RuntimeError("The current Mininet net object does not match the expected six-switch/eight-host topology")
original_algorithm = original["env"].get("SDN_ROUTING_ALGORITHM")
original_qos = original["env"].get("SDN_QOS_ENABLED")
python_exe = original["argv"][0]
ryu_args = original["argv"][1:]
if not any(arg.endswith("controller/emergency_controller.py") for arg in ryu_args):
    raise RuntimeError("Could not preserve the running controller command line")
current_pid = original["pid"]
current_child = None
mininet_pid = None
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit():
        continue
    try:
        if "topology/disaster_topology.py" in (entry / "cmdline").read_bytes().decode(errors="replace"):
            mininet_pid = int(entry.name)
            break
    except (OSError, PermissionError):
        continue
state = {
    "started_utc": datetime.now(timezone.utc).isoformat(),
    "original_ryu_pid": current_pid,
    "original_algorithm_env": original_algorithm,
    "original_qos_env": original_qos,
    "mininet_pid": mininet_pid,
    "algorithms": {},
    "emergency_qos": {},
    "link_failure": {},
    "cleanup": [],
}
link_is_down = False
servers = []


def stop_controller():
    global current_pid, current_child
    if current_pid is None:
        return
    try:
        if current_child is not None and current_child.poll() is None:
            current_child.terminate()
            current_child.wait(timeout=8)
        elif Path("/proc/%d/cmdline" % current_pid).exists():
            os.kill(current_pid, signal.SIGTERM)
            deadline = time.monotonic() + 8
            while Path("/proc/%d/cmdline" % current_pid).exists() and time.monotonic() < deadline:
                time.sleep(0.1)
    except ProcessLookupError:
        pass
    except Exception as exc:
        raise RuntimeError("Could not stop only Ryu PID %s: %s" % (current_pid, exc))
    current_pid, current_child = None, None


def start_controller(algorithm, qos_enabled, label):
    global current_pid, current_child
    stop_controller()
    log_path = OUT / (label + "_ryu.log")
    env = controller_environment(os.environ, original["env"], algorithm, qos_enabled)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    state.setdefault("controller_configs", {})[label] = {
        "algorithm": algorithm,
        "qos_enabled": qos_enabled,
        "hybrid_congestion_threshold": env.get("SDN_HYBRID_CONGESTION_THRESHOLD", "0.70"),
        "hybrid_hysteresis": env.get("SDN_HYBRID_HYSTERESIS", "0.10"),
        "stats_interval_seconds": env.get("SDN_STATS_INTERVAL", "5"),
        "stats_max_age_seconds": env.get("SDN_STATS_MAX_AGE", "15"),
        "default_link_bps": env.get("SDN_DEFAULT_LINK_BPS", "100000000"),
        "congestion_weight": env.get("SDN_CONGESTION_WEIGHT", "10"),
        "congestion_threshold": env.get("SDN_CONGESTION_THRESHOLD", "0.10"),
    }
    log = log_path.open("w", encoding="utf-8", buffering=1)
    try:
        current_child = subprocess.Popen(
            [python_exe] + ryu_args, cwd=str(ROOT), env=env,
            stdout=log, stderr=subprocess.STDOUT, close_fds=True,
        )
    finally:
        log.close()
    current_pid = current_child.pid
    deadline = time.monotonic() + 35
    connected = set()
    while time.monotonic() < deadline:
        if current_child.poll() is not None:
            raise RuntimeError("Ryu %s exited; inspect %s" % (label, log_path))
        try:
            log_text = log_path.read_text(errors="replace")
        except OSError:
            log_text = ""
        connected.update(RYU_RE.findall(log_text))
        if len(connected) == 6:
            break
        time.sleep(0.25)
    if len(connected) != 6:
        raise RuntimeError("Ryu %s reconnected %d/6 switches; inspect %s" % (label, len(connected), log_path))
    time.sleep(4)  # allow Ryu link discovery to refresh after switch reconnects
    return log_path


def rest(method="GET", mode=None):
    url = API + ("/" + mode if mode else "/status")
    request = Request(url, method=method)
    with urlopen(request, timeout=10) as response:
        return {"status": response.status, "body": response.read().decode(errors="replace")}


def set_emergency_mode(mode):
    response = rest("POST", mode)
    try:
        actual_mode = json.loads(response["body"]).get("emergency_mode")
    except (KeyError, json.JSONDecodeError) as exc:
        raise RuntimeError("Emergency API returned invalid state for mode %s" % mode) from exc
    expected_mode = mode.upper()
    if response["status"] != 200 or actual_mode != expected_mode:
        raise RuntimeError(
            "Emergency API did not set mode %s (status=%s body=%s)"
            % (expected_mode, response["status"], response["body"])
        )
    return response


def run_pingall():
    capture = io.StringIO()
    started = time.monotonic()
    with redirect_stdout(capture):
        loss = net.pingAll(timeout=1)
    return {
        "loss_percent": loss,
        "delivery_percent": 100.0 - loss,
        "duration_seconds": round(time.monotonic() - started, 3),
        "stdout": capture.getvalue(),
    }


def wait_for_utilization_readiness(log_path, timeout=35, stable_seconds=5):
    """Wait until every discovered inter-switch egress has fresh deltas."""
    deadline = time.monotonic() + timeout
    ready_since = None
    latest = None
    pattern = re.compile(
        r"Port utilization readiness usable=(\d+)/(\d+) active_inter_switch_egress_ports"
    )
    while time.monotonic() < deadline:
        matches = pattern.findall(log_path.read_text(errors="replace"))
        if matches:
            usable, total = map(int, matches[-1])
            latest = {"usable_ports": usable, "total_ports": total}
            if total > 0 and usable == total:
                if ready_since is None:
                    ready_since = time.monotonic()
                if time.monotonic() - ready_since >= stable_seconds:
                    return {"ready": True, "stable_seconds": stable_seconds, **latest}
            else:
                ready_since = None
        time.sleep(0.5)
    return {"ready": False, "timeout_seconds": timeout, **(latest or {})}


def command(args, timeout=15):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, timeout=timeout, check=False)
    return {"argv": args, "returncode": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr}


def snapshot_switches(label):
    record = {"flows": {}, "queues": {}}
    for switch in net.switches:
        record["flows"][switch.name] = command(
            ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch.name]
        )
        record["queues"][switch.name] = command(
            ["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", switch.name]
        )
    (OUT / (label + "_switch_snapshot.json")).write_text(
        json.dumps(record, indent=2, sort_keys=True), encoding="utf-8"
    )
    return record


def pairwise_ping_matrix(count=3, timeout=1):
    """Capture each directed source/destination test instead of only a total."""
    records = []
    pattern = re.compile(r"(\d+) packets transmitted,\s*(\d+) received")
    for source in net.hosts:
        for destination in net.hosts:
            if source is destination:
                continue
            output = source.cmd(
                "ping -n -c %d -W %d %s" % (count, timeout, destination.IP())
            )
            match = pattern.search(output)
            transmitted = int(match.group(1)) if match else None
            received = int(match.group(2)) if match else None
            records.append({
                "source": source.name, "source_ip": source.IP(),
                "destination": destination.name, "destination_ip": destination.IP(),
                "transmitted": transmitted, "received": received,
                "loss_percent": (100.0 * (transmitted - received) / transmitted)
                    if transmitted else None,
                "returncode": 0 if received == transmitted and transmitted else 1,
                "output": output,
            })
    return records


def capture_link_state(details=True):
    ports = command(["ovs-vsctl", "--columns=name,status", "list", "Port"])
    bridges = command(["ovs-vsctl", "--columns=name,stp_enable", "list", "Bridge"])
    stp_enabled = {}
    current_bridge = None
    for line in bridges["stdout"].splitlines():
        if line.startswith("name "):
            current_bridge = line.split(":", 1)[1].strip().strip('"')
        elif line.startswith("stp_enable ") and current_bridge:
            value = line.split(":", 1)[1].strip().lower()
            stp_enabled[current_bridge] = value == "true" if value in ("true", "false") else None
    switch_ports = {}
    current_name = None
    for line in ports["stdout"].splitlines():
        if line.startswith("name "):
            current_name = line.split(":", 1)[1].strip().strip('"')
        elif line.startswith("status ") and current_name:
            status = line.split(":", 1)[1].strip()
            state_match = re.search(r"stp_state=(\w+)", status)
            switch_ports[current_name] = {
                "status": status,
                "stp_state": state_match.group(1) if state_match else None,
            }
    links = []
    switch_port_details = {}
    for link in net.links:
        row = {"intf1": link.intf1.name, "node1": link.intf1.node.name,
               "intf2": link.intf2.name, "node2": link.intf2.node.name}
        for key, intf in (("intf1_up", link.intf1), ("intf2_up", link.intf2)):
            try:
                row[key] = bool(intf.isUp())
            except Exception as exc:
                row[key] = "unavailable: %s" % exc
        links.append(row)
    if details:
        switch_port_details = {
            switch.name: command(["ovs-ofctl", "-O", "OpenFlow13", "dump-ports-desc", switch.name])
            for switch in net.switches
        }
    return {"ovs_ports": ports, "stp_ports": switch_ports,
            "stp_enabled": stp_enabled,
            "switches": [switch.name for switch in net.switches],
            "mininet_links": links, "openflow_port_descriptions": switch_port_details}


def forwarding_topology_status(
    switch_names, mininet_links, stp_ports, stp_enabled,
    expected_down_links=(),
):
    """Require controller-managed full-mesh readiness, not an STP tree."""
    return managed_fabric_status(
        switch_names,
        mininet_links,
        stp_enabled,
        stp_ports=stp_ports,
        expected_down_links=expected_down_links,
        expected_links=EXPECTED_INTER_SWITCH_LINKS,
    )


def wait_for_topology_convergence(
    log_path, timeout=120, stable_samples=6, expected_down_links=()
):
    """Wait for stable live links and controller-managed broadcast readiness."""
    deadline = time.monotonic() + timeout
    previous = None
    stable_count = 0
    last = {}
    while time.monotonic() < deadline:
        port_state = capture_link_state(details=False)
        log_text = log_path.read_text(errors="replace")
        link_counts = re.findall(r"active_directed_links=(\d+)", log_text)
        connected = sorted(set(RYU_RE.findall(log_text)))
        active_count = int(link_counts[-1]) if link_counts else 0
        expected_directed_links = (
            EXPECTED_DIRECTED_LINKS - 2 * len(expected_down_links)
        )
        topology_status = forwarding_topology_status(
            port_state.get("switches", ()),
            port_state.get("mininet_links", ()),
            port_state.get("stp_ports", {}),
            port_state.get("stp_enabled", {}),
            expected_down_links,
        )
        stp_signature = tuple(sorted(
            (name, repr(item.get("stp_state")))
            for name, item in port_state["stp_ports"].items()
        ))
        link_signature = tuple(sorted(
            (
                link.get("intf1", ""),
                link.get("intf2", ""),
                link.get("node1", ""),
                link.get("node2", ""),
                repr(link.get("intf1_up")),
                repr(link.get("intf2_up")),
            )
            for link in port_state.get("mininet_links", ())
            if link.get("node1") in port_state.get("switches", ())
            and link.get("node2") in port_state.get("switches", ())
        ))
        event_count = len(re.findall(r"Topology change reason=", log_text))
        signature = (
            tuple(sorted(port_state.get("switches", ()))),
            tuple(sorted(port_state.get("stp_enabled", {}).items())),
            stp_signature,
            link_signature,
        )

        discovery_ready = topology_observation_ready(
            active_count, connected, 6, expected_directed_links
        )
        discovery_diagnostic = None
        if not discovery_ready:
            discovery_diagnostic = (
                "Ryu discovery reports %d/%d directed links and %d/6 connected switches"
                % (active_count, expected_directed_links, len(connected))
            )
        ready = topology_status["ready"] and discovery_ready
        if ready and signature == previous:
            stable_count += 1
        elif ready:
            stable_count = 1
        else:
            stable_count = 0
        previous = signature
        if topology_status["reasons"]:
            convergence_reasons = topology_status["reasons"]
        elif discovery_diagnostic:
            convergence_reasons = [discovery_diagnostic]
        elif stable_count < stable_samples:
            convergence_reasons = [
                "waiting for stable topology samples (%d/%d)"
                % (stable_count, stable_samples)
            ]
        else:
            convergence_reasons = []
        last = {
            "active_directed_links": active_count,
            "connected_switches": connected,
            "stp_ports": port_state["stp_ports"],
            "stp_enabled": port_state.get("stp_enabled", {}),
            "controller_discovery_ready": discovery_ready,
            "controller_discovery_diagnostic": discovery_diagnostic,
            "topology_status": topology_status,
            "convergence_reasons": convergence_reasons,
            "topology_event_count": event_count,
            "stable_samples": stable_count,
        }
        if stable_count >= stable_samples:
            return {"stable": True, "wait_seconds": round(timeout - max(0, deadline-time.monotonic()), 2), **last}
        time.sleep(1)
    return {"stable": False, "wait_seconds": timeout, **last}


def summarize_link_failure(before, down, restored):
    """Report outage continuity and post-restoration recovery independently."""
    def phase_summary(phase):
        pairwise = phase.get("pairwise_pings") or []
        pairwise_losses = [item.get("loss_percent") for item in pairwise]
        pingall_loss = phase.get("pingall", {}).get("loss_percent")
        metrics_complete = (
            isinstance(pingall_loss, (int, float))
            and len(pairwise_losses) == EXPECTED_PAIRWISE_PAIRS
            and all(isinstance(loss, (int, float)) for loss in pairwise_losses)
        )
        failed_pairs = sum(
            not isinstance(loss, (int, float)) or loss != 0
            for loss in pairwise_losses
        )
        stable = phase.get("convergence", {}).get("stable") is True
        zero_loss = (
            stable
            and metrics_complete
            and pingall_loss == 0
            and failed_pairs == 0
        )
        return {
            "convergence_stable": stable,
            "pingall_loss_percent": pingall_loss,
            "pairwise_failed_pairs": failed_pairs,
            "pairwise_pairs": len(pairwise_losses),
            "metrics_complete": metrics_complete,
            "zero_loss": zero_loss,
        }

    phases = {
        "before": phase_summary(before),
        "down": phase_summary(down),
        "restored": phase_summary(restored),
    }
    if phases["down"]["zero_loss"]:
        failover_status = "PASS"
    elif phases["down"]["convergence_stable"] and phases["down"]["metrics_complete"]:
        failover_status = "DEGRADED"
    else:
        failover_status = "FAIL"
    recovery_status = "PASS" if phases["restored"]["zero_loss"] else "FAIL"
    baseline_status = "PASS" if phases["before"]["zero_loss"] else "FAIL"

    if (
        baseline_status == "PASS"
        and failover_status == "PASS"
        and recovery_status == "PASS"
    ):
        status = "PASS"
    elif recovery_status == "PASS" and failover_status == "DEGRADED":
        loss = phases["down"]["pingall_loss_percent"]
        if loss:
            outage_detail = "outage pingall loss was %.3f%%" % loss
        else:
            failed = phases["down"]["pairwise_failed_pairs"]
            total = phases["down"]["pairwise_pairs"]
            outage_detail = "outage pairwise failures were %d/%d" % (failed, total)
        status = (
            "FAIL: %s; post-restoration recovery PASS" % outage_detail
        )
    elif recovery_status != "PASS":
        status = "FAIL: post-restoration recovery did not meet zero-loss criteria"
    else:
        status = (
            "FAIL: baseline or outage phase did not meet zero-loss criteria; "
            "post-restoration recovery PASS"
        )

    return {
        "status": status,
        "baseline_status": baseline_status,
        "failover_status": failover_status,
        "recovery_status": recovery_status,
        "phase_summary": phases,
    }


def capture_failure_phase(label, log_path):
    expected_down_links = ()
    if label == "down":
        # Exempt only the S1-S2 edge intentionally disabled for this phase.
        link = state.get("link_failure", {}).get("link", {})
        if link.get("endpoint_a") and link.get("endpoint_b"):
            expected_down_links = ((link["endpoint_a"], link["endpoint_b"]),)
    convergence = wait_for_topology_convergence(
        log_path, expected_down_links=expected_down_links
    )
    record = {
        "label": label,
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "convergence": convergence,
        "link_state": capture_link_state(),
        "pingall": run_pingall(),
        "pairwise_pings": pairwise_ping_matrix(),
        "switch_snapshot": snapshot_switches("link_%s" % label),
        "controller_events_routes": read_log(log_path),
    }
    save_json("link_%s_diagnostics.json" % label, record)
    return record


def read_log(path):
    text = path.read_text(errors="replace")
    errors = FLOW_ERROR_RE.findall(text)
    return {
        "path": path.name,
        "flow_error_count": len(errors),
        "bad_action_match_inconsistent_count": sum(
            1 for error_type, code in errors if (error_type, code) == ("2", "10")
        ),
        "connected_switches": sorted(set(RYU_RE.findall(text))),
        "routing_decisions": [
            line for line in text.splitlines()
            if any(tag in line for tag in (
                "DIJKSTRA selected route", "ECMP selected route",
                "CONGESTION selected route", "HYBRID decision", "HYBRID route",
                "CONGESTION route",
            ))
        ],
        "topology_events": [line for line in text.splitlines() if "Topology change reason=" in line],
    }


def run_iperf(src_name, dst_name, port, offered="50M", duration=10):
    src, dst = net.get(src_name), net.get(dst_name)
    if not src.cmd("command -v iperf").strip() or not dst.cmd("command -v iperf").strip():
        return {"status": "NOT TESTED", "reason": "iperf v2 not installed in both Mininet hosts"}
    server = dst.popen(["iperf", "-s", "-u", "-p", str(port)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    servers.append(server)
    time.sleep(0.5)
    client = src.popen(
        ["iperf", "-c", dst.IP(), "-u", "-p", str(port), "-t", str(duration), "-b", offered],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    result = {"source": src_name, "destination": dst_name, "port": port,
              "offered_rate": offered, "duration_seconds": duration}
    try:
        output, _ = client.communicate(timeout=duration + 12)
        result.update({"status": "COMPLETED" if client.returncode == 0 else "FAIL",
                       "returncode": client.returncode, "output": output})
    except subprocess.TimeoutExpired:
        client.kill()
        output, _ = client.communicate()
        result.update({"status": "FAIL", "reason": "iperf client timed out", "output": output})
    finally:
        try:
            server.terminate()
            server_output, _ = server.communicate(timeout=2)
        except Exception:
            server_output = ""
            try:
                server.kill()
            except Exception:
                pass
        if server in servers:
            servers.remove(server)
        result["server_output"] = server_output
    return result


def run_parallel_iperf(specs, offered="50M", duration=12):
    """Run UDP clients concurrently to contend on the shared S1-H1 egress."""
    for src_name, dst_name, port, traffic_class in specs:
        src, dst = net.get(src_name), net.get(dst_name)
        if not src.cmd("command -v iperf").strip() or not dst.cmd("command -v iperf").strip():
            return {"status": "NOT TESTED", "reason": "iperf v2 unavailable"}
    running_servers = []
    running_clients = []
    records = []
    try:
        for src_name, dst_name, port, traffic_class in specs:
            dst = net.get(dst_name)
            server = dst.popen(["iperf", "-s", "-u", "-p", str(port)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            servers.append(server)
            running_servers.append((port, server))
        time.sleep(0.75)
        for src_name, dst_name, port, traffic_class in specs:
            src, dst = net.get(src_name), net.get(dst_name)
            client = src.popen(
                ["iperf", "-c", dst.IP(), "-u", "-p", str(port),
                 "-t", str(duration), "-b", offered],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            running_clients.append((src_name, dst_name, port, traffic_class, client))
        for src_name, dst_name, port, traffic_class, client in running_clients:
            try:
                output, _ = client.communicate(timeout=duration + 15)
                result = {"status": "COMPLETED" if client.returncode == 0 else "FAIL",
                          "returncode": client.returncode, "output": output}
            except subprocess.TimeoutExpired:
                client.kill()
                output, _ = client.communicate()
                result = {"status": "FAIL", "reason": "iperf client timed out", "output": output}
            records.append({"source": src_name, "destination": dst_name,
                            "destination_port": port, "expected_class": traffic_class,
                            "offered_rate": offered, "duration_seconds": duration,
                            **result})
    finally:
        for port, server in running_servers:
            try:
                server.terminate()
                output, _ = server.communicate(timeout=2)
            except Exception:
                output = ""
                try:
                    server.kill()
                except Exception:
                    pass
            for record in records:
                if record["destination_port"] == port:
                    record["server_output"] = output
            if server in servers:
                servers.remove(server)
    return {"status": "COMPLETED", "concurrent": True, "clients": records}


def qos_comparison_traffic_specs():
    return (
        ("r1", "h1", 5001, "hospital_emergency"),
        ("r2", "h1", 5204, "rescue"),
        ("p1", "h1", 5203, "public_best_effort"),
    )


def run_qos_comparison_load():
    return run_parallel_iperf(
        qos_comparison_traffic_specs(),
        QOS_COMPARISON_OFFERED_RATE,
        QOS_COMPARISON_DURATION_SECONDS,
    )


def run_qos_disabled_comparison():
    """Compare the same classified traffic with controller queue actions off."""
    phase = state["emergency_qos"]
    baseline = run_pingall()
    phase["qos_disabled_baseline_pingall"] = baseline
    if baseline["loss_percent"] != 0:
        phase["qos_disabled_status"] = (
            "NOT TESTED: baseline connectivity failed after controller restart"
        )
        phase["qos_disabled_load"] = {
            "status": "NOT TESTED", "reason": "baseline pingall was not clean"
        }
        return

    try:
        phase["qos_disabled_rest_on"] = set_emergency_mode("on")
        phase["qos_disabled_status"] = (
            "COMPARISON: emergency mode ON; queue actions disabled"
        )
        phase["qos_disabled_before"] = snapshot_switches("qos_disabled_before")
        phase["qos_disabled_load"] = run_qos_comparison_load()
        phase["qos_disabled_snapshot"] = snapshot_switches("qos_disabled")
    finally:
        phase["qos_disabled_rest_off"] = set_emergency_mode("off")


def save_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


try:
    # Independently select each routing mode and generate live traffic.
    for algorithm in ("dijkstra", "ecmp", "congestion", "hybrid"):
        log_path = start_controller(algorithm, True, algorithm)
        entry = {}
        entry["topology_readiness"] = wait_for_topology_convergence(log_path)
        if not entry["topology_readiness"]["stable"]:
            raise RuntimeError(
                "Ryu did not discover the complete six-switch/18-directed-link "
                "fabric for %s: %s"
                % (algorithm, entry["topology_readiness"].get("convergence_reasons"))
            )
        if algorithm in ("congestion", "hybrid"):
            # Do not characterize counter warm-up as an algorithm fallback.
            # Fresh utilization requires two counter replies and may need a
            # new sample cycle after topology events invalidate measurements.
            entry["utilization_readiness"] = wait_for_utilization_readiness(log_path)
            if (
                not entry["utilization_readiness"].get("ready")
                or entry["utilization_readiness"].get("usable_ports") != 18
                or entry["utilization_readiness"].get("total_ports") != 18
            ):
                raise RuntimeError(
                    "Ryu did not provide fresh utilization for all 18 active "
                    "inter-switch egress ports before %s: %s"
                    % (algorithm, entry["utilization_readiness"])
                )
        entry["pingall"] = run_pingall()
        if algorithm in ("congestion", "hybrid"):
            # A sustained best-effort load gives the 5-second port-stat loop
            # time to observe utilization. This does not assume a route change.
            entry["offered_load"] = run_iperf("h1", "h2", 55201, "120M", 16)
        if algorithm == "hybrid":
            # A new transport tuple probes the low-congestion exit side of
            # the default hysteresis after the high offered-load sample.
            entry["low_offered_load"] = run_iperf("h1", "h2", 55202, "10M", 16)
        entry["switch_snapshot"] = snapshot_switches(algorithm)
        entry["controller_log"] = read_log(log_path)
        entry["rest_status"] = rest()
        state["algorithms"][algorithm] = entry
        save_json("routing_matrix.json", state["algorithms"])

    # Emergency and three-class traffic test on Dijkstra with QoS enabled.
    log_path = start_controller("dijkstra", True, "emergency_qos_enabled")
    state["emergency_qos"]["topology_readiness"] = wait_for_topology_convergence(log_path)
    if not state["emergency_qos"]["topology_readiness"]["stable"]:
        raise RuntimeError("Ryu did not discover the complete fabric before emergency/QoS testing")
    baseline_ping = run_pingall()
    state["emergency_qos"]["baseline_pingall"] = baseline_ping
    state["emergency_qos"]["rest_on"] = set_emergency_mode("on")
    state["emergency_qos"]["qos_enabled_status"] = (
        "COMPARISON: emergency mode ON; queue actions enabled"
    )
    state["emergency_qos"]["flows_before_load"] = snapshot_switches("emergency_on_before_load")
    state["emergency_qos"]["class_traffic_concurrent"] = run_qos_comparison_load()
    state["emergency_qos"]["flows_after_load"] = snapshot_switches("emergency_on_after_load")
    state["emergency_qos"]["rest_off"] = set_emergency_mode("off")
    state["emergency_qos"]["rest_final"] = rest()
    state["emergency_qos"]["flows_after_off"] = snapshot_switches("emergency_off")
    state["emergency_qos"]["controller_log"] = read_log(log_path)

    # QoS off comparison with the same concurrent offered traffic. OVS queue
    # objects are left intact; this only disables controller set-queue actions.
    qos_off_log = start_controller("dijkstra", False, "qos_disabled")
    state["emergency_qos"]["qos_disabled_topology_readiness"] = (
        wait_for_topology_convergence(qos_off_log)
    )
    if not state["emergency_qos"]["qos_disabled_topology_readiness"]["stable"]:
        raise RuntimeError("Ryu did not discover the complete fabric before QoS-off comparison")
    # A controller restart clears learned host state. Discover all endpoints
    # and establish the forwarding baseline before collecting flows
    # or starting the comparison load; otherwise this phase only measures
    # controller warm-up and produces unusable iperf results.
    run_qos_disabled_comparison()
    state["emergency_qos"]["qos_disabled_log"] = read_log(qos_off_log)

    # Reroute/recovery test: S1-S2 is a configured physical link with alternate
    # routes. Restore it in the finally block if anything fails.
    link_log = start_controller("dijkstra", True, "link_failure")
    edge = next((link for link in net.links
                 if {link.intf1.node.name, link.intf2.node.name} == {"s1", "s2"}), None)
    if edge is None:
        state["link_failure"]["status"] = "FAIL: configured S1-S2 link not found in Mininet"
    else:
        state["link_failure"]["link"] = {
            "endpoint_a": edge.intf1.name, "endpoint_b": edge.intf2.name,
        }
        topology_before = capture_link_state(details=False)
        topology_status = forwarding_topology_status(
            topology_before["switches"],
            topology_before["mininet_links"],
            topology_before["stp_ports"],
            topology_before["stp_enabled"],
        )
        state["link_failure"]["stp_enabled_before"] = topology_before["stp_enabled"]
        state["link_failure"]["topology_status_before"] = topology_status
        if not topology_status["ready"]:
            state["link_failure"]["status"] = (
                "NOT TESTED: controller-managed fabric is not ready: %s"
                % "; ".join(topology_status["reasons"])
            )
        else:
            try:
                state["link_failure"]["before"] = capture_failure_phase("before", link_log)
                link_is_down = True
                net.configLinkStatus("s1", "s2", "down")
                state["link_failure"]["requested_down_utc"] = datetime.now(timezone.utc).isoformat()
                state["link_failure"]["down"] = capture_failure_phase("down", link_log)
            finally:
                if link_is_down:
                    net.configLinkStatus("s1", "s2", "up")
                    link_is_down = False
                    state["link_failure"]["requested_restore_utc"] = datetime.now(timezone.utc).isoformat()
            state["link_failure"]["restored"] = capture_failure_phase("restored", link_log)
            down = state["link_failure"]["down"]
            restored = state["link_failure"]["restored"]
            state["link_failure"].update(
                summarize_link_failure(
                    state["link_failure"]["before"], down, restored
                )
            )

except BaseException as exc:
    state["fatal_error"] = "%s: %s" % (type(exc).__name__, exc)
finally:
    for server in list(servers):
        try:
            server.terminate()
            server.wait(timeout=2)
        except Exception:
            try:
                server.kill()
            except Exception:
                pass
    if link_is_down:
        try:
            net.configLinkStatus("s1", "s2", "up")
            state["cleanup"].append("S1-S2 link restored")
        except Exception as exc:
            state["cleanup"].append("FAILED to restore S1-S2: %s" % exc)
    try:
        if current_pid is not None:
            rest("POST", "off")
    except Exception as exc:
        state["cleanup"].append("Emergency OFF request: %s" % exc)
    try:
        start_controller("dijkstra", True, "final_restored_dijkstra")
        final_readiness = wait_for_topology_convergence(
            OUT / "final_restored_dijkstra_ryu.log"
        )
        if not final_readiness["stable"]:
            raise RuntimeError(
                "final controller is not fully ready: %s"
                % final_readiness.get("convergence_reasons")
            )
        state["final_topology_readiness"] = final_readiness
        state["cleanup"].append("Ryu restored to Dijkstra with QoS enabled; six switches reconnected")
        state["final_controller_log"] = read_log(OUT / "final_restored_dijkstra_ryu.log")
    except Exception as exc:
        state["cleanup"].append("FAILED to restore Ryu baseline: %s" % exc)
    state["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json("runtime_matrix_results.json", state)
    report = [
        "# Phase 9 runtime matrix results", "",
        "- Started UTC: %s" % state["started_utc"],
        "- Finished UTC: %s" % state["finished_utc"],
        "- Original Mininet topology was reused; the script restores S1-S2 and the Dijkstra/QoS-on controller.",
        "- Detailed raw results: `runtime_matrix_results.json`, per-mode Ryu logs, and switch snapshots.",
        "- Do not treat a completed command as a PASS: inspect packet loss, actual selected routes, flow actions/counters, and throughput outputs.",
        "- Unicast uses all verified-up fabric links; BUM forwarding is limited to a controller-managed spanning forest.",
    ]
    link_failure = state.get("link_failure", {})
    phase_summary = link_failure.get("phase_summary")
    if phase_summary:
        report.extend(["", "## Link failover and recovery", "",
                       "- Overall status: %s" % link_failure["status"],
                       "- Outage continuity: %s" % link_failure["failover_status"],
                       "- Post-restoration recovery: %s" % link_failure["recovery_status"],
                       "- Pairwise probes run after pingall and do not sample the exact same interval."])
        for key, label in (
            ("before", "Before"),
            ("down", "During outage"),
            ("restored", "After restoration"),
        ):
            phase = phase_summary[key]
            loss = phase["pingall_loss_percent"]
            loss_text = "unknown" if loss is None else "%.3f%%" % loss
            report.append(
                "- %s: convergence=%s; pingall loss=%s; pairwise failures=%d/%d; metrics complete=%s."
                % (
                    label,
                    phase["convergence_stable"],
                    loss_text,
                    phase["pairwise_failed_pairs"],
                    phase["pairwise_pairs"],
                    phase["metrics_complete"],
                )
            )
    elif link_failure.get("status"):
        report.extend([
            "", "## Link failover and recovery", "",
            "- Link failure test: %s" % link_failure["status"],
        ])
    if "fatal_error" in state:
        report.extend(["", "## Script error", "", state["fatal_error"]])
    report.extend(["", "## Cleanup", ""] + ["- " + line for line in state["cleanup"]])
    (OUT / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("Phase 9 runtime matrix evidence: %s" % OUT)
    print("cleanup=%s" % "; ".join(state["cleanup"]))
