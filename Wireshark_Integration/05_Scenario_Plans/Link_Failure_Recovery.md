# Scenario Plan: Link Failure and Recovery

> Disruptive test: the documented probe temporarily takes S1-S2 down and restores it. Coordinate a test window with Member 2; do not execute independently.

## Preparation now

- REQUIRED — CAN START NOW: prepare separate before/during/after notes and timestamp fields.
- WAIT FOR MEMBER 2: confirm test window, intended link, active topology, and recovery procedure.

## Capture plan

1. Before failure, record time, topology status, baseline connectivity, and a capture on a verified interface.
2. Member 2 performs the approved S1-S2 failure action. Record the exact time and continue capture.
3. During failure, record target-flow packets, pairwise pings, controller link/route events, and relevant OVS flows.
4. Member 2 restores the link. Record the restoration time and continue capture through convergence.
5. After recovery, record pairwise pings and topology status; verify final link state and inspect flows.
6. Stop captures and preserve raw controller/ping/OVS evidence with the PCAP.

The repository includes an API-based pairwise recovery probe that temporarily disables/restores S1-S2. Use only with Member 2's coordination and after reviewing the current handoff.

## Interpretation

Correlate PCAP timestamps with link-down/up timestamps, pings, and controller events. A capture may miss packets that reroute. Captures alone cannot prove end-to-end loss or successful failover. Member 2's latest Dec. 2 probe reported zero loss for 56 directed host pairs after convergence; the Dec. 3 handover supplies a separate continuous-ping test that recorded 4 losses out of 177 packets (2.26%). The analyzed PCAP places those losses at ICMP sequences 109–112 shortly after the link-restore request. It does not localize the drop to a particular switch/link; see [Failover Analysis](../08_Captures/Project/Link_Failure_Recovery/Handover_20261203/analysis/Failover_Analysis.md).

## Status

Member 1 analyzed the handover failover PCAP and copied the three supplied screenshots covering sequence 109, sequence 113, and requests 109–112. The packet evidence shows successful replies after the initial down request, four unanswered requests during restoration/reconvergence, and replies resuming at sequence 113. No new failure test was run by Member 1. Do not infer a precise network drop location from this endpoint-adjacent capture.
