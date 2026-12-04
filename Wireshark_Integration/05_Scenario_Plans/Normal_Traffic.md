# Scenario Plan: Normal Traffic

## Preparation now

- REQUIRED — CAN START NOW: prepare the observation row and Normal evidence location.
- RECOMMENDED — CAN START NOW: review H1/H2 addresses and L1 port mapping in the handoff.

## Repository-provided example commands

These are for the project's WSL/Mininet session. Execute only after Member 2 confirms the topology is ready.

At Mininet:

    h2 iperf -s -p 5201 &
    h1 iperf -c 10.0.0.4 -p 5201 -t 30

## Capture and inspect

1. Confirm hosts/links with nodes, net, and links.
2. Select a runtime-verified interface on the current H1↔H2 route. L1 is S1/4↔S2/2; verify path and interface.
3. Start tcpdump as described in the capture guide.
4. Generate agreed iperf2 traffic and stop capture.
5. Inspect ip, tcp, udp, ip.addr == 10.0.0.1, and ip.addr == 10.0.0.4 as applicable.
6. Record protocol, endpoints, ports, times/count, capture point, and relevant flow dump.

Save a filtered packet-list screenshot and a packet-details screenshot. Record the command and limits. This is project evidence only if captured on the actual Mininet project topology.

## Status

The supplied `normal_traffic.pcap` is analyzed in [Normal Traffic Analysis](../08_Captures/Project/Normal_Traffic/Handover_20261203/analysis/Normal_Traffic_Analysis.md). It contains 10 H2↔Srv2 ICMP request/reply pairs. This brief baseline does not prove the internal path or loaded performance. Manual screenshot status is recorded in the [checklist](../07_Screenshots/Screenshot_Checklist.md).
