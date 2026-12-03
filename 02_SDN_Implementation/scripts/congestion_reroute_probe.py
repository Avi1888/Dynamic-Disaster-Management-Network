"""Controlled congestion reroute probe for an already-running Mininet CLI.

Preconditions: the Ryu terminal reports CONGESTION mode and fresh utilization
for all 18 inter-switch egress ports. The probe verifies the running
controller's default capacity against the existing OVS QoS root/queue rates.
It sends a 80%-of-capacity UDP load over the current S2-S6 route branch and
measures fresh OpenFlow TX-byte deltas. It does not change qdiscs, OVS QoS,
links, Mininet, or Ryu. All iperf processes are terminated in a finally block.

Run once at the existing ``mininet>`` prompt, from 02_SDN_Implementation:
    py exec(open('scripts/congestion_reroute_probe.py').read(), dict(globals(), net=net))
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.request import Request, urlopen


ROOT = Path.cwd()
EVIDENCE_ROOT = ROOT / "evidence" / "phase9"
SWITCHES = ("s2", "s4", "s5", "s6")
H2_IP = "10.0.0.4"
SRV2_IP = "10.0.0.8"
P2_IP = "10.0.0.6"
SRV1_IP = "10.0.0.7"
CONTROLLER_COOKIE = "cookie=0xd15a5701"
STATUS_API = "http://127.0.0.1:8080/topology/status"
ROUTE_PORTS = (
    "s2-eth3", "s4-eth2", "s4-eth5", "s6-eth3",
    "s2-eth4", "s5-eth2", "s5-eth4", "s6-eth4",
)
S2_LINK_PEERS = {
    3: ("s4", "s2-eth3", "s4-eth2", 2, 5, 3),
    4: ("s5", "s2-eth4", "s5-eth2", 2, 4, 4),
}
UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def parse_rate_bps(value):
    """Parse an ovs-vsctl scalar rate without accepting an unset value."""
    match = re.fullmatch(r"""["']?(\d+)["']?""", value.strip())
    if not match or int(match.group(1)) <= 0:
        raise ValueError("expected a positive integer rate, got %r" % value)
    return int(match.group(1))


def parse_port_tx_bytes(output, port_no):
    """Extract one numeric OpenFlow port's TX byte counter."""
    current_port = None
    for line in output.splitlines():
        port_match = re.match(r"\s*port\s+(\d+):", line)
        if port_match:
            current_port = int(port_match.group(1))
        if current_port != port_no or not re.search(r"\btx\b", line, re.I):
            continue
        byte_match = re.search(r"\bbytes=(\d+)", line)
        if byte_match:
            return int(byte_match.group(1))
    raise ValueError("OpenFlow port %s TX byte counter was not found" % port_no)


def _field_matches(line, names, expected):
    return any(
        re.search(
            r"(?:^|[, ])%s=%s(?=[, ])"
            % (re.escape(name), re.escape(str(expected))),
            line,
        )
        for name in names
    )


def _matching_udp_flow(dump, destination_port):
    for line in dump.splitlines():
        cookie = re.search(r"\bcookie=(0x)?([0-9a-fA-F]+)", line)
        if (
            cookie is not None
            and int(cookie.group(2), 16) == 0xD15A5701
            and "priority=100" in line
            and _field_matches(line, ("nw_src", "ipv4_src"), H2_IP)
            and _field_matches(line, ("nw_dst", "ipv4_dst"), SRV2_IP)
            and _field_matches(line, ("tp_dst", "udp_dst"), destination_port)
            and re.search(r"(?:^|,)udp(?:,| )", line)
        ):
            return line
    return None


def _parse_flow_rule(line):
    in_match = re.search(r"(?:^|,)in_port=(\d+)(?:,| )", line)
    actions = line.partition("actions=")[2]
    out_match = re.search(r"\boutput:(\d+)\b", actions)
    if not in_match or not out_match:
        raise ValueError("flow entry lacks a numeric input/output port: %s" % line)
    return {
        "in_port": int(in_match.group(1)),
        "out_port": int(out_match.group(1)),
        "entry": line.strip(),
    }


def route_from_flow_tables(flow_tables, destination_port):
    """Reconstruct the S2-to-S6 route for one uniquely keyed UDP probe flow."""
    entries = {}
    for switch in SWITCHES:
        line = _matching_udp_flow(flow_tables.get(switch, ""), destination_port)
        if line is not None:
            entries[switch] = _parse_flow_rule(line)
    s2 = entries.get("s2")
    if s2 is None or s2["in_port"] != 1:
        raise ValueError("matching H2 UDP flow rule is missing on S2")
    branch = S2_LINK_PEERS.get(s2["out_port"])
    if branch is None:
        raise ValueError("S2 flow uses unexpected egress port %s" % s2["out_port"])
    middle, _s2_interface, _peer_interface, middle_in, middle_out, s6_in = branch
    middle_rule = entries.get(middle)
    s6_rule = entries.get("s6")
    if (
        middle_rule is None
        or middle_rule["in_port"] != middle_in
        or middle_rule["out_port"] != middle_out
        or s6_rule is None
        or s6_rule["in_port"] != s6_in
        or s6_rule["out_port"] != 1
    ):
        raise ValueError("per-switch flow rules do not form the expected S2-S6 path")
    return {
        "path": ["s2", middle, "s6"],
        "s2_egress_port": s2["out_port"],
        "flow_entries": {switch: entries[switch]["entry"]
                         for switch in ("s2", middle, "s6")},
    }


def _run(args, timeout=10):
    result = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=timeout, check=False,
    )
    if result.returncode:
        raise RuntimeError(
            "%s failed (%d): %s" % (args[0], result.returncode, result.stderr.strip())
        )
    return result.stdout.strip()


def _controller_status():
    request = Request(STATUS_API, method="GET")
    with urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("Controller topology API returned HTTP %s" % response.status)
        return json.loads(response.read().decode("utf-8"))


def _wait_for_controller_ready(config, timeout=None):
    timeout = timeout or max(30, int(3 * config["stats_max_age_seconds"]))
    deadline = time.monotonic() + timeout
    latest = None
    while time.monotonic() < deadline:
        latest = _controller_status()
        if (
            latest.get("routing_algorithm") == "congestion"
            and latest.get("qos_enabled") is True
            and latest.get("connected_switch_count") == 6
            and latest.get("active_directed_links") == 18
            and latest.get("usable_utilization_ports") == 18
        ):
            return latest
        time.sleep(.5)
    raise RuntimeError("Controller did not reach congestion/fresh-stats readiness: %r" % latest)


def selected_egress_utilization(status, dpid, port):
    """Read the exact tested directional egress, not a hot unrelated link."""
    dpid = "%016x" % dpid
    for link in status.get("links", []):
        for side in ("src", "dst"):
            if link.get(side + "_dpid") == dpid and link.get(side + "_port") == port:
                return link.get(side + "_utilization")
    return None


def _wait_for_controller_load(minimum_utilization, config, timeout=None, port=None):
    timeout = timeout or max(30, int(3 * config["stats_max_age_seconds"]))
    deadline = time.monotonic() + timeout
    latest = None
    while time.monotonic() < deadline:
        latest = _controller_status()
        utilization = (selected_egress_utilization(latest, 2, port) if port is not None
                       else latest.get("max_utilization"))
        if (
            latest.get("connected_switch_count") == 6
            and latest.get("active_directed_links") == 18
            and latest.get("usable_utilization_ports") == 18
            and isinstance(utilization, (int, float))
            and utilization >= minimum_utilization
        ):
            return latest
        time.sleep(.5)
    raise RuntimeError(
        "Controller did not observe utilization >= %.2f with 18 fresh ports: %r"
        % (minimum_utilization, latest)
    )


def _controller_runtime():
    matches = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            argv = (entry / "cmdline").read_bytes().decode(
                "utf-8", errors="replace"
            )
            if "ryu-manager" not in argv or "controller/emergency_controller.py" not in argv:
                continue
            environment = {}
            for item in (entry / "environ").read_bytes().split(b"\0"):
                if b"=" in item:
                    key, value = item.split(b"=", 1)
                    environment[key.decode(errors="replace")] = value.decode(
                        errors="replace"
                    )
            matches.append(environment)
        except (OSError, PermissionError):
            continue
    if len(matches) != 1:
        raise RuntimeError(
            "expected one running project Ryu process; found %d" % len(matches)
        )
    environment = matches[0]
    algorithm = environment.get("SDN_ROUTING_ALGORITHM", "dijkstra").strip().lower()
    if algorithm != "congestion":
        raise RuntimeError(
            "running controller algorithm is %s, not congestion" % algorithm
        )
    try:
        capacity = int(environment.get("SDN_DEFAULT_LINK_BPS", "100000000"))
        interval = float(environment.get("SDN_STATS_INTERVAL", "5"))
        max_age = float(environment.get("SDN_STATS_MAX_AGE", "15"))
        congestion_weight = float(environment.get("SDN_CONGESTION_WEIGHT", "10"))
        change_threshold = float(environment.get("SDN_CONGESTION_THRESHOLD", "0.10"))
    except ValueError as exc:
        raise RuntimeError("controller bandwidth/statistics configuration is invalid") from exc
    if capacity <= 0 or interval <= 0 or max_age <= interval:
        raise RuntimeError("controller capacity/statistics timing is not usable")
    return {
        "algorithm": algorithm,
        "link_capacity_bps": capacity,
        "stats_interval_seconds": interval,
        "stats_max_age_seconds": max_age,
        "congestion_weight": congestion_weight,
        "route_invalidation_change_threshold": change_threshold,
    }


def _port_qos_capacity(port):
    qos_value = _run(["ovs-vsctl", "get", "Port", port, "qos"])
    qos_match = UUID_RE.search(qos_value)
    if not qos_match:
        raise RuntimeError("OVS QoS is not configured on %s" % port)
    qos_uuid = qos_match.group(0)
    qos_type = _run(["ovs-vsctl", "get", "QoS", qos_uuid, "type"]).strip('"')
    if qos_type != "linux-htb":
        raise RuntimeError("%s has unexpected OVS QoS type %s" % (port, qos_type))
    root_capacity = parse_rate_bps(
        _run(["ovs-vsctl", "get", "QoS", qos_uuid, "other-config:max-rate"])
    )
    queue_value = _run(["ovs-vsctl", "get", "QoS", qos_uuid, "queues:3"])
    queue_match = UUID_RE.search(queue_value)
    if not queue_match:
        raise RuntimeError("best-effort queue 3 is missing on %s" % port)
    queue_capacity = parse_rate_bps(
        _run([
            "ovs-vsctl", "get", "Queue", queue_match.group(0),
            "other-config:max-rate",
        ])
    )
    return {"root_capacity_bps": root_capacity, "queue3_max_rate_bps": queue_capacity}


def _verify_topology(net):
    expected_switches = {"s1", "s2", "s3", "s4", "s5", "s6"}
    expected_hosts = {"h1", "h2", "r1", "r2", "p1", "p2", "srv1", "srv2"}
    expected_ips = {
        "h2": H2_IP,
        "p2": P2_IP,
        "srv1": SRV1_IP,
        "srv2": SRV2_IP,
    }
    if {switch.name for switch in net.switches} != expected_switches:
        raise RuntimeError("Mininet switches do not match the six-switch fabric")
    if {host.name for host in net.hosts} != expected_hosts:
        raise RuntimeError("Mininet hosts do not match the eight-host fabric")
    for host_name, expected_ip in expected_ips.items():
        if net.get(host_name).IP() != expected_ip:
            raise RuntimeError(
                "%s has unexpected IP %s" % (host_name, net.get(host_name).IP())
            )
    required_links = {
        frozenset(("s2-eth3", "s4-eth2")),
        frozenset(("s4-eth5", "s6-eth3")),
        frozenset(("s2-eth4", "s5-eth2")),
        frozenset(("s5-eth4", "s6-eth4")),
    }
    interface_up = {}
    observed_links = set()
    for link in net.links:
        for intf in (link.intf1, link.intf2):
            interface_up[intf.name] = bool(intf.isUp())
        if (
            link.intf1.node.name in expected_switches
            and link.intf2.node.name in expected_switches
        ):
            observed_links.add(frozenset((link.intf1.name, link.intf2.name)))
    if not required_links.issubset(observed_links):
        raise RuntimeError("one or more S2-S6 candidate links are missing")
    for port in ROUTE_PORTS:
        if interface_up.get(port) is not True:
            raise RuntimeError("required candidate path interface %s is down" % port)
    for switch in expected_switches:
        stp = _run(["ovs-vsctl", "get", "Bridge", switch, "stp_enable"])
        if stp.strip().strip('"').lower() != "false":
            raise RuntimeError("OVS STP is not confirmed disabled on %s" % switch)


def _flow_table(switch):
    return _run(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch])


def _capture_route(destination_port):
    tables = {switch: _flow_table(switch) for switch in SWITCHES}
    route = route_from_flow_tables(tables, destination_port)
    return {
        **route,
        "udp_destination_port": destination_port,
        "flow_tables": tables,
    }


def _capture_single_switch_flow(switch, source_ip, destination_ip, destination_port):
    dump = _flow_table(switch)
    for line in dump.splitlines():
        cookie = re.search(r"\bcookie=(0x)?([0-9a-fA-F]+)", line)
        if (
            cookie is not None
            and int(cookie.group(2), 16) == 0xD15A5701
            and "priority=100" in line
            and _field_matches(line, ("nw_src", "ipv4_src"), source_ip)
            and _field_matches(line, ("nw_dst", "ipv4_dst"), destination_ip)
            and _field_matches(line, ("tp_dst", "udp_dst"), destination_port)
            and re.search(r"(?:^|,)udp(?:,| )", line)
        ):
            return _parse_flow_rule(line)
    raise RuntimeError(
        "UDP flow %s -> %s:%s was not installed on %s"
        % (source_ip, destination_ip, destination_port, switch)
    )


def _port_tx_bytes(switch, port_no):
    output = _run(["ovs-ofctl", "-O", "OpenFlow13", "dump-ports", switch])
    return parse_port_tx_bytes(output, port_no)


def _measure_utilization(switch, port_no, capacity_bps, interval):
    before = _port_tx_bytes(switch, port_no)
    started = time.monotonic()
    time.sleep(interval)
    finished = time.monotonic()
    after = _port_tx_bytes(switch, port_no)
    sample = {
        "switch": switch,
        "port": port_no,
        "tx_bytes_before": before,
        "tx_bytes_after": after,
        "elapsed_seconds": round(finished - started, 3),
    }
    if after < before:
        raise RuntimeError("TX byte counter reset on %s port %s" % (switch, port_no))
    elapsed = finished - started
    sample["measured_bps"] = (after - before) * 8.0 / elapsed
    sample["utilization"] = sample["measured_bps"] / capacity_bps
    sample["sample_age_seconds"] = 0.0
    return sample


def _terminate(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _run_probe_flow(source, destination, port, destination_ip, evidence):
    server = destination.popen(
        ["iperf", "-s", "-u", "-p", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    client = None
    try:
        time.sleep(0.5)
        if server.poll() is not None:
            raise RuntimeError("iperf UDP server failed to start on port %d" % port)
        client = source.popen(
            [
                "iperf", "-c", destination_ip, "-u", "-p", str(port),
                "-t", "2", "-b", "1M",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        output, _ = client.communicate(timeout=8)
        evidence.append({
            "port": port,
            "client_returncode": client.returncode,
            "client_output": output.decode("utf-8", errors="replace"),
        })
        if client.returncode:
            raise RuntimeError("iperf route-probe client failed on port %d" % port)
    finally:
        _terminate(client)
        _terminate(server)


def run_probe(net):
    """Run one guarded congestion sample and always stop the generated traffic."""
    if not (ROOT / "controller" / "emergency_controller.py").is_file():
        raise RuntimeError("run this probe from 02_SDN_Implementation")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = EVIDENCE_ROOT / (stamp + "_congestion_reroute")
    out.mkdir(parents=True, exist_ok=False)
    result = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "status": "NOT DEMONSTRATED",
        "traffic_shaping_changed": False,
        "link_settings_changed": False,
        "evidence_dir": str(out),
        "route_probes": [],
    }
    servers = []
    load_client = None
    try:
        _verify_topology(net)
        config = _controller_runtime()
        result["controller_config"] = config
        result["controller_ready_status"] = _wait_for_controller_ready(config)
        baseline_controller_status = _controller_status()
        result["controller_baseline_status"] = baseline_controller_status
        baseline_max = baseline_controller_status.get("max_utilization")
        if not isinstance(baseline_max, (int, float)) or baseline_max >= 0.10:
            raise RuntimeError(
                "fabric is not sufficiently idle for an isolated congestion probe: max utilization=%r"
                % baseline_max
            )
        for port in ROUTE_PORTS:
            qos = _port_qos_capacity(port)
            if (
                qos["root_capacity_bps"] != config["link_capacity_bps"]
                or qos["queue3_max_rate_bps"] != config["link_capacity_bps"]
            ):
                raise RuntimeError(
                    "%s OVS root/queue rates do not match controller capacity %d bps: %r"
                    % (port, config["link_capacity_bps"], qos)
                )
            result.setdefault("ovs_link_capacities", {})[port] = qos

        for host_name in ("h2", "p2", "srv1", "srv2"):
            host = net.get(host_name)
            if not host.cmd("command -v iperf").strip():
                raise RuntimeError("iperf v2 is unavailable on %s" % host_name)

        interval = config["stats_interval_seconds"]
        capacity = config["link_capacity_bps"]
        if 2 * interval >= config["stats_max_age_seconds"]:
            raise RuntimeError(
                "two statistics intervals do not fit within the freshness limit"
            )
        result["validation_target_utilization"] = 0.70
        result["validation_target_note"] = (
            "0.70 is a conservative measurement target, not a congestion-mode "
            "route cutoff; congestion routing uses the configured continuous cost."
        )
        result["controller_freshness_note"] = (
            "Confirm the Ryu terminal reports usable=18/18 and no missing/stale "
            "fallback for the post-load S2-to-S6 route."
        )

        h2, srv2 = net.get("h2"), net.get("srv2")
        time.sleep(2 * interval)
        port_seed = 54000 + (int(time.time()) % 10000)
        baseline_port, load_port, after_port = port_seed, port_seed + 1, port_seed + 2
        _run_probe_flow(h2, srv2, baseline_port, SRV2_IP, result["route_probes"])
        baseline_route = _capture_route(baseline_port)
        result["baseline_route"] = baseline_route
        bottleneck_port = baseline_route["s2_egress_port"]
        result["baseline_link_sample"] = _measure_utilization(
            "s2", bottleneck_port, capacity, interval
        )
        if result["baseline_link_sample"]["utilization"] >= 0.10:
            raise RuntimeError(
                "baseline S2 port %s is already at/above 10%% utilization; "
                "isolate other traffic before this probe" % bottleneck_port
            )
        peer = S2_LINK_PEERS.get(bottleneck_port)
        if peer is None:
            raise RuntimeError("baseline route chose an unverified S2 branch")
        middle, s2_interface, _middle_interface, _in, _out, _s6_in = peer
        result["selected_link"] = {
            "from": "s2",
            "to": middle,
            "egress_interface": s2_interface,
            "egress_port": bottleneck_port,
        }
        background_host_name = "p2" if middle == "s4" else "srv1"
        background_ip = P2_IP if middle == "s4" else SRV1_IP
        background_host = net.get(background_host_name)
        result["background_destination"] = background_host_name
        measured_load_bps = int(capacity * 0.80)
        rate_mbps = measured_load_bps / 1_000_000.0
        offered_rate = ("%gM" % rate_mbps)
        load_duration = max(40, int(4 * interval + 10))
        result["load"] = {
            "source": "h2",
            "destination": background_host_name,
            "destination_ip": background_ip,
            "udp_port": load_port,
            "offered_rate": offered_rate,
            "duration_seconds": load_duration,
            "expected_s2_egress_port": bottleneck_port,
        }

        server = background_host.popen(
            ["iperf", "-s", "-u", "-p", str(load_port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        servers.append(server)
        time.sleep(0.5)
        if server.poll() is not None:
            raise RuntimeError("background iperf server failed to start")
        load_client = h2.popen(
            [
                "iperf", "-c", background_ip, "-u", "-p", str(load_port),
                "-t", str(load_duration), "-b", offered_rate,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        time.sleep(0.5)
        load_flow = _capture_single_switch_flow(
            "s2", H2_IP, background_ip, load_port
        )
        if load_flow["out_port"] != bottleneck_port:
            raise RuntimeError(
                "background flow uses S2 port %s, expected selected branch %s"
                % (load_flow["out_port"], bottleneck_port)
            )
        result["load"]["s2_flow"] = load_flow

        time.sleep(2 * interval)
        if load_client.poll() is not None:
            raise RuntimeError("background iperf ended before fresh stats were sampled")
        result["loaded_link_sample"] = _measure_utilization(
            "s2", bottleneck_port, capacity, interval
        )
        result["controller_loaded_status"] = _wait_for_controller_load(0.70, config, port=bottleneck_port)
        result["loaded_link_sample"]["meets_target"] = (
            result["loaded_link_sample"]["utilization"] >= 0.70
        )
        if not result["loaded_link_sample"]["meets_target"]:
            raise RuntimeError(
                "measured utilization %.3f did not reach the 0.70 validation target"
                % result["loaded_link_sample"]["utilization"]
            )

        _verify_topology(net)
        _run_probe_flow(h2, srv2, after_port, SRV2_IP, result["route_probes"])
        after_route = _capture_route(after_port)
        result["after_congestion_route"] = after_route
        result["controller_after_route_probe"] = _controller_status()
        result["rerouted"] = after_route["path"] != baseline_route["path"]
        status = result["controller_after_route_probe"]
        healthy = (status.get("connected_switch_count") == 6 and
                   status.get("active_directed_links") == 18 and
                   status.get("usable_utilization_ports") == 18)
        post_util = selected_egress_utilization(status, 2, bottleneck_port)
        result["post_route_bottleneck_utilization"] = post_util
        result["status"] = "PASS" if (result["rerouted"] and healthy and
            isinstance(post_util, (int, float)) and post_util >= .70) else "NOT DEMONSTRATED"
        if not result["rerouted"]:
            result["reason"] = "post-load flow remained on the baseline route"

        output, _ = load_client.communicate(timeout=max(10, load_duration))
        result["load"]["client_returncode"] = load_client.returncode
        result["load"]["client_output"] = output.decode("utf-8", errors="replace")
        if load_client.returncode:
            result["status"] = "NOT DEMONSTRATED"
            result["reason"] = "background iperf exited unsuccessfully"
        return result
    except Exception as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
        return result
    finally:
        _terminate(load_client)
        for server in servers:
            _terminate(server)
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (out / "congestion_reroute_results.json").write_text(
            json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
        )
        print(
            "Congestion probe %s: %s; evidence: %s"
            % (result["status"], result.get("reason", result.get("error", "")), out)
        )


if __name__ == "__main__":
    if "net" not in globals():
        raise RuntimeError("execute this script from the existing Mininet CLI with net=net")
    result = run_probe(net)
