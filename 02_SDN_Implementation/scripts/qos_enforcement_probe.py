"""Measure actual QoS queue throughput under concurrent UDP contention.

Run at the existing Mininet prompt from 02_SDN_Implementation:
    py exec(open('scripts/qos_enforcement_probe.py').read(), dict(globals(), net=net))

The probe does not restart Ryu/Mininet, change links, or reconfigure OVS QoS.
It sends three concurrent 40 Mbps UDP streams to H1: emergency R1->H1/5001,
rescue R2->H1/5204, and public P1->H1/5203. All three contend for S1's H1
access egress, where queues 1/2/3 have configured minimums 20/30/10 Mbps.
It records iperf2 receiver throughput/loss and S1 egress queue counter deltas.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time
import sys
from urllib.request import Request, urlopen

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from scripts.validation_metrics import (
    parse_iperf_udp_receiver,
    parse_ovs_queue_stats,
    queue_counter_deltas,
    queue_counter_regressions,
)

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / "phase9" / (STAMP + "_qos_enforcement_probe")
QUEUE_ERROR_POLICY = "any nonzero queue-error delta fails validation"
API = "http://127.0.0.1:8080/emergency"
STATUS_API = "http://127.0.0.1:8080/topology/status"
H1_IP = "10.0.0.1"
DURATION = 20
OFFERED_RATE = "40M"
PORT = 1  # H1 is attached to S1 port 1.
CLASSES = (
    {"name": "emergency", "source": "r1", "source_ip": "10.0.0.2", "port": 5001,
     "queue_id": 1, "dscp": 46, "minimum_mbps": 20.0},
    {"name": "rescue", "source": "r2", "source_ip": "10.0.0.5", "port": 5204,
     "queue_id": 2, "dscp": 34, "minimum_mbps": 30.0},
    {"name": "public", "source": "p1", "source_ip": "10.0.0.3", "port": 5203,
     "queue_id": 3, "dscp": 0, "minimum_mbps": 10.0},
)


def command(args, timeout=15):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, timeout=timeout, check=False)
    return {"argv": args, "returncode": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr}


def topology_status():
    request = Request(STATUS_API, method="GET")
    with urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("Controller topology API returned HTTP %s" % response.status)
        return json.loads(response.read().decode("utf-8"))


def current_emergency_mode():
    request = Request(API + "/status", method="GET")
    with urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("Emergency status API returned HTTP %s" % response.status)
        payload = json.loads(response.read().decode("utf-8"))
    mode = payload.get("emergency_mode")
    if mode not in ("ON", "OFF"):
        raise RuntimeError("Unexpected emergency status payload: %r" % payload)
    return mode


def emergency_mode(mode):
    request = Request(API + "/" + mode, method="POST")
    with urlopen(request, timeout=10) as response:
        body = response.read().decode("utf-8", errors="replace")
        if response.status != 200:
            raise RuntimeError("Emergency API returned HTTP %s: %s" % (response.status, body))
        payload = json.loads(body)
        if payload.get("emergency_mode") != mode.upper():
            raise RuntimeError("Emergency API did not confirm mode %s: %s" % (mode, body))
        return payload


def terminate(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _field_matches(line, names, expected):
    return any(
        re.search(r"(?:^|[, ])%s=%s(?=[, ])" % (name, re.escape(str(expected))), line)
        for name in names
    )


def flow_has_class(line, traffic):
    return (
        _field_matches(line, ("ipv4_src", "nw_src"), traffic["source_ip"])
        and _field_matches(line, ("ipv4_dst", "nw_dst"), H1_IP)
        and _field_matches(line, ("udp_dst", "tp_dst"), traffic["port"])
        and "set_queue:%d" % traffic["queue_id"] in line
    )


def evaluate_class(
    traffic, record, queue_delta, matching_flows,
    queue_stats_valid=True, counter_reset=False,
):
    """Evaluate one class; any nonzero queue-error delta fails validation."""
    receiver = record.get("receiver")
    client_ok = record.get("client_returncode") == 0
    throughput_ok = (
        client_ok
        and receiver is not None
        and receiver["received_mbps"] >= traffic["minimum_mbps"] * .80
    )
    queue_delta = queue_delta or {}
    queue_bytes = queue_delta.get("bytes")
    queue_packets = queue_delta.get("packets")
    queue_errors = queue_delta.get("errors")
    counters_available = (
        queue_stats_valid
        and isinstance(queue_bytes, int)
        and isinstance(queue_packets, int)
        and isinstance(queue_errors, int)
        and queue_bytes >= 0
        and queue_packets >= 0
        and queue_errors >= 0
    )
    queue_used = bool(
        counters_available
        and not counter_reset
        and queue_bytes > 0
        and queue_packets > 0
    )
    queue_errors_zero = bool(
        counters_available
        and not counter_reset
        and queue_errors == 0
    )
    flow_marked = bool(matching_flows)
    passed = bool(
        throughput_ok and queue_used and queue_errors_zero and flow_marked
    )
    return {
        "receiver_throughput_mbps": receiver.get("received_mbps") if receiver else None,
        "minimum_mbps": traffic["minimum_mbps"],
        "client_completed": client_ok,
        "minimum_throughput_check": throughput_ok,
        "queue_id": traffic["queue_id"],
        "queue_counter_delta": queue_delta,
        "queue_counter_available": counters_available,
        "queue_counter_reset": bool(counter_reset),
        "queue_counter_increased": queue_used,
        "queue_error_delta": queue_errors,
        "queue_error_policy": QUEUE_ERROR_POLICY,
        "queue_errors_zero": queue_errors_zero,
        "matching_set_queue_flow_found": flow_marked,
        "matching_flows": matching_flows,
        "pass": passed,
    }


def run_probe(net):
    OUT.mkdir(parents=True, exist_ok=False)
    if {host.name for host in net.hosts} != {
        "h1", "h2", "r1", "r2", "p1", "p2", "srv1", "srv2"
    }:
        raise RuntimeError("Unexpected Mininet topology; refusing to generate traffic")
    if not net.get("h1").cmd("command -v iperf").strip():
        raise RuntimeError("iperf v2 is not installed in Mininet hosts")
    for traffic in CLASSES:
        if not net.get(traffic["source"]).cmd("command -v iperf").strip():
            raise RuntimeError("iperf v2 is not installed on %s" % traffic["source"])

    initial_status = topology_status()
    original_emergency_mode = current_emergency_mode()
    if initial_status.get("qos_enabled") is not True:
        raise RuntimeError("Controller reports QoS disabled; start Ryu with QoS enabled")
    if initial_status.get("connected_switch_count") != 6 or initial_status.get("active_directed_links") != 18:
        raise RuntimeError("Controller does not report a fully discovered six-switch/18-link fabric")

    result = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "controller_initial_status": initial_status,
        "original_emergency_mode": original_emergency_mode,
        "status": "NOT DEMONSTRATED",
        "traffic_destination": "h1 / 10.0.0.1",
        "shared_egress": "s1 port 1 (s1-eth1)",
        "offered_rate_per_class": OFFERED_RATE,
        "duration_seconds": DURATION,
        "configured_queue_minimums_mbps": {
            item["name"]: item["minimum_mbps"] for item in CLASSES
        },
        "traffic": {},
    }
    servers, clients = [], []
    try:
        # Warm up host learning and ARP before measuring UDP streams.
        for traffic in CLASSES:
            net.get(traffic["source"]).cmd("ping -n -c 2 -W 1 %s >/dev/null 2>&1" % H1_IP)
        before = command(["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", "s1", str(PORT)])
        result["queue_stats_before"] = before
        before_queues = parse_ovs_queue_stats(before["stdout"])

        result["emergency_on"] = emergency_mode("on")
        for traffic in CLASSES:
            server = net.get("h1").popen(
                ["iperf", "-s", "-u", "-p", str(traffic["port"])],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
            servers.append((traffic, server))
        time.sleep(.75)
        for traffic in CLASSES:
            client = net.get(traffic["source"]).popen(
                ["iperf", "-c", H1_IP, "-u", "-p", str(traffic["port"]),
                 "-t", str(DURATION), "-b", OFFERED_RATE],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
            clients.append((traffic, client))

        for traffic, client in clients:
            try:
                output, _ = client.communicate(timeout=DURATION + 12)
            except subprocess.TimeoutExpired:
                client.kill()
                output, _ = client.communicate()
            result["traffic"].setdefault(traffic["name"], {})["client_output"] = output.decode(
                "utf-8", errors="replace"
            )
            result["traffic"][traffic["name"]]["client_returncode"] = client.returncode

        for traffic, server in servers:
            terminate(server)
            try:
                output, _ = server.communicate(timeout=3)
            except Exception:
                output = b""
            text = output.decode("utf-8", errors="replace")
            result["traffic"].setdefault(traffic["name"], {})["server_output"] = text
            result["traffic"][traffic["name"]]["receiver"] = parse_iperf_udp_receiver(text)

        after = command(["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", "s1", str(PORT)])
        result["queue_stats_after"] = after
        after_queues = parse_ovs_queue_stats(after["stdout"])
        deltas = queue_counter_deltas(before_queues, after_queues)
        regressions = queue_counter_regressions(before_queues, after_queues)
        result["queue_counter_deltas"] = deltas
        result["queue_counter_regressions"] = regressions
        result["queue_error_policy"] = QUEUE_ERROR_POLICY
        flow_dump = command(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", "s1"])
        result["s1_flow_dump"] = flow_dump

        checks = {}
        stats_valid = before["returncode"] == 0 and after["returncode"] == 0
        for traffic in CLASSES:
            name = traffic["name"]
            record = result["traffic"].get(name, {})
            matching_flows = [
                line for line in flow_dump["stdout"].splitlines()
                if flow_has_class(line, traffic)
            ]
            queue_id = traffic["queue_id"]
            queue_delta = deltas.get(queue_id, {})
            counters_present = queue_id in before_queues and queue_id in after_queues
            checks[name] = evaluate_class(
                traffic,
                record,
                queue_delta,
                matching_flows,
                queue_stats_valid=stats_valid and counters_present,
                counter_reset=queue_id in regressions,
            )
        result["checks"] = checks
        result["status"] = "PASS" if all(
            item["pass"] for item in checks.values()
        ) else "NOT DEMONSTRATED"
    except Exception as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    finally:
        for _traffic, client in clients:
            terminate(client)
        for _traffic, server in servers:
            terminate(server)
        try:
            restore_mode = "on" if original_emergency_mode == "ON" else "off"
            result["emergency_mode_restored"] = emergency_mode(restore_mode)
        except Exception as exc:
            result["cleanup_error"] = "Could not restore original emergency mode: %s" % exc
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (OUT / "qos_enforcement_results.json").write_text(
            json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
        )
    print("QoS enforcement probe %s; evidence: %s" % (result["status"], OUT))
    if result.get("error"):
        print(result["error"])
    return result


if __name__ == "__main__":
    if "net" not in globals():
        raise RuntimeError("Execute this script from the existing Mininet CLI with net=net")
    result = run_probe(net)
