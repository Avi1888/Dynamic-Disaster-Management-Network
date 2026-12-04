# Normal Traffic Analysis

## Source and integrity

- Source: `../pcaps/normal_traffic.pcap` (handover copy; source ZIP preserved).
- SHA-256: `1291e6c7ae19779b2fac497f80f310024b307b7f64231acd231c5199d09d9e8b`
- Size: 2,304 bytes; TShark frames: 20; CSV data rows: 20.
- First/last packet: 2026-12-03 18:21:45.445279 UTC – 18:21:50.053844 UTC; packet timestamp span: 4.608565 s. The handover capture metadata reports a 6.121 s capture run; these are different measures.
- SHA-256 and size match [`handover_manifest.json`](../../../Handover_20261203_shared/handover_manifest.json).

## Packet analysis

- Protocols: ICMP 20 (10 echo requests, 10 replies). Endpoints: 10.0.0.4 ↔ 10.0.0.8, ten frames in each direction.
- Filter run with TShark: `icmp && ip.addr == 10.0.0.4 && ip.addr == 10.0.0.8` — 20 matches.
- ICMP response times in the capture: 0.032–0.110 ms; mean 0.0504 ms. Every request sequence 1–10 has a reply in this capture. No packet loss is indicated by this finite ping sample.
- DSCP: all 20 IP packets are 0 (best effort), as expected for this baseline.
- Capture point is S2's H2 access link (`s2-eth1` per metadata); it confirms host-pair traffic, not the internal switch path.

## Export

- TShark field export: `normal_traffic_packets.csv` (all 20 frames; includes timestamp, IP endpoints, protocol, ports, TCP analysis fields, DSCP, ICMP sequence and response time).
- Filter command used: `tshark -r ../pcaps/normal_traffic.pcap -Y "icmp && ip.addr == 10.0.0.4 && ip.addr == 10.0.0.8" ...`

## Evidence limits

This is a small successful baseline sample. It does not establish performance under load or the route taken inside the topology. No loss is claimed beyond the observed request/reply set.
