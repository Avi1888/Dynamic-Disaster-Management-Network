# Project Wireshark Display Filters

These are display filters: they hide nonmatching packets from the current Wireshark view without removing them from the saved capture. They are not tcpdump capture filters. Capture filters decide what is written to a file and use different syntax. For this project, capture broadly where storage allows, then filter in Wireshark.

| Display filter | What it shows / when to use it | Inspect |
|---|---|---|
| ip | IPv4 packets; broad project view. | Source/destination IP, protocol, DSCP. |
| icmp | ICMP, including project ping checks. | Echo request/reply timing, endpoints, sequence. |
| tcp | TCP packets. | Endpoints, ports, flags, sequence/ACK behavior. |
| udp | UDP packets. UDP alone does not identify emergency traffic. | Endpoints and source/destination ports. |
| ip.addr == 10.0.0.1 | IPv4 packets involving H1. | Other endpoint, protocol, ports, DSCP. |
| ip.addr == 10.0.0.2 | IPv4 packets involving R1. | Other endpoint, protocol, ports, DSCP. |
| udp.dstport == 5001 | UDP packets to destination port 5001. | Confirm source R1 and destination H1 before calling it the configured emergency flow. |
| ip.dsfield.dscp == 46 | IPv4 packets marked DSCP 46. | Endpoints and protocol; verify scenario/controller state. |
| ip.dsfield.dscp == 34 | IPv4 packets marked DSCP 34. | Confirm rescue endpoints; inspect queue/flow evidence separately. |
| ip.dsfield.dscp == 0 | IPv4 packets marked DSCP 0. | Endpoints and scenario. Zero alone does not mean public. |
| vlan | VLAN-tagged packets, if any are visible. | VLAN ID and capture point. Tagging was not established in the inspected topology, so this is conditional. |
| tcp.analysis.retransmission | TCP retransmissions detected by Wireshark. | Flow, timestamps, sequence numbers, related ACKs. A retransmission alone does not prove congestion. |
| tcp.analysis.duplicate_ack | Duplicate ACKs detected by Wireshark. | Flow and surrounding packets; correlate with logs and measurements. |

## Combining filters

Use && for AND and || for OR. Parentheses clarify intent.

Emergency-flow candidate:

    ip.src == 10.0.0.2 && ip.dst == 10.0.0.1 && udp.dstport == 5001

Packets involving either responder endpoint:

    ip.addr == 10.0.0.2 || ip.addr == 10.0.0.5

Emergency DSCP packets to H1:

    ip.dst == 10.0.0.1 && ip.dsfield.dscp == 46

A display filter is an inspection aid, not proof that a controller rule or OVS queue was installed.

## Capture-filter distinction

Display filter example: udp.dstport == 5001.

Similar tcpdump capture filter: udp dst port 5001.

Capture filters are set when starting tcpdump; display filters are entered in Wireshark's filter bar. Prefer an unfiltered capture for initial experiments so unexpected packets remain available.
