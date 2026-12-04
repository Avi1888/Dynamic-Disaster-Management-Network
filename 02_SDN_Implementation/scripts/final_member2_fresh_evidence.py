"""Run fresh ECMP, congestion, and failover evidence in the existing SDN controller."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import time

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController

from topology.disaster_topology import DisasterTopology
from topology.stp import disable_ovs_stp
from scripts.member2_preflight import wait_ready


ROOT = Path("/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation")
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / ("member2_final_" + STAMP)
OUT.mkdir(parents=False, exist_ok=False)


def utc():
    return datetime.now(timezone.utc).isoformat()


def start_tcpdump(interface, path, bpf):
    command = ["tcpdump", "-i", interface, "-nn", "-s", "0", "-U", "-w", str(path)]
    if bpf:
        command.extend(bpf)
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1)
    if process.poll() is not None:
        out, err = process.communicate(timeout=5)
        raise RuntimeError("tcpdump failed: %s %s" % (out, err))
    return process, command


def stop_tcpdump(process, command, path):
    if process.poll() is None:
        process.send_signal(2)
    out, err = process.communicate(timeout=15)
    packets = 0
    if path.is_file():
        read = subprocess.run(["tcpdump", "-nn", "-r", str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        packets = read.stdout.count(b"\n")
    return {
        "command": " ".join(command),
        "interface": command[3],
        "path": str(path),
        "size_bytes": path.stat().st_size if path.is_file() else 0,
        "packet_count": packets,
        "readable": path.is_file() and path.stat().st_size > 24 and packets > 0,
        "tcpdump_stdout": out,
        "tcpdump_stderr": err,
    }


def dump_flows(net, directory, prefix):
    directory.mkdir(parents=True, exist_ok=True)
    for switch in net.switches:
        output = switch.cmd("ovs-ofctl -O OpenFlow13 dump-flows %s" % switch.name)
        (directory / ("%s_%s_flows.txt" % (prefix, switch.name))).write_text(output, encoding="utf-8")


def run_probe(script, net):
    namespace = runpy.run_path(str(script), init_globals={"net": net})
    return namespace.get("result")


def copy_newest(source_root, name, destination):
    candidates = sorted(source_root.glob("*/%s" % name), key=lambda p: p.stat().st_mtime, reverse=True)
    if candidates:
        shutil.copy2(candidates[0], destination)
        return candidates[0]
    return None


def main():
    os.chdir(ROOT)
    (OUT / "environment").mkdir()
    environment = {
        "started_utc": utc(),
        "working_directory": str(ROOT),
        "evidence_directory": str(OUT),
        "linux": subprocess.run(["uname", "-a"], capture_output=True, text=True).stdout.strip(),
        "python": subprocess.run(["python3", "--version"], capture_output=True, text=True).stdout.strip(),
        "mininet": subprocess.run(["mn", "--version"], capture_output=True, text=True).stdout.strip(),
        "ovs": subprocess.run(["ovs-vsctl", "--version"], capture_output=True, text=True).stdout.strip(),
        "iperf": subprocess.run(["iperf", "--version"], stdout=subprocess.PIPE, text=True, stderr=subprocess.STDOUT).stdout.strip(),
        "tcpdump": subprocess.run(["tcpdump", "--version"], stdout=subprocess.PIPE, text=True, stderr=subprocess.STDOUT).stdout.strip(),
    }
    (OUT / "environment" / "environment.json").write_text(json.dumps(environment, indent=2), encoding="utf-8")

    net = Mininet(topo=DisasterTopology(), controller=None, switch=OVSSwitch,
                  build=False, autoSetMacs=True)
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    net.build()
    net.start()
    disable_ovs_stp([switch.name for switch in net.switches], subprocess.run)
    wait_ready(90)
    net.pingAll(timeout=1)

    results = {"started_utc": utc(), "scenarios": {}}

    # Fresh ECMP capture and probe.
    ecmp_dir = OUT / "ecmp"
    ecmp_dir.mkdir()
    p1, c1 = start_tcpdump("s2-eth3", ecmp_dir / "ecmp_s2_eth3.pcap",
                           ["host", "10.0.0.4", "and", "host", "10.0.0.8"])
    p2, c2 = start_tcpdump("s2-eth4", ecmp_dir / "ecmp_s2_eth4.pcap",
                           ["host", "10.0.0.4", "and", "host", "10.0.0.8"])
    try:
        dump_flows(net, ecmp_dir, "ecmp_before")
        ecmp_result = run_probe(ROOT / "scripts" / "ecmp_live_probe.py", net)
        dump_flows(net, ecmp_dir, "ecmp_after")
    finally:
        i1 = stop_tcpdump(p1, c1, ecmp_dir / "ecmp_s2_eth3.pcap")
        i2 = stop_tcpdump(p2, c2, ecmp_dir / "ecmp_s2_eth4.pcap")
    (ecmp_dir / "ecmp_results.json").write_text(json.dumps(ecmp_result, indent=2, sort_keys=True), encoding="utf-8")
    (ecmp_dir / "pcap_validation.json").write_text(json.dumps([i1, i2], indent=2), encoding="utf-8")
    results["scenarios"]["ecmp"] = {"status": ecmp_result.get("status"), "evidence": str(ecmp_dir)}

    # Fresh congestion capture and probe.
    congestion_dir = OUT / "congestion"
    congestion_dir.mkdir()
    pc, cc = start_tcpdump("s2-eth1", congestion_dir / "congestion_rerouting.pcap",
                           ["host", "10.0.0.4", "and", "host", "10.0.0.8"])
    try:
        dump_flows(net, congestion_dir, "congestion_before")
        congestion_result = run_probe(ROOT / "scripts" / "congestion_reroute_probe.py", net)
        dump_flows(net, congestion_dir, "congestion_after")
    finally:
        congestion_pcap = stop_tcpdump(pc, cc, congestion_dir / "congestion_rerouting.pcap")
    (congestion_dir / "congestion_results.json").write_text(
        json.dumps(congestion_result, indent=2, sort_keys=True), encoding="utf-8")
    (congestion_dir / "pcap_validation.json").write_text(
        json.dumps(congestion_pcap, indent=2), encoding="utf-8")
    results["scenarios"]["congestion"] = {
        "status": congestion_result.get("status"),
        "error": congestion_result.get("error"),
        "reason": congestion_result.get("reason"),
        "evidence": str(congestion_dir),
    }

    # Fresh failover capture and probe.
    failover_dir = OUT / "failover"
    failover_dir.mkdir()
    pf, cf = start_tcpdump("any", failover_dir / "link_failure_recovery.pcap",
                           ["icmp", "and", "host", "10.0.0.1", "and", "host", "10.0.0.4"])
    try:
        failover_result = run_probe(ROOT / "scripts" / "failover_convergence_probe.py", net)
    finally:
        failover_pcap = stop_tcpdump(pf, cf, failover_dir / "link_failure_recovery.pcap")
    (failover_dir / "failover_results.json").write_text(
        json.dumps(failover_result, indent=2, sort_keys=True), encoding="utf-8")
    (failover_dir / "pcap_validation.json").write_text(
        json.dumps(failover_pcap, indent=2), encoding="utf-8")
    results["scenarios"]["failover"] = {
        "status": failover_result.get("status"),
        "continuous_ping": failover_result.get("continuous_ping"),
        "evidence": str(failover_dir),
    }

    results["finished_utc"] = utc()
    (OUT / "fresh_results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    net.stop()
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
