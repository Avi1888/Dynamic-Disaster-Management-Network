# PCAP Scenario Metadata

| Capture | Packets | Interface | Source | Destination | BPF or exact capture scope |
|---|---:|---|---|---|---|
| normal_traffic.pcap | 20 | s2-eth1 | 10.0.0.4 | 10.0.0.8 | `icmp and host 10.0.0.4 and host 10.0.0.8` |
| emergency_traffic.pcap | 4460 | s1-eth1 | 10.0.0.2 | 10.0.0.1 UDP/5001 | `udp and src host 10.0.0.2 and dst host 10.0.0.1 and dst port 5001` |
| ecmp.pcap | 86966 | any | 10.0.0.4 | 10.0.0.8 TCP/UDP | `host 10.0.0.4 and host 10.0.0.8 and (tcp portrange 5300-5309 or udp portrange 5300-5309)` |
| congestion_rerouting.pcap | 372 | s2-eth1 | 10.0.0.4 | 10.0.0.7/10.0.0.8 | H2 UDP load plus route probe traffic |
| link_failure_recovery.pcap | 340 | s1-eth1 | 10.0.0.1 | 10.0.0.4 | `icmp and host 10.0.0.1 and host 10.0.0.4` |
| hybrid_routing.pcap | 201633 | s1-eth1 | 10.0.0.1 | 10.0.0.4 | `host 10.0.0.1 and host 10.0.0.4` |
| qos_enabled.pcap | 213637 | s1-eth1 | R1/R2/P1 | H1 10.0.0.1 | UDP ports 5001, 5204, 5203 |
| qos_disabled.pcap | 165264 | s1-eth1 | R1/R2/P1 | H1 10.0.0.1 | UDP ports 5001, 5204, 5203 |

## Duration and limitation notes

- Normal: approximately 6.1 seconds.
- Emergency: approximately 7.3 seconds, 4460 packets.
- ECMP: approximately 17.8 seconds.
- Congestion: packet-bearing repaired capture with route baseline and rerouted UDP traffic; exact duration is retained in the source probe JSON/validation.
- Link failure/recovery: approximately 20.6 seconds.
- Hybrid: approximately 48.4 seconds.
- QoS enabled: approximately 27.2 seconds.
- QoS disabled: approximately 24.6 seconds.

## Supporting evidence

- ECMP flow/counter JSON: `supporting/ecmp_results.json`
- Failover ping log and JSON: `supporting/continuous_ping.txt`, `supporting/failover_results.json`
- Congestion JSON: `supporting/congestion_reroute_results.json`
- QoS JSON: `supporting/qos_enforcement_results.json`
- Emergency flow and queue evidence: `supporting/emergency_s1_flows.txt`,
  `supporting/emergency_queue_before.txt`, `supporting/emergency_queue_after.txt`,
  `supporting/emergency_dscp_verbose.txt`
- Clean startup JSON: `supporting/startup_results.json`

Member 1 performs the Wireshark/TShark analysis.
