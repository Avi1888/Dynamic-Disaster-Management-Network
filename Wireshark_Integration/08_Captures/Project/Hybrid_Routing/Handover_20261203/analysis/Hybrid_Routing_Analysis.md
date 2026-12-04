# Hybrid Routing Analysis

## Source and integrity

- Main source: `../pcaps/hybrid_routing.pcap`; capture interface `s1-eth1` per handover metadata.
- SHA-256: `452bcb51201789b989caf356d94227e1f484db3d73ba75afbbc8083bc8b58dd0`
- Size: 308,076,946 bytes; TShark frames / CSV rows: 201,633.
- First/last packet: 2026-12-03 18:23:48.915340 UTC – 18:24:34.910158 UTC; timestamp span 45.994818 s (metadata capture run: 48.438 s).
- Hash and size match the handover manifest.

## Packet analysis

- Protocols: UDP 201,624; ICMP 3; ARP 5; CLASSIC-STUN 1. IP traffic is 10.0.0.1 ↔ 10.0.0.4; the main stream is UDP from H1 to H2. UDP filter `udp && ip.addr == 10.0.0.1 && ip.addr == 10.0.0.4` matched 201,625 frames. CSV: `hybrid_routing_packets.csv`.
- The visible ICMP sample has request sequence 1 and its reply (TShark response time 9.412 ms), then request sequence 2 without a matching reply in this file. This single unmatched request is not enough to establish packet loss; the capture point and flow coverage limit the conclusion.
- The main PCAP is on the H1 access link and does not identify the path through the switch fabric. No TCP retransmission events were flagged in its exported fields.

## Hybrid behavior and available correlation

The handover [`orchestrator_results.json`](../../../Handover_20261203_shared/supporting/orchestrator_results.json) labels the run `mode=hybrid`, but its `phases_summary` is empty and its scenario status is `PARTIAL`. It also references an alternate-link capture on `s1-eth5` with 363 packets and example H1↔H2 traffic. That alternate-link PCAP was not included in the supplied ZIP, so it could not be independently inspected or exported here. The included main capture alone only proves H1↔H2 traffic at the access link.

Accordingly, the evidence supports that the run was launched in hybrid mode and that a metadata record reports some traffic on an alternate link; it does not establish which policy/condition selected that path, the phase transition, or the complete hybrid routing behavior. No specific hybrid route condition is claimed.

## Evidence gaps

Obtain the referenced `s6_hybrid_s1_eth5_alt.pcap` and controller decision/phase logs with timestamps if the project needs a packet-verified hybrid behavior claim. GUI screenshots remain manual checklist items.
