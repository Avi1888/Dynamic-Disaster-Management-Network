"""Six-switch, eight-host partially meshed Mininet disaster network.

Switch names are lowercase Mininet IDs (s1 through s6), corresponding to the
project labels S1 through S6. All switch-side ports are explicit and documented
in 02_SDN_Implementation/README.md.
"""

from mininet.cli import CLI
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo
from pathlib import Path
import math
import os
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from controller.fabric import FABRIC_LINKS, SWITCH_DPID_BY_NAME, SWITCH_NAME_BY_DPID
from topology.stp import disable_ovs_stp
from scripts.member2_preflight import capacity_bps, wait_ready, apply_baseline_cap


class DisasterTopology(Topo):
    """Build the documented S1-S6 network with redundant switch paths."""

    def build(self):
        switches = {
            f"s{number}": self.addSwitch(
                f"s{number}",
                dpid="%016x" % SWITCH_DPID_BY_NAME[f"s{number}"],
                protocols="OpenFlow13",
                failMode="secure",
                stp=False,
            )
            for number in range(1, 7)
        }

        # Host names are lowercase Mininet node IDs; logical names and IPs are
        # H1=.1, R1=.2, P1=.3, H2=.4, R2=.5, P2=.6, Srv1=.7, Srv2=.8.
        hosts = (
            ("h1", "10.0.0.1/24", "s1", 1),
            ("r1", "10.0.0.2/24", "s1", 2),
            ("p1", "10.0.0.3/24", "s1", 3),
            ("h2", "10.0.0.4/24", "s2", 1),
            ("r2", "10.0.0.5/24", "s3", 1),
            ("p2", "10.0.0.6/24", "s4", 1),
            ("srv1", "10.0.0.7/24", "s5", 1),
            ("srv2", "10.0.0.8/24", "s6", 1),
        )
        for name, address, switch_name, switch_port in hosts:
            host = self.addHost(name, ip=address)
            # Explicitly assign host NIC port 0 and its switch-facing port.
            self.addLink(host, switches[switch_name], port1=0, port2=switch_port)

        # Redundant partially meshed fabric. Each tuple is
        # (switch A, A port, switch B, B port).
        for dpid_a, port_a, dpid_b, port_b in FABRIC_LINKS:
            switch_a = SWITCH_NAME_BY_DPID[dpid_a]
            switch_b = SWITCH_NAME_BY_DPID[dpid_b]
            self.addLink(
                switches[switch_a],
                switches[switch_b],
                port1=port_a,
                port2=port_b,
            )


def _startup_wait_seconds(value):
    """Parse the discovery wait with a clear error for invalid values."""
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("SDN_STP_STARTUP_WAIT must be a non-negative number of seconds") from exc
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("SDN_STP_STARTUP_WAIT must be a non-negative number of seconds")
    return seconds


def main():
    try:
        startup_wait = _startup_wait_seconds(
            os.environ.get("SDN_STP_STARTUP_WAIT", "30")
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    capacity = capacity_bps()
    os.environ["SDN_QOS_LINK_BPS"] = str(capacity)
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
    qos_script = Path(__file__).resolve().parents[1] / "scripts" / "configure_ovs_qos.py"

    def cleanup_managed_qos(sweep=False):
        command = [sys.executable, str(qos_script), "--cleanup"]
        if sweep:
            command.append("--sweep")
        command.extend(("--ports", *data_ports))
        try:
            result = subprocess.run(command)
        except OSError as exc:
            print("WARNING: could not run OVS QoS cleanup: %s" % exc)
            return
        if result.returncode:
            print(
                "WARNING: OVS QoS cleanup was incomplete; only rows marked "
                "managed-by=ddmn-phase7 were targeted."
            )

    try:
        configured = disable_ovs_stp(
            [switch.name for switch in net.switches], subprocess.run
        )
        print("Explicitly disabled OVS STP; controller-managed broadcast tree is required on: %s" % ", ".join(configured))
        # Allow controller link discovery and port-state inventory to settle
        # before any host traffic is generated at the CLI.
        time.sleep(startup_wait)
        wait_ready(float(os.environ.get("SDN_DISCOVERY_TIMEOUT", "90")))
        print("Six-switch disaster topology running: S1-S6, H1/H2, R1/R2, P1/P2, Srv1/Srv2.")
        if os.environ.get("SDN_QOS_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off"):
            result = subprocess.run([sys.executable, str(qos_script), "--ports", *data_ports])
            if result.returncode:
                raise RuntimeError("OVS QoS setup failed; refusing to start an invalid experiment")
        else:
            print("OVS QoS setup disabled by SDN_QOS_ENABLED; removing prior managed rows.")
            cleanup_managed_qos()
            apply_baseline_cap(data_ports, capacity)
        print("At the Mininet prompt, use: nodes; net; dump; pingall")
        CLI(net)
    finally:
        # Clean up while the bridges/ports still exist. The sweep also removes
        # owned rows left on ports from interrupted or renamed runs. Ownership
        # markers keep unrelated QoS configuration untouched.
        cleanup_managed_qos(sweep=True)
        net.stop()


if __name__ == "__main__":
    main()
