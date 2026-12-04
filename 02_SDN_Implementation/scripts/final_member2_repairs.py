"""One focused live repair run for congestion, emergency, and enabled QoS evidence."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.request import Request, urlopen

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController

from topology.disaster_topology import DisasterTopology
from topology.stp import disable_ovs_stp
from scripts.member2_preflight import wait_ready


ROOT = Path("/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation")
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / ("member2_final_repair_" + STAMP)
RYU = "/home/mahati/miniconda3/envs/sdn-ryu-final-validation-20261203/bin/ryu-manager"
STATUS = "http://127.0.0.1:8080/topology/status"


def running_project_ryu():
    result = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            argv = (entry / "cmdline").read_bytes().decode(errors="replace")
            if "ryu-manager" in argv and "controller/emergency_controller.py" in argv:
                result.append(int(entry.name))
        except (OSError, PermissionError):
            continue
    return result


def stop_ryu():
    for pid in running_project_ryu():
        os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 10
        while Path("/proc/%d" % pid).exists() and time.monotonic() < deadline:
            time.sleep(.1)
    time.sleep(.5)


def start_ryu(algorithm, qos_enabled):
    stop_ryu()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["SDN_ROUTING_ALGORITHM"] = algorithm
    env["SDN_QOS_ENABLED"] = "1" if qos_enabled else "0"
    env["SDN_RYU_VERBOSE"] = "1"
    env["SDN_DEFAULT_LINK_BPS"] = "100000000"
    env["SDN_QOS_LINK_BPS"] = "100000000"
    log = OUT / ("ryu_%s.log" % algorithm)
    fh = log.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [RYU, "--verbose", "--observe-links", "--ofp-listen-host", "127.0.0.1",
         "--ofp-tcp-listen-port", "6653", "--wsapi-host", "127.0.0.1",
         "--wsapi-port", "8080", "controller/emergency_controller.py"],
        cwd=str(ROOT),
        env=env,
        stdout=fh,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    deadline = time.monotonic() + 90
    latest = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Ryu exited during startup; see %s" % log)
        try:
            with urlopen(STATUS, timeout=3) as response:
                latest = json.loads(response.read().decode())
            if (latest.get("routing_algorithm") == algorithm
                    and latest.get("qos_enabled") is qos_enabled
                    and latest.get("connected_switch_count") == 6
                    and latest.get("active_directed_links") == 18):
                return process, log, latest
        except Exception:
            pass
        time.sleep(.5)
    raise RuntimeError("Ryu did not become ready: %r" % latest)


def configure_qos(net):
    data_ports = [
        intf.name
        for switch in net.switches
        for port_no, intf in switch.intfs.items()
        if port_no != 0 and intf.name != "lo"
    ]
    env = os.environ.copy()
    env["SDN_QOS_ENABLED"] = "1"
    env["SDN_QOS_LINK_BPS"] = "100000000"
    result = subprocess.run(
        ["/usr/bin/python3", str(ROOT / "scripts" / "configure_ovs_qos.py"),
         "--ports", *data_ports],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    (OUT / "qos_configuration.txt").write_text(
        "COMMAND: /usr/bin/python3 scripts/configure_ovs_qos.py --ports %s\n"
        "RETURN_CODE: %d\nSTDOUT:\n%s\nSTDERR:\n%s\n"
        % (" ".join(data_ports), result.returncode, result.stdout, result.stderr),
        encoding="utf-8",
    )
    if result.returncode:
        raise RuntimeError("QoS configuration failed: %s" % result.stderr)
    return data_ports


def dump_ovs(prefix):
    for switch in ("s1", "s2", "s3", "s4", "s5", "s6"):
        flows = subprocess.run(
            ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch],
            capture_output=True, text=True, check=False,
        )
        (OUT / ("%s_%s_flows.txt" % (prefix, switch))).write_text(
            flows.stdout or flows.stderr, encoding="utf-8",
        )
        ports = subprocess.run(
            ["ovs-ofctl", "-O", "OpenFlow13", "dump-ports", switch],
            capture_output=True, text=True, check=False,
        )
        (OUT / ("%s_%s_ports.txt" % (prefix, switch))).write_text(
            ports.stdout or ports.stderr, encoding="utf-8",
        )


def tcpdump(path, interface, bpf):
    command = ["tcpdump", "-i", interface, "-nn", "-s", "0", "-U", "-w", str(path)]
    if bpf:
        command.extend(bpf)
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1)
    if process.poll() is not None:
        stdout, stderr = process.communicate()
        raise RuntimeError("tcpdump failed: %s %s" % (stdout, stderr))
    return process, command


def stop_tcpdump(process, command, path):
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
    stdout, stderr = process.communicate(timeout=15)
    read = subprocess.run(["tcpdump", "-nn", "-r", str(path)], capture_output=True)
    record = {
        "command": " ".join(command),
        "interface": command[3],
        "path": str(path),
        "size_bytes": path.stat().st_size if path.is_file() else 0,
        "packet_count": read.stdout.count(b"\n"),
        "readable": path.is_file() and read.returncode == 0 and read.stdout.count(b"\n") > 0,
        "tcpdump_stderr": stderr,
    }
    (OUT / (path.stem + "_validation.json")).write_text(
        json.dumps(record, indent=2), encoding="utf-8",
    )
    return record


def run_probe(script, net):
    namespace = {"__name__": "__main__", "__file__": str(script), "net": net}
    exec(compile(script.read_text(encoding="utf-8"), str(script), "exec"), namespace)
    return namespace.get("result")


def run_emergency_qos_phase(net):
    dijkstra_process, dijkstra_log, _ = start_ryu("dijkstra", True)
    wait_ready(90)
    net.get("r1").cmd("ping -n -c 3 -W 1 10.0.0.1 >/dev/null 2>&1")
    net.get("h1").cmd("ping -n -c 3 -W 1 10.0.0.2 >/dev/null 2>&1")
    time.sleep(3)
    dump_ovs("before_qos")

    emergency_on = None
    for attempt in range(1, 6):
        try:
            emergency_on = set_emergency("on")
            break
        except Exception:
            time.sleep(1)
    if emergency_on is None:
        raise RuntimeError("Emergency REST remained unavailable after five readiness retries")
    (OUT / "emergency_on.json").write_text(
        json.dumps(emergency_on, indent=2), encoding="utf-8",
    )

    before_queue = subprocess.run(
        ["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", "s1", "1"],
        capture_output=True, text=True, check=False,
    )
    (OUT / "emergency_queue_before.txt").write_text(
        before_queue.stdout or before_queue.stderr, encoding="utf-8",
    )

    emergency_pcap, emergency_cmd = tcpdump(
        OUT / "emergency_traffic.pcap",
        "s1-eth1",
        ["udp", "and", "src", "host", "10.0.0.2", "and", "dst", "host", "10.0.0.1", "and", "dst", "port", "5001"],
    )
    server = net.get("h1").popen(
        ["iperf", "-s", "-u", "-p", "5001"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    time.sleep(.5)
    client = net.get("r1").popen(
        ["iperf", "-c", "10.0.0.1", "-u", "-p", "5001", "-t", "5", "-b", "10M"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    try:
        client_output, _ = client.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        client.kill()
        client_output, _ = client.communicate()
    time.sleep(.5)
    emergency_capture = stop_tcpdump(emergency_pcap, emergency_cmd, OUT / "emergency_traffic.pcap")
    if server.poll() is None:
        server.terminate()
        server.wait(timeout=3)
    server_output, _ = server.communicate()

    after_queue = subprocess.run(
        ["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", "s1", "1"],
        capture_output=True, text=True, check=False,
    )
    (OUT / "emergency_queue_after.txt").write_text(
        after_queue.stdout or after_queue.stderr, encoding="utf-8",
    )
    flow_dump = subprocess.run(
        ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", "s1"],
        capture_output=True, text=True, check=False,
    )
    flow_text = flow_dump.stdout or flow_dump.stderr
    (OUT / "emergency_s1_flows.txt").write_text(flow_text, encoding="utf-8")
    verbose = subprocess.run(
        ["tcpdump", "-nn", "-v", "-r", str(OUT / "emergency_traffic.pcap"), "-c", "5"],
        capture_output=True, text=True, check=False,
    )
    dscp_text = verbose.stdout.lower()
    (OUT / "emergency_dscp_verbose.txt").write_text(verbose.stdout, encoding="utf-8")

    emergency_off = set_emergency("off")
    (OUT / "emergency_off.json").write_text(
        json.dumps(emergency_off, indent=2), encoding="utf-8",
    )

    qos = run_probe(ROOT / "scripts" / "qos_enforcement_probe.py", net)
    dump_ovs("after_qos")
    (OUT / "emergency_output.txt").write_text(
        client_output.decode(errors="replace") + "\n" + server_output.decode(errors="replace"),
        encoding="utf-8",
    )
    (OUT / "qos_results.json").write_text(
        json.dumps(qos, indent=2, sort_keys=True), encoding="utf-8",
    )

    status = (
        "PASS"
        if emergency_capture["readable"]
        and "priority=300" in flow_text
        and "set_queue:1" in flow_text
        and ("dscp 46" in dscp_text or "tos 0xb8" in dscp_text)
        else "PARTIAL"
    )
    return {
        "status": status,
        "capture": emergency_capture,
        "priority_300_and_queue_1": "priority=300" in flow_text and "set_queue:1" in flow_text,
        "dscp_verified": "dscp 46" in dscp_text or "tos 0xb8" in dscp_text,
        "client_output": client_output.decode(errors="replace"),
        "server_output": server_output.decode(errors="replace"),
        "qos_status": qos.get("status"),
        "qos_checks": qos.get("checks"),
    }


def set_emergency(mode):
    request = Request("http://127.0.0.1:8080/emergency/%s" % mode, method="POST")
    with urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode())


def main():
    OUT.mkdir(parents=False, exist_ok=False)
    net = Mininet(
        topo=DisasterTopology(), controller=None, switch=OVSSwitch,
        build=False, autoSetMacs=True,
    )
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    net.build()
    net.start()
    disable_ovs_stp([switch.name for switch in net.switches], subprocess.run)
    configure_qos(net)
    if "--emergency-only" in sys.argv:
        results = {"started_utc": datetime.now(timezone.utc).isoformat()}
        try:
            results["emergency_qos"] = run_emergency_qos_phase(net)
        except Exception as exc:
            results["emergency_qos"] = {"status": "NOT DEMONSTRATED", "error": "%s: %s" % (type(exc).__name__, exc)}
        finally:
            net.stop()
            stop_ryu()
            results["finished_utc"] = datetime.now(timezone.utc).isoformat()
            (OUT / "emergency_qos_results.json").write_text(
                json.dumps(results, indent=2, sort_keys=True), encoding="utf-8",
            )
        print(json.dumps(results, indent=2, sort_keys=True))
        return
    congestion_process, congestion_log, _ = start_ryu("congestion", True)
    wait_ready(90)
    net.pingAll(timeout=1)
    results = {"started_utc": datetime.now(timezone.utc).isoformat()}

    try:
        dump_ovs("before_congestion")
        congestion_pcap, congestion_cmd = tcpdump(
            OUT / "congestion_rerouting.pcap",
            "s2-eth1",
            ["host", "10.0.0.4", "and", "host", "10.0.0.8"],
        )
        branch3, branch3_cmd = tcpdump(
            OUT / "congestion_s2_eth3.pcap",
            "s2-eth3",
            ["host", "10.0.0.4", "and", "host", "10.0.0.8"],
        )
        branch4, branch4_cmd = tcpdump(
            OUT / "congestion_s2_eth4.pcap",
            "s2-eth4",
            ["host", "10.0.0.4", "and", "host", "10.0.0.8"],
        )
        try:
            congestion = run_probe(ROOT / "scripts" / "congestion_reroute_probe.py", net)
        finally:
            congestion_capture = stop_tcpdump(congestion_pcap, congestion_cmd, OUT / "congestion_rerouting.pcap")
            branch3_capture = stop_tcpdump(branch3, branch3_cmd, OUT / "congestion_s2_eth3.pcap")
            branch4_capture = stop_tcpdump(branch4, branch4_cmd, OUT / "congestion_s2_eth4.pcap")
        dump_ovs("after_congestion")
        (OUT / "congestion_results.json").write_text(
            json.dumps(congestion, indent=2, sort_keys=True), encoding="utf-8",
        )
        results["congestion"] = {
            "status": congestion.get("status"),
            "rerouted": congestion.get("rerouted"),
            "baseline_route": congestion.get("baseline_route"),
            "after_route": congestion.get("after_congestion_route"),
            "loaded_link_sample": congestion.get("loaded_link_sample"),
            "post_bottleneck_utilization": congestion.get("post_route_bottleneck_utilization"),
            "captures": [congestion_capture, branch3_capture, branch4_capture],
        }
    except Exception as exc:
        results["congestion"] = {"status": "NOT DEMONSTRATED", "error": "%s: %s" % (type(exc).__name__, exc)}
    finally:
        if congestion_process is not None:
            stop_ryu()

    dijkstra_process = None
    try:
        dijkstra_process, dijkstra_log, _ = start_ryu("dijkstra", True)
        dump_ovs("before_qos")

        emergency_before = set_emergency("on")
        (OUT / "emergency_on.json").write_text(
            json.dumps(emergency_before, indent=2), encoding="utf-8",
        )
        before_queue = subprocess.run(
            ["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", "s1", "1"],
            capture_output=True, text=True, check=False,
        )
        (OUT / "emergency_queue_before.txt").write_text(
            before_queue.stdout or before_queue.stderr, encoding="utf-8",
        )

        emergency_pcap, emergency_cmd = tcpdump(
            OUT / "emergency_traffic.pcap",
            "s1-eth1",
            ["udp", "and", "src", "host", "10.0.0.2", "and", "dst", "host", "10.0.0.1", "and", "dst", "port", "5001"],
        )
        server = net.get("h1").popen(["iperf", "-s", "-u", "-p", "5001"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        time.sleep(.5)
        client = net.get("r1").popen(
            ["iperf", "-c", "10.0.0.1", "-u", "-p", "5001", "-t", "5", "-b", "10M"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        try:
            emergency_client_output, _ = client.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            client.kill()
            emergency_client_output, _ = client.communicate()
        time.sleep(.5)
        emergency_capture = stop_tcpdump(emergency_pcap, emergency_cmd, OUT / "emergency_traffic.pcap")
        after_queue = subprocess.run(
            ["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", "s1", "1"],
            capture_output=True, text=True, check=False,
        )
        (OUT / "emergency_queue_after.txt").write_text(
            after_queue.stdout or after_queue.stderr, encoding="utf-8",
        )
        emergency_flows = subprocess.run(
            ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", "s1"],
            capture_output=True, text=True, check=False,
        )
        (OUT / "emergency_s1_flows.txt").write_text(
            emergency_flows.stdout or emergency_flows.stderr, encoding="utf-8",
        )
        verbose_pcap = subprocess.run(
            ["tcpdump", "-nn", "-v", "-r", str(OUT / "emergency_traffic.pcap"), "-c", "5"],
            capture_output=True, text=True, check=False,
        )
        (OUT / "emergency_dscp_verbose.txt").write_text(
            verbose_pcap.stdout, encoding="utf-8",
        )
        emergency_off = set_emergency("off")
        (OUT / "emergency_off.json").write_text(
            json.dumps(emergency_off, indent=2), encoding="utf-8",
        )
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=3)
        emergency_server_output, _ = server.communicate()

        qos = run_probe(ROOT / "scripts" / "qos_enforcement_probe.py", net)
        dump_ovs("after_qos")
        (OUT / "emergency_output.txt").write_text(
            emergency_client_output.decode(errors="replace") + "\n" + emergency_server_output.decode(errors="replace"),
            encoding="utf-8",
        )
        (OUT / "qos_results.json").write_text(json.dumps(qos, indent=2, sort_keys=True), encoding="utf-8")
        flow_text = emergency_flows.stdout or emergency_flows.stderr
        dscp_text = verbose_pcap.stdout.lower()
        emergency_status = (
            "PASS"
            if (
                emergency_capture["readable"]
                and "priority=300" in flow_text
                and "set_queue:1" in flow_text
                and ("dscp 46" in dscp_text or "tos 0xb8" in dscp_text)
            )
            else "PARTIAL"
        )
        results["emergency"] = {
            "status": emergency_status,
            "capture": emergency_capture,
            "client_output": emergency_client_output.decode(errors="replace"),
            "server_output": emergency_server_output.decode(errors="replace"),
            "priority_300_and_queue_1": "priority=300" in flow_text and "set_queue:1" in flow_text,
            "dscp_verified": "dscp 46" in dscp_text or "tos 0xb8" in dscp_text,
        }
        results["qos"] = {"status": qos.get("status"), "checks": qos.get("checks"), "error": qos.get("error")}
    except Exception as exc:
        results["emergency"] = {"status": "NOT DEMONSTRATED", "error": "%s: %s" % (type(exc).__name__, exc)}
        results["qos"] = {"status": "NOT DEMONSTRATED", "error": "%s: %s" % (type(exc).__name__, exc)}
    finally:
        net.stop()
        stop_ryu()

    results["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (OUT / "repair_results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
