"""One clean Mininet startup validation for the Dijkstra/QoS controller."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController

from topology.disaster_topology import DisasterTopology
from topology.stp import disable_ovs_stp
from scripts.member2_preflight import wait_ready


ROOT = Path("/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation")
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / ("closeout_startup_" + STAMP)
OUT.mkdir(parents=False, exist_ok=False)


def command(argv):
    result = subprocess.run(
        argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False,
    )
    return {"argv": argv, "returncode": result.returncode, "stdout": result.stdout}


def main():
    result = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "status": "NOT DEMONSTRATED",
        "evidence_dir": str(OUT),
    }
    net = None
    try:
        result["environment"] = {
            "uname": command(["uname", "-a"])["stdout"].strip(),
            "ubuntu": command(["lsb_release", "-ds"])["stdout"].strip(),
            "python": command(["python3", "--version"])["stdout"].strip(),
            "ryu": command(["bash", "-lc", "source /home/mahati/miniconda3/etc/profile.d/conda.sh; conda activate sdn-ryu-final-validation-20261203; ryu-manager --version"])["stdout"].strip(),
            "mininet": command(["mn", "--version"])["stdout"].strip(),
            "ovs": command(["ovs-vsctl", "--version"])["stdout"].strip(),
            "iperf": command(["iperf", "--version"])["stdout"].strip(),
            "tcpdump": command(["tcpdump", "--version"])["stdout"].strip(),
        }
        (OUT / "environment.json").write_text(
            json.dumps(result["environment"], indent=2), encoding="utf-8",
        )

        net = Mininet(
            topo=DisasterTopology(),
            controller=None,
            switch=OVSSwitch,
            build=False,
            autoSetMacs=True,
        )
        net.addController(
            "c0", controller=RemoteController,
            ip="127.0.0.1", port=6653,
        )
        net.build()
        net.start()
        disable_ovs_stp([switch.name for switch in net.switches], subprocess.run)

        data_ports = [
            intf.name
            for switch in net.switches
            for port_no, intf in switch.intfs.items()
            if port_no != 0 and intf.name != "lo"
        ]
        env = os.environ.copy()
        env["SDN_QOS_ENABLED"] = "1"
        env["SDN_QOS_LINK_BPS"] = "100000000"
        qos = subprocess.run(
            ["/usr/bin/python3", str(ROOT / "scripts" / "configure_ovs_qos.py"),
             "--ports", *data_ports],
            cwd=str(ROOT), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, check=False,
        )
        (OUT / "qos_configuration.txt").write_text(
            qos.stdout + qos.stderr, encoding="utf-8",
        )
        if qos.returncode:
            raise RuntimeError("QoS setup failed: %s" % qos.stderr)

        wait_ready(90)
        with urlopen("http://127.0.0.1:8080/topology/status", timeout=5) as response:
            status = json.loads(response.read().decode())
        result["controller_status"] = status
        (OUT / "controller_status.json").write_text(
            json.dumps(status, indent=2), encoding="utf-8",
        )
        time.sleep(2)
        net.get("h1").cmd("ping -n -c 2 -W 1 10.0.0.4 >/dev/null 2>&1")
        net.get("h2").cmd("ping -n -c 2 -W 1 10.0.0.1 >/dev/null 2>&1")
        time.sleep(1)
        ping_loss = net.pingAll(timeout=1)
        if ping_loss:
            time.sleep(2)
            ping_loss = net.pingAll(timeout=1)
        result["pingall_loss_percent"] = ping_loss
        (OUT / "pingall.txt").write_text(
            "packet_loss_percent=%s\n" % ping_loss, encoding="utf-8",
        )

        for switch in net.switches:
            flows = subprocess.run(
                ["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch.name],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, check=False,
            )
            (OUT / ("%s_flows.txt" % switch.name)).write_text(
                flows.stdout or flows.stderr, encoding="utf-8",
            )
        for port in ("s1-eth1", "s1-eth2", "s2-eth3", "s2-eth4"):
            configured = subprocess.run(
                ["ovs-vsctl", "get", "Port", port, "qos"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, check=False,
            )
            (OUT / ("%s_qos.txt" % port)).write_text(
                configured.stdout or configured.stderr, encoding="utf-8",
            )
        result["expected_switches"] = sorted(switch.name for switch in net.switches)
        result["host_count"] = len(net.hosts)
        result["link_count"] = len(net.links)
        result["qos_ready"] = status.get("qos_enabled") is True
        result["dijkstra_ready"] = status.get("routing_algorithm") == "dijkstra"
        result["status"] = (
            "PASS"
            if status.get("connected_switch_count") == 6
            and status.get("active_directed_links") == 18
            and status.get("qos_enabled") is True
            and status.get("routing_algorithm") == "dijkstra"
            and ping_loss == 0
            else "PARTIAL"
        )
    except Exception as exc:
        result["status"] = "NOT DEMONSTRATED"
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    finally:
        if net is not None:
            net.stop()
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (OUT / "startup_results.json").write_text(
            json.dumps(result, indent=2, sort_keys=True), encoding="utf-8",
        )
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
