# Screenshot Checklist

Save genuine screenshots under the matching folder in 07_Screenshots/. Keep practice screenshots separate from project scenarios. Add a note with date, scenario, filter, and capture filename. Never create/edit a screenshot to imply an unobserved result.

The handover project PCAPs have been analyzed with TShark and packet-field CSVs verified. Ten genuine project screenshot PNGs supplied by Member 1 are included unedited; Codex created none. Per the latest direction, the two additional ECMP branch screenshots are omitted; path evidence is provided by the branch PCAPs/CSVs and per-flow OVS/controller evidence. Follow [Practice Screenshot Guide](Practice_Screenshot_Guide.md) for manual sample screenshots and [Project Screenshot Guide](Project_Screenshot_Guide.md) for the screenshot inventory and optional branch selections. The consolidated analysis is in [Member 1 Results Summary](../08_Captures/Project/Member1_Results_Summary.md).

| Screenshot | Status | What to show |
|---|---|---|
| Wireshark installed/version | MANUAL GUI STEP | Optional: open Help → About Wireshark and save `07_Screenshots/Basic_Practice/00_wireshark_version.png`. |
| Open a sample PCAP | TSHARK VERIFIED; SCREENSHOT MANUAL | TShark parsed 3 frames; GUI screenshot not captured. |
| ICMP filter | TSHARK VERIFIED; SCREENSHOT MANUAL | `icmp` matched frames 2–3; use the practice screenshot guide. |
| TCP filter | TSHARK VERIFIED; SCREENSHOT MANUAL | `tcp` matched 0 frames. |
| UDP filter | TSHARK VERIFIED; SCREENSHOT MANUAL | `udp` matched 0 frames. |
| Inspect practice packet details | TSHARK VERIFIED; SCREENSHOT MANUAL | TShark decoded IPv4 fragmentation and ICMP request/reply; GUI screenshot pending. |
| Practice CSV contents | TSHARK VERIFIED; SCREENSHOT MANUAL | CSV has 3 packet rows and 12 columns; screenshot pending. |
| Normal project traffic | ANALYSIS VERIFIED; SCREENSHOT INCLUDED | `Project/Normal_Traffic/01_Normal_Traffic_ICMP_Communication.png`; 20-frame H2↔Srv2 ICMP capture, 10/10 replies. See `../08_Captures/Project/Normal_Traffic/Handover_20261203/analysis/Normal_Traffic_Analysis.md`. |
| Emergency UDP/5001 | ANALYSIS + QUEUE EVIDENCE VERIFIED; SCREENSHOT INCLUDED | `Project/Emergency_Traffic/02_Emergency_Traffic_DSCP_Marking.png` shows the actual emergency PCAP and DSCP 46. S1 flow/queue counters correlate; DSCP alone is not enforcement proof. |
| ECMP test/path traffic | ANALYSIS VERIFIED; SCREENSHOT 03 INCLUDED; 11–12 OMITTED | Image 03 is from main `ecmp.pcap` (`any`) and shows traffic, not path proof. Branch path evidence is in the branch PCAPs/CSVs and per-flow OVS/controller results. Separate branch screenshots were omitted per user direction. See `../08_Captures/Project/ECMP/Handover_20261203/analysis/ECMP_Analysis.md`. |
| Congestion reroute | ANALYSIS VERIFIED; SCREENSHOT INCLUDED | `Project/Congestion/04_Congestion_Rerouting_Probe_Evidence.png` shows route probes. High-rate load and measured utilization come from separate test logs/counters; same-flow migration is not claimed. |
| Hybrid traffic | PARTIAL EVIDENCE; SCREENSHOT INCLUDED | `Project/Hybrid_Routing/05_Hybrid_Routing_H1_H2_Traffic.png` shows H1↔H2 ICMP at the access link. Alternate-link PCAP/phase summary are missing; path/trigger is unverified. |
| Link failure/recovery | ANALYSIS VERIFIED; SCREENSHOTS 08–10 INCLUDED | Images show sequence 109, reply 113, and four unanswered requests 109–112. Loss is at restoration/reconvergence, not established as zero-loss failover. |
| QoS and DSCP | ANALYSIS + STATE EVIDENCE VERIFIED; SCREENSHOTS 06–07 INCLUDED | Enabled image shows DSCP EF (46); disabled image shows CS0 (0). Separate queue evidence supports enforcement in an enabled run; matched enabled/disabled loss comparison remains unavailable. |
| Project scenario screenshot set | COMPLETE PER LATEST SCOPE: 10 INCLUDED; 2 OPTIONAL OMITTED | Ten supplied PNGs are copied unedited. The two additional ECMP branch images were waived; see [Project Screenshot Guide](Project_Screenshot_Guide.md). |
| VLAN tag | CONDITIONAL | Capture only if runtime design and an actual packet confirm VLAN tagging. |
