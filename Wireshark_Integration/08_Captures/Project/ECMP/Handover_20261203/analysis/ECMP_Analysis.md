# ECMP Routing Analysis

## Source and integrity

- Main source: `../pcaps/ecmp.pcap`; capture interface `any` (Linux cooked capture).
- SHA-256: `36169e6fd1779dc5b873f2e4d983b0b0ecfb8afdb24c578d85228d46dfec2a8a`
- Size: 11,367,460 bytes; TShark frames / main CSV rows: 86,966.
- First/last packet: 2026-12-03 18:22:57.038369 UTC – 18:23:11.328766 UTC; timestamp span 14.290397 s (metadata capture run: 17.819 s).
- SHA-256 and size match the handover manifest.

## Packet analysis and filters

- Protocols: TCP 52,811; UDP 34,155. Endpoints: 10.0.0.4 → 10.0.0.8 (52,259 frames) and reverse (34,707). Test ports are TCP/UDP 5300–5309.
- TShark filter: `(tcp.port >= 5300 && tcp.port <= 5309) || (udp.port >= 5300 && udp.port <= 5309)` — 86,966 matches.
- Main field export: `ecmp_packets.csv`. TShark marks 29,314 TCP retransmission events, 14,590 fast retransmissions, and 14,692 duplicate ACK events. Because the main capture is on `any` and the same traffic can be observed on multiple virtual interfaces, these analysis-event totals are not a defensible end-to-end loss count. No exact loss claim is made from them.

## Path diversity evidence

The two S2 branch captures ([eth3 capture](../supporting/branch_pcaps/s3_ecmp_s2_eth3_L3.pcap), [eth4 capture](../supporting/branch_pcaps/s3_ecmp_s2_eth4_L5.pcap)) are included and were exported with TShark:

- `ecmp_s2_eth3_packets.csv`: 7,019 frames (TCP 4,268; UDP 2,751). It carries five forward TCP flows (source ports 43000, 43002, 43005, 43007, 43008) and five forward UDP flows (source ports 44000, 44003, 44004, 44006, 44007).
- `ecmp_s2_eth4_packets.csv`: 7,042 frames (TCP 4,266; UDP 2,776). It carries the complementary five forward TCP flows (43001, 43003, 43004, 43006, 43009) and five forward UDP flows (44001, 44002, 44005, 44008, 44009). One additional packet for TCP source port 43000 appears on eth4; it does not change the bulk per-flow split.

This is direct branch-capture evidence that the test traffic used both S2 egress branches. [`ecmp_results.json`](../../../Handover_20261203_shared/supporting/ecmp_results.json) independently records 20 successful five-tuples, increased per-hop OVS counters, and 10 flows on each path overall (five TCP and five UDP flows on each): `s2-s4-s6` and `s2-s5-s6`. Its sampled S2 outputs are port 3 and port 4 respectively. The evidence therefore demonstrates live per-flow path diversity; it does not claim packet-level striping of each single flow.

## Evidence limits

The capture's `any` interface is useful for the overall traffic set but can duplicate observations. The branch PCAPs and per-flow controller/OVS evidence are the path proof. TCP analysis flags indicate retransmission behavior but do not quantify true loss in this multi-interface capture. GUI screenshots remain manual checklist items.
