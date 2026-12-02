"""Live hybrid 70%/60% hysteresis probe without controller restarts or link changes.

Run from the existing Mininet CLI in 02_SDN_Implementation:
    py exec(open('scripts/hybrid_hysteresis_probe.py').read(), dict(globals(), net=net))

Requires Ryu started with SDN_ROUTING_ALGORITHM=hybrid and the package's
read-only GET /topology/status endpoint. The probe creates temporary UDP load
from H1 to H2 (the direct S1-S2 link), sends a fresh probe flow to make the
controller evaluate the current utilization, and records the controller's
actual measured utilization and hysteresis state. It never restarts Ryu,
Mininet, changes links, or changes OVS QoS configuration.

The live middle phase targets the 60%-to-70% band. Exact 70.0%, 60.0%, and
below-60.0% boundary semantics are separately covered by test_hybrid.py.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from scripts.validation_metrics import hybrid_decision_attribution
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / "phase9" / (STAMP + "_hybrid_hysteresis_probe")
OUT.mkdir(parents=True, exist_ok=False)
STATUS_URL = "http://127.0.0.1:8080/topology/status"
H1_IP = "10.0.0.1"
H2_IP = "10.0.0.4"


def controller_status():
    request = Request(STATUS_URL, method="GET")
    with urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("Controller status API returned HTTP %s" % response.status)
        return json.loads(response.read().decode("utf-8"))


def terminate(process):
    if process is None or process.poll() is not None:
        return "already exited"
    process.terminate()
    try:
        process.wait(timeout=3)
        return "terminated"
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)
        return "killed after timeout"


def start_load(net, port, rate, duration=55):
    source, destination = net.get("h1"), net.get("h2")
    server = destination.popen(
        ["iperf", "-s", "-u", "-p", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    time.sleep(.5)
    if server.poll() is not None:
        raise RuntimeError("iperf UDP server failed to start on port %s" % port)
    client = source.popen(
        ["iperf", "-c", H2_IP, "-u", "-p", str(port),
         "-t", str(duration), "-b", rate],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    return {"port": port, "rate": rate, "duration": duration,
            "server": server, "client": client}


def stop_load(load):
    if not load:
        return {}
    client = load.get("client")
    server = load.get("server")
    client_action = terminate(client)
    server_action = terminate(server)
    client_output = b""
    server_output = b""
    if client is not None:
        try:
            client_output, _ = client.communicate(timeout=2)
        except Exception:
            pass
    if server is not None:
        try:
            server_output, _ = server.communicate(timeout=2)
        except Exception:
            pass
    return {
        "client_cleanup": client_action,
        "server_cleanup": server_action,
        "client_output": client_output.decode("utf-8", errors="replace"),
        "server_output": server_output.decode("utf-8", errors="replace"),
    }


def forward_utilization(status):
    for link in status.get("links", []):
        if link.get("src_dpid") == "0000000000000001" and link.get("dst_dpid") == "0000000000000002":
            return link.get("src_utilization")
        if link.get("src_dpid") == "0000000000000002" and link.get("dst_dpid") == "0000000000000001":
            return link.get("dst_utilization")
    return None


def forward_decision(status):
    return status.get("hybrid_route_decisions", {}).get("0000000000000001:0000000000000002", {})


def wait_for_utilization(predicate, after_sample_time=None, timeout=35, stable_samples=2):
    deadline = time.monotonic() + timeout
    consecutive = 0
    latest = None
    while time.monotonic() < deadline:
        latest = controller_status()
        ready = (
            latest.get("connected_switch_count") == 6
            and latest.get("active_directed_links") == 18
            and latest.get("usable_utilization_ports") == 18
            and isinstance(latest.get("max_utilization"), (int, float))
            and isinstance(latest.get("max_utilization_sample_time_monotonic"), (int, float))
            and (after_sample_time is None
                 or latest["max_utilization_sample_time_monotonic"] > after_sample_time)
            and isinstance(forward_utilization(latest), (int, float))
            and predicate(forward_utilization(latest))
        )
        consecutive = consecutive + 1 if ready else 0
        if consecutive >= stable_samples:
            return latest
        time.sleep(1)
    raise RuntimeError("Timed out waiting for utilization target; last status=%r" % latest)


def trigger_new_flow(net, port):
    source, destination = net.get("h1"), net.get("h2")
    server = destination.popen(
        ["iperf", "-s", "-u", "-p", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    client = None
    try:
        time.sleep(.4)
        client = source.popen(
            ["iperf", "-c", H2_IP, "-u", "-p", str(port),
             "-t", "2", "-b", "1M"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        output, _ = client.communicate(timeout=8)
        if client.returncode:
            raise RuntimeError("Hybrid route-trigger flow failed: %s" % output.decode(errors="replace"))
        return output.decode("utf-8", errors="replace")
    finally:
        terminate(client)
        terminate(server)


def run_probe(net):
    if {host.name for host in net.hosts} != {
        "h1", "h2", "r1", "r2", "p1", "p2", "srv1", "srv2"
    }:
        raise RuntimeError("Unexpected Mininet host set; refusing to generate traffic")
    initial = controller_status()
    if initial.get("routing_algorithm") != "hybrid":
        raise RuntimeError("Start Ryu with SDN_ROUTING_ALGORITHM=hybrid before this probe")
    if initial.get("qos_enabled") is not True:
        raise RuntimeError("QoS must be enabled for the configured 100 Mbps test link")

    result = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "status": "NOT DEMONSTRATED",
        "controller_initial_status": initial,
        "phases": {},
        "note": "The live middle phase targets the measured 60%-to-70% band; exact boundary behavior is covered by unit tests.",
    }
    active_load = None
    try:
        # Make sure the path is already learned and baseline measurements are fresh.
        net.get("h1").cmd("ping -n -c 2 -W 1 %s >/dev/null 2>&1" % H2_IP)
        baseline_started = time.monotonic()
        wait_for_utilization(lambda value: value < .60,
                             after_sample_time=baseline_started, timeout=35)

        phases = (
            ("entry_70_percent", 55101, "80M", lambda value: value >= .70, True),
            ("remain_active_near_60_percent", 55102, "58M", lambda value: .60 <= value < .70, True),
            ("exit_below_60_percent", 55103, "35M", lambda value: value < .60, False),
        )
        for name, port, rate, predicate, expected_active in phases:
            if active_load:
                result["phases"].setdefault("previous_load_cleanup", {})[name] = stop_load(active_load)
                active_load = None
            phase_started = time.monotonic()
            active_load = start_load(net, port, rate)
            measured = wait_for_utilization(
                predicate, after_sample_time=phase_started, timeout=35
            )
            trigger_output = trigger_new_flow(net, port + 100)
            # Give the PacketIn/route decision a moment to update the status snapshot.
            time.sleep(.5)
            after_decision = controller_status()
            route_decision = forward_decision(after_decision)
            actual_active = route_decision.get("hybrid_congestion_active")
            route_util = route_decision.get("candidate_utilization")
            phase_pass = (actual_active is expected_active
                          and route_decision.get("stats_valid") is True
                          and not route_decision.get("fallback_used")
                          and isinstance(route_util, (int, float))
                          and predicate(route_util)
                          and route_decision.get("decision_time_monotonic", 0) > phase_started
                          and (route_decision.get("algorithm") == "congestion") is expected_active)
            result["phases"][name] = {
                "offered_rate": rate,
                "measured_utilization_before_trigger": forward_utilization(measured),
                "measured_utilization_after_trigger": forward_utilization(after_decision),
                "forward_route_decision": route_decision,
                "hybrid_decision_before_trigger": hybrid_decision_attribution(measured),
                "hybrid_decision_after_trigger": hybrid_decision_attribution(after_decision),
                "usable_utilization_ports": after_decision.get("usable_utilization_ports"),
                "expected_congestion_active": expected_active,
                "actual_congestion_active": actual_active,
                "pass": phase_pass,
                "trigger_flow_output": trigger_output,
                "controller_status": after_decision,
            }
            result["phases"][name]["load_cleanup"] = stop_load(active_load)
            active_load = None
            if not phase_pass:
                raise RuntimeError(
                    "%s expected hybrid_congestion_active=%s but observed %s"
                    % (name, expected_active, actual_active)
                )

        result["status"] = "PASS"
    except Exception as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    finally:
        if active_load:
            result["final_load_cleanup"] = stop_load(active_load)
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (OUT / "hybrid_hysteresis_results.json").write_text(
            json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
        )
    print("Hybrid hysteresis probe %s; evidence: %s" % (result["status"], OUT))
    if result.get("error"):
        print(result["error"])
    return result


if __name__ == "__main__":
    if "net" not in globals():
        raise RuntimeError("Execute this script from the existing Mininet CLI with net=net")
    run_probe(net)
