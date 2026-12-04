# Project Capture Evidence Status

**Updated: 2026-12-04.** Member 2 supplied a handover ZIP containing eight scenario PCAPs (normal, emergency, ECMP, congestion, hybrid, QoS enabled, QoS disabled, and failover), metadata, manifests, and supporting probe results. The Member 2 Git branch itself has no tracked PCAP files. This Member 1 branch contains preserved handover copies, TShark CSV exports and scenario analyses.

## Failover handover analyzed

- PCAP: [`link_failure_recovery.pcap`](Link_Failure_Recovery/Handover_20261203/pcaps/link_failure_recovery.pcap).
- Analysis: [`Failover_Analysis.md`](Link_Failure_Recovery/Handover_20261203/analysis/Failover_Analysis.md).
- TShark exports: full 340-frame CSV and the four-request loss-window CSV in the analysis folder.
- The SHA-256 was checked against the manifest. TShark identified unanswered ICMP sequences 109–112 at the restoration/reconvergence transition; see the analysis for exact timestamps, limits, and evidence-count discrepancies.
- Supporting data includes the failover JSON, continuous ping log, a branch capture, and Member 2's topology PNG/SVG. The supporting branch capture's interface scope is not sufficiently documented to attribute a path.

## Analysis status and limitations

- All eight project PCAPs match their manifest SHA-256 hashes and sizes. Main packet-field CSV row counts match TShark frame counts; ECMP and congestion branch CSVs match their individual PCAP counts. The failover packet table has 340 rows; its four-row loss-window CSV is a filtered extract.
- Individual analyses and the consolidated [Member 1 Results Summary](Member1_Results_Summary.md) are included. Hybrid routing's alternate-link PCAP and phase summary are missing, so the selected behavior/trigger is not verified. QoS enabled/disabled loss comparison is not controlled. ECMP retransmission fields from the `any` capture are not an end-to-end loss count.
- Ten user-supplied screenshots are included in `../../07_Screenshots/Project/`; the two additional S2 branch-specific ECMP screenshots were omitted per user direction. See the [screenshot plan](../../07_Screenshots/Project_Screenshot_Guide.md).

This Windows computer has TShark 4.6.9 but no WSL installation, so new live captures cannot be made here. That does not prevent offline analysis of PCAPs supplied in the handover. Do not treat controller JSON, logs, flow dumps, or the practice PCAP as substitutes for project packet captures.

The project topology diagram supplied with this handover is [`topology.png`](Handover_20261203_shared/supporting/topology.png) and [`topology.svg`](Handover_20261203_shared/supporting/topology.svg).
