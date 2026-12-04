# Emergency Traffic Analysis

## Source and integrity

- Source: `../pcaps/emergency_traffic.pcap`; original handover ZIP preserved.
- SHA-256: `e757fca34c09361c9699117b6edf8ad27a892909a6cf3c0b529fcfe9ae1cb95c`
- Size: 6,814,904 bytes; TShark frames: 4,460; CSV data rows: 4,460.
- First/last packet: 2026-12-03 18:59:44.857957 UTC – 18:59:49.859287 UTC; packet timestamp span: 5.001330 s. Metadata describes a 7.319 s capture run.
- SHA-256 and size match the [handover manifest](../../../Handover_20261203_shared/handover_manifest.json).

## Packet analysis

- Protocols: UDP 4,460. One flow: 10.0.0.2:52834 → 10.0.0.1:5001. All packets have DSCP 46 (EF).
- TShark filter: `udp && ip.src == 10.0.0.2 && ip.dst == 10.0.0.1 && udp.dstport == 5001` — 4,460 matches. The separate TShark display filter `ip.dsfield.dscp == 46` also matches all 4,460 packets.
- CSV: `emergency_traffic_packets.csv`. The capture is a one-way UDP stream; this PCAP alone does not carry a receiver-side sequence/loss measurement.

## Controller and queue correlation

[`emergency_s1_flows.txt`](../../../Handover_20261203_shared/supporting/emergency_s1_flows.txt) records an S1 flow matching UDP source 10.0.0.2, destination 10.0.0.1, destination port 5001, with `set_field:46->ip_dscp,set_queue:1` and 4,460 packets. The accompanying [`emergency_queue_before.txt`](../../../Handover_20261203_shared/supporting/emergency_queue_before.txt) and [`emergency_queue_after.txt`](../../../Handover_20261203_shared/supporting/emergency_queue_after.txt) show queue 1 increasing from 0 to 4,460 packets / 6,743,520 bytes, with zero queue errors. This supports that this scenario's matching flow was assigned to queue 1 and that queue counters advanced; the DSCP marking by itself would not prove queue enforcement.

## Evidence limits

No loss or delay estimate is derived from the sender-side UDP PCAP. The flow and queue snapshots support the configured/observed switch action and counter change. GUI screenshots remain manual checklist items.
