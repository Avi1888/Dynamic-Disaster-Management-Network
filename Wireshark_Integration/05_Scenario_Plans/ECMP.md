# Scenario Plan: ECMP Flow Diversity

## Current status

The supplied handover includes an ECMP main PCAP, two S2 egress branch PCAPs, and per-flow OVS/controller evidence. See [ECMP Analysis](../08_Captures/Project/ECMP/Handover_20261203/analysis/ECMP_Analysis.md). Both branches carried distinct H2→Srv2 test flows. The main `any` capture's retransmission markings are not a loss count.

## Capture plan

1. Coordinate with Member 2 and confirm the target checkout contains the current implementation, the controller is running in `ecmp` mode, and the topology has active equal-cost paths.
2. Record `nodes`, `net`, and `links`; confirm runtime interface names and the exact live route/capture point. Useful candidate locations are the H2-facing S2 port and the S2 egresses toward S4 and S5, but inspect actual names and port mapping before capture.
3. Start a broad tcpdump capture on the agreed verified interface before Member 2 generates the two or more distinct H2→Srv2 UDP flow tuples.
4. Stop capture safely. Save controller path-selection logs, per-hop OVS flow dumps, packet-generation details, and timestamps alongside the PCAP.
5. Apply `ip.src == 10.0.0.4 && ip.dst == 10.0.0.8 && udp` to the PCAP. Export frame number, timestamp, IP addresses, UDP ports, frame length, and DSCP if present.

## Interpretation limits

A host-side capture can show the packets and flow tuples but does not prove which equal-cost path carried each flow. For path diversity, correlate the same tuples with Member 2's route-selection log and the matching output ports/flows on S2 and downstream switches. Do not treat the unit test as live packet evidence.

## Screenshot evidence

The main ECMP traffic screenshot is supplied. Per Member 1's latest direction, separate branch screenshots are omitted. Branch path evidence remains in the two S2 egress PCAPs/CSVs and the correlated per-flow OVS/controller results; the main `any` screenshot is not used as path proof.
