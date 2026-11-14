"""One OVS switch with hospital, rescue, and public Mininet hosts."""

from mininet.cli import CLI
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo


class DisasterTopology(Topo):
    def build(self):
        # Explicit ports keep the controller's host-to-port map easy to follow.
        switch = self.addSwitch(
            "s1", protocols="OpenFlow13", failMode="secure"
        )
        hospital = self.addHost("hospital", ip="10.0.0.1/24")
        rescue = self.addHost("rescue", ip="10.0.0.2/24")
        public = self.addHost("public", ip="10.0.0.3/24")
        self.addLink(hospital, switch, port2=1)
        self.addLink(rescue, switch, port2=2)
        self.addLink(public, switch, port2=3)


def main():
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
    print("Topology running: hospital=.1, rescue=.2, public=.3; switch=s1")
    print("At the Mininet prompt, try: pingall")
    try:
        CLI(net)
    finally:
        net.stop()


if __name__ == "__main__":
    main()
