# QoS Enabled Capture Analysis

See [QoS_Comparison_Analysis.md](QoS_Comparison_Analysis.md) for the complete comparison, supporting controller/queue evidence, field counts, and limitations.

- PCAP: `../pcaps/qos_enabled.pcap`; SHA-256 `8b2f0f01cf3ab68697280ec29af1e8233787866c62b0024a47b526e02329fe2f`; 326,437,360 bytes.
- TShark frames and `qos_enabled_packets.csv` rows: 213,637. Packet timestamp range: 2026-12-03 18:22:26.410140–18:22:46.423832 UTC (20.013692 s).
- Capture scope: S1 access link to H1 (10.0.0.1), UDP classes: emergency .2:5001 (71,333 packets, DSCP 46), public .3:5203 (71,224, DSCP 0), rescue .5:5204 (71,080, DSCP 34).
- Applied TShark filter `udp && ip.dst == 10.0.0.1 && (udp.dstport == 5001 || udp.dstport == 5204 || udp.dstport == 5203)`: 213,637 matches. DSCP filters return 71,333 (46), 71,080 (34), 71,224 (0).
- The PCAP demonstrates markings, not queue enforcement. Separate enabled validation in `supporting/qos_results.json` records `set_queue` actions, increasing queue counters with zero queue errors, class throughput, and receiver-side loss. That later validation run is not the same capture session as this PCAP.
- No matched enabled/disabled loss comparison can be made from this capture alone; see the comparison note for detailed limits.
