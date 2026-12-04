# Member 1 Handover Manifest

Created: 2026-12-03T19:26:14.381532+00:00
Directory: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z

## PCAP inventory
- normal_traffic.pcap
  - Packet count: 20
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/normal_traffic.pcap
  - Size: 2304 bytes
  - SHA256: 1291e6c7ae19779b2fac497f80f310024b307b7f64231acd231c5199d09d9e8b
  - Scenario: Normal H2->Srv2 ICMP baseline
  - Source: 10.0.0.4
  - Destination: 10.0.0.8
  - Interface: s2-eth1
- emergency_traffic.pcap
  - Packet count: 4460
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/emergency_traffic.pcap
  - Size: 6814904 bytes
  - SHA256: e757fca34c09361c9699117b6edf8ad27a892909a6cf3c0b529fcfe9ae1cb95c
  - Scenario: Emergency R1->H1 UDP/5001
  - Source: 10.0.0.2
  - Destination: 10.0.0.1
  - Interface: s1-eth1
- ecmp.pcap
  - Packet count: 86966
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/ecmp.pcap
  - Size: 11367460 bytes
  - SHA256: 36169e6fd1779dc5b873f2e4d983b0b0ecfb8afdb24c578d85228d46dfec2a8a
  - Scenario: ECMP TCP/UDP H2->Srv2
  - Source: 10.0.0.4
  - Destination: 10.0.0.8
  - Interface: any
- congestion_rerouting.pcap
  - Packet count: 372
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/congestion_rerouting.pcap
  - Size: 553996 bytes
  - SHA256: 35b92d1ba1984481be8fa79080e6d647863728d7db69f6ce3b4bb9e2079e77f6
  - Scenario: Congestion rerouting H2->Srv1 UDP
  - Source: 10.0.0.4
  - Destination: 10.0.0.7
  - Interface: s2-eth1
- link_failure_recovery.pcap
  - Packet count: 340
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/link_failure_recovery.pcap
  - Size: 38784 bytes
  - SHA256: d806133e3434dd237fe73658568d751bd79fe5559dfe336aa37589d41f8a8502
  - Scenario: S1-S2 ICMP failover/recovery
  - Source: 10.0.0.1
  - Destination: 10.0.0.4
  - Interface: s1-eth1
- hybrid_routing.pcap
  - Packet count: 201633
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/hybrid_routing.pcap
  - Size: 308076946 bytes
  - SHA256: 452bcb51201789b989caf356d94227e1f484db3d73ba75afbbc8083bc8b58dd0
  - Scenario: Hybrid routing H1->H2
  - Source: 10.0.0.1
  - Destination: 10.0.0.4
  - Interface: s1-eth1
- qos_enabled.pcap
  - Packet count: 213637
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/qos_enabled.pcap
  - Size: 326437360 bytes
  - SHA256: 8b2f0f01cf3ab68697280ec29af1e8233787866c62b0024a47b526e02329fe2f
  - Scenario: QoS enabled three UDP classes to H1
  - Source: 10.0.0.2/10.0.0.5/10.0.0.3
  - Destination: 10.0.0.1
  - Interface: s1-eth1
- qos_disabled.pcap
  - Packet count: 165264
  - Location: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/pcaps/qos_disabled.pcap
  - Size: 252523416 bytes
  - SHA256: ec17b21723b91885f685e4f22f8d13b6439e01b04514f7883e6b6260c396bfc7
  - Scenario: QoS disabled three UDP classes to H1
  - Source: 10.0.0.2/10.0.0.5/10.0.0.3
  - Destination: 10.0.0.1
  - Interface: s1-eth1

## Topology
- PNG: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/supporting/topology.png
- SVG: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/supporting/topology.svg
- DOT: /home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/supporting/topology.dot

## Analysis ownership
Member 1 performs Wireshark/TShark analysis, CSVs, screenshots, observations, and the final report.
