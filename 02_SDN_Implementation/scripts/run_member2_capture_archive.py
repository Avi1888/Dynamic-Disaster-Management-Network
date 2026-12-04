"""Run the existing genuine capture orchestrator into a new timestamped archive."""

from datetime import datetime, timezone
import re
from pathlib import Path
import subprocess
import os

from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController

from topology.disaster_topology import DisasterTopology
from scripts.member2_preflight import wait_ready


ROOT = Path("/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation")
SOURCE = ROOT / "evidence" / "member1_pcap_captures_20261203_153800" / "run_all_captures.py"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = ROOT / "evidence" / ("member2_fresh_" + STAMP)


def main():
    OUT.mkdir(parents=False, exist_ok=False)
    for relative in (
        "commands",
        "logs/controller",
        "logs/ovs",
        "logs/scenario_logs",
        "statistics/flow_statistics",
        "statistics/queue_statistics",
    ):
        (OUT / relative).mkdir(parents=True, exist_ok=True)
    source = SOURCE.read_text(encoding="utf-8")
    source = re.sub(
        r'^OUT = ROOT / "evidence" / "[^"]+"$',
        'OUT = ROOT / "evidence" / "%s"' % OUT.name,
        source,
        count=1,
        flags=re.M,
    )

    net = Mininet(
        topo=DisasterTopology(),
        controller=None,
        switch=OVSSwitch,
        build=False,
        autoSetMacs=True,
    )
    net.addController(
        "c0",
        controller=RemoteController,
        ip="127.0.0.1",
        port=6653,
    )
    net.build()
    net.start()
    data_ports = [
        intf.name
        for switch in net.switches
        for port_no, intf in switch.intfs.items()
        if port_no != 0 and intf.name != "lo"
    ]
    qos_env = os.environ.copy()
    qos_env["SDN_QOS_ENABLED"] = "1"
    qos_env["SDN_QOS_LINK_BPS"] = "100000000"
    configure = subprocess.run(
        [
            "python3",
            str(ROOT / "scripts" / "configure_ovs_qos.py"),
            "--ports",
            *data_ports,
        ],
        cwd=str(ROOT),
        env=qos_env,
        capture_output=True,
        text=True,
        check=False,
    )
    if configure.returncode:
        raise RuntimeError(
            "Initial OVS QoS configuration failed: %s %s"
            % (configure.stdout.strip(), configure.stderr.strip())
        )
    wait_ready(90)
    try:
        namespace = {
            "__name__": "__member2_capture_archive__",
            "__file__": str(SOURCE),
            "net": net,
        }
        exec(compile(source, str(SOURCE), "exec"), namespace)
        namespace["main"](net)
    finally:
        net.stop()


if __name__ == "__main__":
    main()
