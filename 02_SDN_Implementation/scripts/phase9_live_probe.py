"""Capture read-only diagnostics from an already-running Mininet CLI.

Run at the existing Mininet prompt with:
    py exec(open('scripts/phase9_live_probe.py').read(), dict(globals(), net=net))

The probe does not start or stop Ryu, Mininet, OVS bridges, or links. It sends
ICMP probes to measure current connectivity and records the resulting flows.
"""

from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen


def _run(args, timeout=12):
    """Run one read-only command and return its real output and exit status."""
    started = time.monotonic()
    try:
        result = subprocess.run(
            args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=timeout, check=False,
        )
        return {
            "command": list(args), "returncode": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
            "duration_seconds": round(time.monotonic() - started, 3),
        }
    except Exception as exc:
        return {
            "command": list(args), "returncode": None, "stdout": "",
            "stderr": "%s: %s" % (type(exc).__name__, exc),
            "duration_seconds": round(time.monotonic() - started, 3),
        }


def _proc_snapshot():
    records = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", errors="replace"
            ).strip()
            if any(token in command for token in (
                "ryu-manager", "topology/disaster_topology.py", "mnexec"
            )):
                records.append({"pid": int(entry.name), "command": command})
        except (OSError, PermissionError):
            continue
    return sorted(records, key=lambda item: item["pid"])


def _host_snapshot(host):
    intf = host.defaultIntf()
    return {
        "name": host.name,
        "ip": host.IP(intf=intf) if intf else None,
        "mac": host.MAC(intf=intf) if intf else None,
        "interface": intf.name if intf else None,
        "interface_port": getattr(intf, "port", None) if intf else None,
        "ip_addr": host.cmd("ip -o addr show"),
        "ip_link": host.cmd("ip -o link show"),
        "arp_neigh": host.cmd("ip neigh show"),
    }


def _link_snapshot(link):
    result = {"intf1": link.intf1.name, "node1": link.intf1.node.name,
              "intf2": link.intf2.name, "node2": link.intf2.node.name}
    for key, intf in (("port1", link.intf1), ("port2", link.intf2)):
        result[key] = getattr(intf, "port", None)
        try:
            result[key + "_up"] = bool(intf.isUp())
        except Exception as exc:
            result[key + "_up_error"] = "%s: %s" % (type(exc).__name__, exc)
    return result


def phase9_live_probe(net):
    root = Path.cwd()
    if not (root / "controller" / "emergency_controller.py").is_file():
        raise RuntimeError(
            "Run this probe from 02_SDN_Implementation; current directory is %s" % root
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    evidence_dir = root / "evidence" / "phase9" / stamp
    evidence_dir.mkdir(parents=True, exist_ok=False)
    result = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "read-only diagnostics plus ICMP connectivity probes",
        "runtime": {
            "python": sys.version,
            "effective_uid": os.geteuid() if hasattr(os, "geteuid") else None,
            "path": os.environ.get("PATH", ""),
            "tcp_listeners": _run(["ss", "-ltn"]),
            "versions": {},
        },
        "processes": _proc_snapshot(),
        "hosts": [_host_snapshot(host) for host in net.hosts],
        "links": [_link_snapshot(link) for link in net.links],
        "switches": [
            {"name": switch.name, "dpid": getattr(switch, "dpid", None)}
            for switch in net.switches
        ],
        "controller_status": None,
        "ovs_commands": {},
        "flow_tables_before_ping": {},
        "pingall": {},
        "targeted_pings_from_h1": {},
        "flow_tables_after_ping": {},
        "queue_stats": {},
    }

    for name, command in (
        ("python3", ["python3", "--version"]),
        ("ryu_manager", ["ryu-manager", "--version"]),
        ("mininet", ["mn", "--version"]),
        ("ovs_vsctl", ["ovs-vsctl", "--version"]),
        ("ovs_ofctl", ["ovs-ofctl", "--version"]),
        ("iperf3", ["iperf3", "--version"]),
        ("iperf", ["iperf", "-v"]),
    ):
        result["runtime"]["versions"][name] = _run(command, timeout=5)

    try:
        with urlopen("http://127.0.0.1:8080/emergency/status", timeout=3) as response:
            result["controller_status"] = {
                "status": response.status,
                "body": response.read().decode("utf-8", errors="replace"),
            }
    except Exception as exc:
        result["controller_status"] = {
            "error": "%s: %s" % (type(exc).__name__, exc)
        }

    for name, command in (
        ("ovs_show", ["ovs-vsctl", "show"]),
        ("bridges_and_stp", ["ovs-vsctl", "--columns=name,stp_enable,status", "list", "Bridge"]),
        ("ports_and_stp", ["ovs-vsctl", "--columns=name,status", "list", "Port"]),
        ("qos", ["ovs-vsctl", "list", "QoS"]),
        ("queues", ["ovs-vsctl", "list", "Queue"]),
        ("ports", ["ovs-vsctl", "--columns=name,ofport,link_state,admin_state,mac_in_use", "list", "Interface"]),
    ):
        result["ovs_commands"][name] = _run(command)

    for switch in net.switches:
        result["flow_tables_before_ping"][switch.name] = _run(
            ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch.name]
        )

    ping_output = io.StringIO()
    ping_started = time.monotonic()
    try:
        with redirect_stdout(ping_output):
            packet_loss = net.pingAll(timeout=1)
        result["pingall"] = {
            "packet_loss_percent": packet_loss,
            "packet_delivery_percent": 100.0 - packet_loss,
            "duration_seconds": round(time.monotonic() - ping_started, 3),
            "stdout": ping_output.getvalue(),
        }
    except Exception as exc:
        result["pingall"] = {
            "error": "%s: %s" % (type(exc).__name__, exc),
            "stdout": ping_output.getvalue(),
        }

    try:
        source = net.get("h1")
    except Exception:
        source = None
    if source is not None:
        for host in net.hosts:
            if host.name == source.name:
                continue
            result["targeted_pings_from_h1"][host.name] = source.cmd(
                "ping -c 2 -W 1 %s" % host.IP()
            )

    for host in net.hosts:
        result["hosts"][[h["name"] for h in result["hosts"]].index(host.name)]["arp_neigh_after_ping"] = host.cmd(
            "ip neigh show"
        )
    for switch in net.switches:
        result["flow_tables_after_ping"][switch.name] = _run(
            ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch.name]
        )
        result.setdefault("queue_stats", {})[switch.name] = _run(
            ["ovs-ofctl", "-O", "OpenFlow13", "queue-stats", switch.name]
        )

    json_path = evidence_dir / "live_diagnostics.json"
    json_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    summary = [
        "# Phase 9 live topology diagnostics",
        "",
        "- Timestamp (UTC): %s" % result["timestamp_utc"],
        "- Running processes observed: %d" % len(result["processes"]),
        "- Hosts: %d" % len(result["hosts"]),
        "- Mininet links: %d" % len(result["links"]),
        "- Switches: %d" % len(result["switches"]),
        "- Controller REST status: `%s`" % result["controller_status"],
        "- Pingall packet loss: `%s`" % result["pingall"].get("packet_loss_percent", "not measured"),
        "- Pingall captured output: `%s`" % result["pingall"].get("stdout", "").replace("\n", " ").strip(),
        "",
        "The detailed JSON contains observed host/interface addresses, ARP neighbors,",
        "link and port mappings, OVS/STP/QoS output, flow tables before and after ICMP,",
        "targeted H1 pings, queue statistics, process information, and command errors.",
        "No services, bridges, ports, or links were started, stopped, or modified by this probe.",
    ]
    (evidence_dir / "report.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("Phase 9 diagnostics saved to %s" % evidence_dir)
    print("Hosts=%d switches=%d links=%d pingall_loss=%s%%" % (
        len(result["hosts"]), len(result["switches"]), len(result["links"]),
        result["pingall"].get("packet_loss_percent", "unavailable"),
    ))
    return result


result = phase9_live_probe(net)
