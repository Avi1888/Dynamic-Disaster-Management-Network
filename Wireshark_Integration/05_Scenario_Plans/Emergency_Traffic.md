# Scenario Plan: Emergency Traffic

## Expected flow

Emergency is R1 10.0.0.2 → H1 10.0.0.1, UDP destination port 5001. The controller configures DSCP 46 and queue 1 for this class when the actions/configuration are available. Both hosts attach to S1, so this flow is local to S1 rather than crossing the fabric.

## Preparation now

- REQUIRED — CAN START NOW: prepare endpoint and UDP destination-port filters.
- RECOMMENDED — CAN START NOW: prepare paired OFF/ON observation rows; do not invent results.
- HANDOVER AVAILABLE: capture metadata identifies S1's R1-facing access link; see the scenario analysis and supporting flow/queue evidence before using those interface labels.

## Repository-provided example procedure

With Member 2's live Mininet session and coordination:

1. Start capture on a verified S1 or host endpoint that sees the flow. S1/2 is R1-facing and S1/1 is H1-facing; verify live interface names.
2. In another terminal, inspect/activate mode:

       python3 scripts/set_emergency_mode.py status
       python3 scripts/set_emergency_mode.py on

3. At Mininet, start H1's UDP listener and send the documented flow:

       h1 iperf -s -u -p 5001 &
       r1 iperf -c 10.0.0.1 -u -p 5001 -t 8 -b 2M

4. Stop capture and record timestamps/output.
5. Inspect ip.src == 10.0.0.2 && ip.dst == 10.0.0.1 && udp.dstport == 5001 and DSCP 46 if visible.
6. Turn mode off with python3 scripts/set_emergency_mode.py off and record the response.

## Corroborating evidence

Request controller logs, emergency ON/OFF response, S1 flow dump showing priority 300, and queue configuration/counter evidence. Packet markings alone do not prove that a flow rule or queue was installed.

## Status

The supplied [`emergency_traffic.pcap`](../08_Captures/Project/Emergency_Traffic/Handover_20261203/pcaps/emergency_traffic.pcap) and [analysis](../08_Captures/Project/Emergency_Traffic/Handover_20261203/analysis/Emergency_Traffic_Analysis.md) show 4,460 packets on the R1→H1 UDP/5001 flow, all DSCP 46. Supporting S1 flow and queue snapshots show queue 1 counter growth with zero errors. DSCP marking alone is not queue enforcement evidence; the controller/OVS evidence is reported separately.
