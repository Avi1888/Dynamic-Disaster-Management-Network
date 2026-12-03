# Member 1 Wireshark evidence manifest

The Member 2 live and regression evidence index is in ../MEMBER2_VALIDATION_MANIFEST.md.

Audit date: 2026-12-03 (Asia/Calcutta)

## Current capture inventory

**No PCAP/PCAPNG files exist in this evidence set. No placeholder files were created.** tcpdump is installed. No capture was run in this audit; switch-side interface names were previously recorded in successful startup logs, while endpoint pairing is source-derived and host namespace names remain unverified.

| Scenario | Existing non-PCAP evidence | Capture status | Limits of existing evidence |
|---|---|---|---|
| Normal host traffic | Prior topology and ping evidence; see MEMBER_2_HANDOFF.md | PCAP pending | Does not show packets from a verified capture interface |
| Emergency UDP/5001 | REST and flow records; priority 300, DSCP 46, queue 1 behavior tested | PCAP pending | PCAP alone cannot prove OpenFlow priority or queue selection |
| ECMP | evidence/final_live/20261203T112027.955830Z_ecmp/; 10 TCP + 10 UDP, split 5/5 per protocol | Simultaneous path PCAP pending | Flow dumps/counters support path distribution, no PCAP yet |
| Congestion reroute | evidence/phase9/20261202T192526136631Z_congestion_reroute/ | PCAP pending | Prior load/route result has no packet capture |
| Hybrid hysteresis | evidence/phase9/20261202T192057347085Z_hybrid_hysteresis_probe/ | PCAP pending | Prior phase result has no packet capture |
| Link failure/recovery | evidence/final_live/20261203T112127.686625Z_failover/; convergence/restoration with 7/176 lost | PCAP pending | Not lossless; no packet capture |
| QoS enabled | evidence/phase9/20261202T175517Z_qos_enforcement_probe/; tested receiver rates and queue counters | PCAP pending | No packet capture; no universal bandwidth guarantee |
| QoS disabled comparison | No matched comparison in current evidence | Pending controlled comparison and PCAP | Do not infer from QoS-enabled result |

No actual capture filename, byte size, interface, start/end time, or packet observation can be reported yet.

## Naming convention for future real captures

Use only for a file created by a real run:

~~~
member2_<scenario>_<mode>_<YYYYMMDDThhmmssZ>_<verified-interface>.pcap
~~~

For each captured file, add its actual name, size, verified interface, source/destination, protocol/ports, UTC start/end, filter, related controller logs, flow dumps and queue counters, what it demonstrates, and what it does not prove. Verify it is non-empty and readable using tcpdump before marking it captured.

Do not include virtual environments, caches, credentials, or unrelated logs.
