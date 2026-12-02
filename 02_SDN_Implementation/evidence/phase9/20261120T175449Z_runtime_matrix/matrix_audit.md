# Runtime matrix evidence audit

Evidence folder: `C:\Users\Mahati\OneDrive\Mahati One drive\Desktop\Dynamic-Disaster-Management-Network\02_SDN_Implementation\evidence\phase9\20261120T175449Z_runtime_matrix`

## Ping results

| Phase | loss | elapsed seconds | interpretation |
|---|---:|---:|---|
| dijkstra | 0.00% | 0.971 | mode baseline all-host probe |
| ecmp | 100.00% | 56.243 | all-host probe failed during ECMP; inspect controller log for exception |
| congestion | 0.00% | 1.016 | mode baseline all-host probe |
| hybrid | 0.00% | 1.634 | mode baseline all-host probe |
| failure after S1-S2 down | 28.57% | 16.786 | reduced reachability; not a recovery PASS |
| after S1-S2 restoration | 10.71% | 6.639 | reduced reachability; not a recovery PASS |

### algorithm: congestion

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 90 | 90 | 42 | [2, 3] | 0 | 0 |
| s2 | 0 | 51 | 51 | 25 | [2, 3] | 0 | 0 |
| s3 | 0 | 73 | 73 | 37 | [2, 3] | 0 | 0 |
| s4 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |
| s5 | 0 | 27 | 27 | 13 | [2, 3] | 0 | 0 |
| s6 | 0 | 22 | 22 | 8 | [2, 3] | 0 | 0 |

Queue totals: q0=392018 pkts/393341812 bytes/0 errors; q1=0 pkts/0 bytes/0 errors; q2=538 pkts/52724 bytes/0 errors; q3=836 pkts/81928 bytes/0 errors

### algorithm: dijkstra

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 48 | 48 | 48 | [2, 3] | 0 | 0 |
| s2 | 0 | 27 | 27 | 27 | [2, 3] | 0 | 0 |
| s3 | 0 | 44 | 44 | 44 | [2, 3] | 0 | 0 |
| s4 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |
| s5 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |
| s6 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |

Queue totals: q0=132976 pkts/7555442 bytes/0 errors; q1=0 pkts/0 bytes/0 errors; q2=428 pkts/41944 bytes/0 errors; q3=691 pkts/67718 bytes/0 errors

### algorithm: ecmp

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s2 | 0 | 1 | 1 | 0 | [] | 0 | 0 |
| s3 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s4 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s5 | 0 | 1 | 1 | 0 | [] | 0 | 0 |
| s6 | 0 | 0 | 0 | 0 | [] | 0 | 0 |

Queue totals: q0=135818 pkts/7698292 bytes/0 errors; q1=0 pkts/0 bytes/0 errors; q2=428 pkts/41944 bytes/0 errors; q3=691 pkts/67718 bytes/0 errors

### algorithm: hybrid

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 55 | 55 | 49 | [2, 3] | 0 | 0 |
| s2 | 0 | 32 | 32 | 28 | [2, 3] | 0 | 0 |
| s3 | 0 | 44 | 44 | 44 | [2, 3] | 0 | 0 |
| s4 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |
| s5 | 0 | 16 | 16 | 14 | [2, 3] | 0 | 0 |
| s6 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |

Queue totals: q0=421732 pkts/436561326 bytes/0 errors; q1=0 pkts/0 bytes/0 errors; q2=653 pkts/63994 bytes/0 errors; q3=259142 pkts/390408704 bytes/0 errors

### emergency/QoS: flows_before_load

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 48 | 48 | 48 | [2, 3] | 1 | 0 |
| s2 | 0 | 27 | 27 | 27 | [2, 3] | 0 | 0 |
| s3 | 0 | 44 | 44 | 44 | [2, 3] | 0 | 0 |
| s4 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |
| s5 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |
| s6 | 0 | 14 | 14 | 14 | [2, 3] | 0 | 0 |

Queue totals: q0=422040 pkts/436583498 bytes/0 errors; q1=0 pkts/0 bytes/0 errors; q2=768 pkts/75264 bytes/0 errors; q3=259310 pkts/390425168 bytes/0 errors

### emergency/QoS: flows_after_load

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 96 | 96 | 50 | [2, 3] | 1 | 34701 |
| s2 | 0 | 51 | 51 | 27 | [2, 3] | 0 | 0 |
| s3 | 0 | 81 | 81 | 45 | [2, 3] | 0 | 0 |
| s4 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |
| s5 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |
| s6 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |

Queue totals: q0=422868 pkts/436624450 bytes/0 errors; q1=34701 pkts/52467912 bytes/0 errors; q2=88606 pkts/132886320 bytes/0 errors; q3=278422 pkts/419322512 bytes/0 errors

### emergency/QoS: flows_after_off

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 96 | 96 | 50 | [2, 3] | 0 | 0 |
| s2 | 0 | 51 | 51 | 27 | [2, 3] | 0 | 0 |
| s3 | 0 | 81 | 81 | 45 | [2, 3] | 0 | 0 |
| s4 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |
| s5 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |
| s6 | 0 | 28 | 28 | 14 | [2, 3] | 0 | 0 |

Queue totals: q0=422870 pkts/436624570 bytes/0 errors; q1=34701 pkts/52467912 bytes/0 errors; q2=88606 pkts/132886320 bytes/0 errors; q3=278422 pkts/419322512 bytes/0 errors

### emergency/QoS: qos_disabled_before

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s2 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s3 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s4 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s5 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s6 | 0 | 0 | 0 | 0 | [] | 0 | 0 |

Queue totals: q0=423002 pkts/436632082 bytes/0 errors; q1=34701 pkts/52467912 bytes/0 errors; q2=88606 pkts/132886320 bytes/0 errors; q3=278422 pkts/419322512 bytes/0 errors

### emergency/QoS: qos_disabled_snapshot

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s2 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s3 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s4 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s5 | 0 | 0 | 0 | 0 | [] | 0 | 0 |
| s6 | 0 | 0 | 0 | 0 | [] | 0 | 0 |

Queue totals: q0=440026 pkts/462042994 bytes/0 errors; q1=34701 pkts/52467912 bytes/0 errors; q2=88606 pkts/132886320 bytes/0 errors; q3=278422 pkts/419322512 bytes/0 errors

### link: after_down_switch_snapshot

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 13 | 13 | 11 | [2, 3] | 0 | 0 |
| s2 | 0 | 5 | 5 | 4 | [3] | 0 | 0 |
| s3 | 0 | 28 | 28 | 24 | [2, 3] | 0 | 0 |
| s4 | 0 | 21 | 21 | 16 | [2, 3] | 0 | 0 |
| s5 | 0 | 14 | 14 | 11 | [2, 3] | 0 | 0 |
| s6 | 0 | 15 | 15 | 13 | [2, 3] | 0 | 0 |

Queue totals: q0=2010 pkts/104884 bytes/0 errors; q1=34701 pkts/52467912 bytes/0 errors; q2=88815 pkts/132906802 bytes/0 errors; q3=278686 pkts/419348384 bytes/0 errors

### link: after_restore_switch_snapshot

| switch | flow rc | app flows | normal p100/200 | set_queue flows | queue IDs | p300 flows | p300 packets |
|---|---:|---:|---:|---:|---|---:|---:|
| s1 | 0 | 76 | 76 | 36 | [2, 3] | 0 | 0 |
| s2 | 0 | 42 | 42 | 23 | [2, 3] | 0 | 0 |
| s3 | 0 | 61 | 61 | 30 | [2, 3] | 0 | 0 |
| s4 | 0 | 22 | 22 | 8 | [3] | 0 | 0 |
| s5 | 0 | 18 | 18 | 11 | [2, 3] | 0 | 0 |
| s6 | 0 | 24 | 24 | 14 | [2, 3] | 0 | 0 |

Queue totals: q0=1341 pkts/74164 bytes/0 errors; q1=34701 pkts/52467912 bytes/0 errors; q2=88885 pkts/132913662 bytes/0 errors; q3=278831 pkts/419362594 bytes/0 errors

## Ryu log audit

- `congestion_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 0, 'ECMP selected route': 0, 'CONGESTION selected route': 120, 'CONGESTION route': 47, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=0
- `dijkstra_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 57, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=0
- `ecmp_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=342, decisions={'DIJKSTRA selected route': 0, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=0
  - Exception: `UnboundLocalError: local variable 'cost' referenced before assignment`
- `emergency_qos_enabled_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 859, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=0
- `final_restored_dijkstra_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 15, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=0
- `hybrid_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 0, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 1005, 'HYBRID route': 1005}, topology_events=0
- `link_failure_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 218, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=18
- `qos_disabled_ryu.log`: connected=6, flow_errors=0 (type2/code10=0), exceptions=0, decisions={'DIJKSTRA selected route': 0, 'ECMP selected route': 0, 'CONGESTION selected route': 0, 'CONGESTION route': 0, 'HYBRID decision': 0, 'HYBRID route': 0}, topology_events=1

## Emergency traffic and QoS load results

- rest_on: {'body': '{"emergency_mode":"ON"}\n', 'status': 200}
- rest_off: {'body': '{"emergency_mode":"OFF"}\n', 'status': 200}
- rest_final: {'body': '{"emergency_mode":"OFF"}\n', 'status': 200}
- class_traffic_concurrent: status=COMPLETED concurrent=True
  - r1/h1 port 5001 expected=hospital_emergency client_rates_Mbps=['34.0', '34.0', '34.0'] receiver_loss=[('0', '34701', '0%'), ('0', '34701', '0%')] warnings=no
  - r2/h1 port 5204 expected=rescue client_rates_Mbps=['43.0', '43.2', '43.2'] receiver_loss=[('0', '43919', '0%'), ('0', '43919', '0%')] warnings=no
  - p1/h1 port 5203 expected=public_best_effort client_rates_Mbps=['18.7', '18.8', '18.8'] receiver_loss=[('0', '19111', '0%'), ('0', '19111', '0%')] warnings=no
- qos_disabled_load: status=COMPLETED concurrent=True
  - r1/h1 port 5001 expected=hospital_emergency client_rates_Mbps=['52.4'] receiver_loss=[('0', '500', '0%')] warnings=yes
  - r2/h1 port 5204 expected=rescue client_rates_Mbps=['52.4'] receiver_loss=[] warnings=yes
  - p1/h1 port 5203 expected=public_best_effort client_rates_Mbps=['52.4'] receiver_loss=[('0', '557', '0%')] warnings=yes

## Link event sequence

- Topology change reason=port unavailable failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=24 active_directed_links=10
- Confirmed link discovery loss; excluded link immediately: (1, 4, 2, 2)
- Topology change reason=link delete/failure failed_links=2 restored_or_added_links=0 changed_ports=2 invalidated_flows=0 active_directed_links=8
- Confirmed link discovery loss; excluded link immediately: (2, 2, 1, 4)
- Topology change reason=link delete/failure failed_links=0 restored_or_added_links=0 changed_ports=0 invalidated_flows=0 active_directed_links=8
- Topology change reason=port restored/changed failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=0 active_directed_links=8
- Topology change reason=port unavailable failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=0 active_directed_links=8
- Topology change reason=port unavailable failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=0 active_directed_links=8
- Confirmed link discovery loss; excluded link immediately: (5, 2, 2, 4)
- Topology change reason=link delete/failure failed_links=2 restored_or_added_links=0 changed_ports=2 invalidated_flows=4 active_directed_links=6
- Confirmed link discovery loss; excluded link immediately: (2, 4, 5, 2)
- Topology change reason=link delete/failure failed_links=0 restored_or_added_links=0 changed_ports=0 invalidated_flows=0 active_directed_links=6
- Topology change reason=link add/restoration failed_links=0 restored_or_added_links=2 changed_ports=0 invalidated_flows=0 active_directed_links=8
- Topology change reason=port unavailable failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=0 active_directed_links=10
- Topology change reason=port restored/changed failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=0 active_directed_links=10
- Topology change reason=port restored/changed failed_links=0 restored_or_added_links=0 changed_ports=1 invalidated_flows=0 active_directed_links=10
- Confirmed link discovery loss; excluded link immediately: (4, 2, 2, 3)
- Topology change reason=link delete/failure failed_links=2 restored_or_added_links=0 changed_ports=2 invalidated_flows=8 active_directed_links=8
- Confirmed link discovery loss; excluded link immediately: (4, 4, 5, 3)
- Topology change reason=link delete/failure failed_links=2 restored_or_added_links=0 changed_ports=2 invalidated_flows=15 active_directed_links=6
- Confirmed link discovery loss; excluded link immediately: (5, 3, 4, 4)
- Topology change reason=link delete/failure failed_links=0 restored_or_added_links=0 changed_ports=0 invalidated_flows=0 active_directed_links=6
- Confirmed link discovery loss; excluded link immediately: (2, 3, 4, 2)
- Topology change reason=link delete/failure failed_links=0 restored_or_added_links=0 changed_ports=0 invalidated_flows=0 active_directed_links=6
- Topology change reason=link add/restoration failed_links=0 restored_or_added_links=2 changed_ports=0 invalidated_flows=0 active_directed_links=8
- Topology change reason=link add/restoration failed_links=0 restored_or_added_links=2 changed_ports=0 invalidated_flows=0 active_directed_links=10

## Interpretation limits

Ping loss is an observed result, not a pass criterion satisfied by controller reconnection. The ECMP controller exceptions directly explain its total ping failure. The S1-S2-down and post-restoration pingall results show partial loss; they do not establish successful failover or recovery. Queue counters and configured queues alone do not establish bandwidth enforcement. See raw JSON/snapshots and per-mode logs for full command output.
