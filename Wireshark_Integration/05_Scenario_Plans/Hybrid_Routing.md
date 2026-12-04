# Scenario Plan: Hybrid Routing

## Preparation now

- REQUIRED — CAN START NOW: prepare fields for controller utilization, selected mode, capture point, and flow path.
- EVIDENCE GAP: the handover says hybrid mode ran, but its phase summary is empty and the referenced alternate-link PCAP is not included. Do not claim the behavior or trigger is verified.

## Capture plan

1. Record controller status before generating traffic.
2. Capture a known flow at an endpoint and, if its path is known, on the relevant fabric link.
3. During controlled load phases, record capture times and traffic commands.
4. Save controller /topology/status snapshots and route-selection logs for each phase.
5. Compare packets on verified interfaces with OVS per-hop flow entries.

The supplied [hybrid PCAP analysis](../08_Captures/Project/Hybrid_Routing/Handover_20261203/analysis/Hybrid_Routing_Analysis.md) covers the H1 access-link capture. Handover metadata references 363 packets on an S1 alternate link, but that PCAP is missing from the ZIP; the recorded phase summary is empty. The alternate-path observation and controller trigger cannot be independently verified from the delivered artifacts.

## Interpretation limit

A capture can show where packets traveled. It cannot identify whether Dijkstra, ECMP, or congestion routing selected the path. Attribute a transition only when controller status/logs and OVS flows support it.

## Status

Member 1 analyzed the supplied H1↔H2 access-link PCAP. Hybrid path selection, threshold behavior, and trigger remain unverified until the alternate-link PCAP and timestamped phase/controller logs are supplied.
