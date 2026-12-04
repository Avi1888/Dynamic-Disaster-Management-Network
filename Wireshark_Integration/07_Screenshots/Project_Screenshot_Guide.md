# Member 1 Project Screenshot Audit and Manual Plan

Ten genuine Wireshark screenshots supplied by Member 1 are copied unedited into the scenario folders below. Codex did not open Wireshark or create/alter screenshots. Per Member 1's latest direction, screenshots 11 and 12 (the separate ECMP branch views) are omitted; the branch PCAPs, CSVs, and per-flow switch/controller evidence remain part of the analysis. The screenshots already supplied are packet views, not substitutes for supporting logs/counters or documented evidence limits.

| # | Filename (under `07_Screenshots/Project/<Scenario>/`) | Status and PCAP | Recommended filter and frame | Evidence scope / manual action |
|---:|---|---|---|---|
| 01 | `Normal_Traffic/01_Normal_Traffic_ICMP_Communication.png` | Included; `normal_traffic.pcap` | `icmp && ip.addr == 10.0.0.4 && ip.addr == 10.0.0.8`; frame 1 (Echo Request, sequence 1) or frame 2 (reply). | Shows the H2↔Srv2 baseline exchange. |
| 02 | `Emergency_Traffic/02_Emergency_Traffic_DSCP_Marking.png` | Included; `emergency_traffic.pcap` | `udp && ip.src == 10.0.0.2 && ip.dst == 10.0.0.1 && udp.dstport == 5001 && ip.dsfield.dscp == 46`; frame 1. | Verified image shows the real emergency flow and DSCP EF (46). DSCP marking alone is not queue enforcement. |
| 03 | `ECMP/03_ECMP_Multiple_Path_Evidence.png` | Included; main `ecmp.pcap` on `any` | `(tcp.port >= 5300 && tcp.port <= 5309) || (udp.port >= 5300 && udp.port <= 5309)`; frame 1. | Shows ECMP test traffic, but this multi-interface view does not establish which branch carried a flow. Screenshots 11 and 12 are required for branch evidence. |
| 04 | `Congestion/04_Congestion_Rerouting_Probe_Evidence.png` | Included; main `congestion_rerouting.pcap` | `udp && ip.src == 10.0.0.4 && ip.dst == 10.0.0.8`; frame 5. | Shows route-probe traffic only; it does not show the high-rate load stream or same-flow migration. |
| 05 | `Hybrid_Routing/05_Hybrid_Routing_H1_H2_Traffic.png` | Included; `hybrid_routing.pcap` | The supplied image uses `icmp`; frame 1 is H1→H2 Echo Request. For UDP data, use `udp && ip.src == 10.0.0.1 && ip.dst == 10.0.0.4`; frame 9. | Shows endpoint traffic at the access link only. Hybrid path selection and trigger remain unverified; alternate-link PCAP and phase summary are missing. |
| 06 | `QoS/06_QoS_Enabled_DSCP.png` | Included; `qos_enabled.pcap` | `ip.dsfield.dscp == 46`; frame 1. | Shows the enabled capture's emergency DSCP EF (46). Queue enforcement requires separate flow/counter evidence. |
| 07 | `QoS/07_QoS_Disabled_DSCP_Comparison.png` | Included; `qos_disabled.pcap` | `udp.dstport == 5001 && ip.dsfield.dscp == 0`; frame 1. | Shows disabled capture CS0/DSCP 0 for the emergency-class flow; it is not a controlled loss comparison. |
| 08 | `Link_Failure_Recovery/08_Link_Failure_Unanswered_Request_Seq109.png` | Included; `link_failure_recovery.pcap` | `icmp.type == 8 && icmp.seq == 109`; frame 217. | Shows unanswered request 109 around restoration/reconvergence, not the initial link-down event. |
| 09 | `Link_Failure_Recovery/09_Link_Recovery_First_Successful_Reply.png` | Included; same failover PCAP | Recommended filter: `icmp && ip.addr == 10.0.0.1 && ip.addr == 10.0.0.4`; frame 222 (reply sequence 113). | Supplied image has frame 222 selected but no display filter in the bar. Retake with the recommended filter only if the filter bar is required. |
| 10 | `Link_Failure_Recovery/10_Link_Failure_Four_Unanswered_Requests.png` | Included; same failover PCAP | `icmp.type == 8 && icmp.seq >= 109 && icmp.seq <= 112`; frames 217–220. | Shows all four unanswered requests; it does not claim zero loss or localize the loss in the fabric. |
| 11 | `ECMP/11_ECMP_S2_Egress_Branch_eth3.png` | **Omitted per user direction (optional)**; if later wanted, use `08_Captures/Project/ECMP/Handover_20261203/supporting/branch_pcaps/s3_ecmp_s2_eth3_L3.pcap` | `tcp.srcport == 43000 && tcp.dstport == 5300`; frame 1. | Would show tuple 43000→5300 on the S2 eth3 branch. |
| 12 | `ECMP/12_ECMP_S2_Egress_Branch_eth4.png` | **Omitted per user direction (optional)**; if later wanted, use `08_Captures/Project/ECMP/Handover_20261203/supporting/branch_pcaps/s3_ecmp_s2_eth4_L5.pcap` | `tcp.srcport == 43001 && tcp.dstport == 5301`; frame 2. | Would show tuple 43001→5301 on the S2 eth4 branch. |

## Optional ECMP branch screenshots

1. If desired, open the named branch PCAP using **File → Open** in Wireshark.
2. Enter the exact display filter above and press Enter.
3. Select the stated frame. Keep the packet list, IPv4/TCP details, and PCAP filename visible.
4. Save the unaltered Wireshark view to the exact `Project/ECMP/` filename above.
5. Verify that each image came from its specified branch PCAP; the main `ecmp.pcap` screenshot does not show these interfaces.

The ECMP controller/OVS and branch-capture analysis is documented in `08_Captures/Project/ECMP/Handover_20261203/analysis/ECMP_Analysis.md`. The main `any` capture contains many retransmission markings, which are not an end-to-end loss count. Keep all evidence limitations in captions/report text.
