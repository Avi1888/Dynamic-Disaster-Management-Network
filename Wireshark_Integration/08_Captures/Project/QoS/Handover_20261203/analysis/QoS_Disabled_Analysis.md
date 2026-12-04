# QoS Disabled Capture Analysis

See [QoS_Comparison_Analysis.md](QoS_Comparison_Analysis.md) for the complete comparison, supporting controller evidence, field counts, and limitations.

- PCAP: `../pcaps/qos_disabled.pcap`; SHA-256 `ec17b21723b91885f685e4f22f8d13b6439e01b04514f7883e6b6260c396bfc7`; 252,523,416 bytes.
- TShark frames and `qos_disabled_packets.csv` rows: 165,264. Packet timestamp range: 2026-12-03 18:24:56.973878–18:25:17.011000 UTC (20.037122 s).
- Capture scope: S1 access link to H1 (10.0.0.1), UDP classes: emergency .2:5001 (52,830 packets), public .3:5203 (52,721), rescue .5:5204 (59,713). All 165,264 captured packets have DSCP 0.
- Applied TShark filter `udp && ip.dst == 10.0.0.1 && (udp.dstport == 5001 || udp.dstport == 5204 || udp.dstport == 5203)`: 165,264 matches. `ip.dsfield.dscp == 0` matches 165,264.
- Orchestrator metadata documents `qos_enabled=false`, no `set_queue`/DSCP actions in S1, and receiver rates of 31.0 Mbit/s emergency, 31.0 public, and 35.1 rescue. This supports the disabled configuration state.
- This sender-side PCAP does not establish receiver loss or queue service. Its packet counts and rates must not be compared as a controlled QoS performance test against the separate enabled capture/run. See the comparison note for limits.
