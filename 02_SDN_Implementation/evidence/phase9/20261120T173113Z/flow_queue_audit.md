# Phase 9 flow and queue snapshot audit

- Evidence: `C:\Users\Mahati\OneDrive\Mahati One drive\Desktop\Dynamic-Disaster-Management-Network\02_SDN_Implementation\evidence\phase9\20261120T173113Z`
- Hosts / switches / discovered links: 8 / 6 / 17
- Pingall packet loss: 0.0%
- Captured Ryu OpenFlow errors: 0 (BAD_ACTION/MATCH_INCONSISTENT: 0)

## Flow tables

| Switch | command | learned IPv4 DSCP flows | L2-only learned flows | priority 300 |
|---|---:|---:|---:|---:|
| s1 | 0 | 48 | 48 | 0 |
| s2 | 0 | 27 | 26 | 0 |
| s3 | 0 | 44 | 36 | 0 |
| s4 | 0 | 14 | 14 | 0 |
| s5 | 0 | 14 | 14 | 0 |
| s6 | 0 | 14 | 14 | 0 |

## Queue statistics

| Switch | command | queue 0 packets | queue 1 packets | queue 2 packets | queue 3 packets | errors |
|---|---:|---:|---:|---:|---:|---:|
| s1 | 0 | 25000 | 0 | 122 | 162 | 0 |
| s2 | 0 | 17506 | 0 | 37 | 97 | 0 |
| s3 | 0 | 17572 | 0 | 94 | 96 | 0 |
| s4 | 0 | 12463 | 0 | 20 | 56 | 0 |
| s5 | 0 | 17387 | 0 | 20 | 56 | 0 |
| s6 | 0 | 7512 | 0 | 20 | 57 | 0 |

Cumulative counters across the six captured switches:

- Queue 0: 97440 packets, 5514246 bytes, 0 errors
- Queue 1: 0 packets, 0 bytes, 0 errors
- Queue 2: 313 packets, 30674 bytes, 0 errors
- Queue 3: 524 packets, 51352 bytes, 0 errors

Counters are cumulative snapshot values, not before/after deltas. The captured traffic was the ICMP all-host probe. Queue 1 therefore has no emergency UDP evidence. Nonzero queues show application, but do not establish bandwidth enforcement.
