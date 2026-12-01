# Wireshark Packet Analysis Report

Replace bracketed prompts only after collecting project evidence. Do not claim a scenario passed based on a script or code alone.

## 1. Introduction

[Introduce the project and reason for packet-level observation.]

## 2. Objective of Wireshark integration

[State the traffic and behaviors observed. List only scenarios actually captured.]

## 3. Role of Wireshark in the SDN project

[Explain Mininet emulation, OVS forwarding, Ryu control decisions, and Wireshark observation. State that Wireshark does not implement routing or QoS.]

## 4. Experimental environment

- Capture machine and OS: [ ]
- Mininet/WSL environment: [ ]
- Ryu/OVS versions if verified: [ ]
- Wireshark version: [ ]
- Capture tool/version: [ ]
- Branch/commit tested: [ ]
- Runtime date/time: [ ]

## 5. Network topology and capture points

[Describe the verified topology as run. List each capture interface, attachment, reason selected, and route-dependent visibility limits.]

## 6. Traffic classification

[Document observed source/destination IPs, protocol, ports, DSCP, and VLAN presence. Emergency candidate is specifically R1 10.0.0.2 → H1 10.0.0.1, UDP destination port 5001. Do not classify every UDP or hospital packet as emergency.]

## 7. Packet capture methodology

[Record tcpdump command, interface, start/stop times, filename, scenario traffic command, and filters. State PCAP or PCAPNG.]

## 8. Normal traffic analysis

- Capture file: [ ]
- Observations: [ ]
- Related controller/OVS evidence: [ ]

## 9. Emergency traffic analysis

- Capture file: [ ]
- R1→H1 UDP/5001 observed: [ ]
- DSCP observed if present: [ ]
- Queue/priority evidence: [ ]
- Related controller/OVS evidence: [ ]

## 10. Congestion analysis

- Capture file and point: [ ]
- Timing/retransmission observations: [ ]
- Controller route/utilization evidence: [ ]
- Member 3 measurement reference: [ ]
- Limitations: [ ]

## 11. Hybrid routing observations

- Capture file: [ ]
- Controller-selected strategy/status: [ ]
- Corresponding OVS flow evidence: [ ]
- Limitations: [ ]

## 12. Link failure and recovery analysis

- Before-failure capture/time: [ ]
- Link-down timestamp and approved action: [ ]
- During-failure observations: [ ]
- Restoration timestamp: [ ]
- Recovery capture and pairwise ping evidence: [ ]
- Final link state verification: [ ]

## 13. QoS observations

- QoS state: [ ]
- DSCP observed: [ ]
- OVS queue actions/configuration/counters: [ ]
- Throughput comparison reference: [ ]
- Member 2 clarification on DSCP when disabled: [ ]
- Limitations: [ ]

## 14. Results and discussion

[Summarize only directly observed results and reference each capture, controller log, OVS output, ping, or Member 3 measurement.]

## 15. Limitations

[State capture-point coverage, unverified markings, absent VLAN tags, missing logs, and why captures alone do not prove route selection, queue enforcement, or authoritative performance.]

## 16. Conclusion

[Write after the planned captures and corroborating evidence exist. Do not conclude a scenario passed when it was not run or its evidence is incomplete.]
