# Project Traffic Identification Guide

The inspected controller/qos.py defines endpoint-based classes and an exact emergency flow. These are implementation expectations; confirm actual packet fields during a live capture and correlate with controller logs and OVS flow output.

| Class | Source / destination | Protocol and destination port | Configured DSCP / queue | Record |
|---|---|---|---|---|
| Emergency | R1 10.0.0.2 → H1 10.0.0.1 | UDP, destination port 5001 | DSCP 46 / queue 1 | Endpoints, UDP ports, DSCP, time, packet count, emergency state, priority-300 flow, queue counter. |
| Rescue | Traffic involving R1 10.0.0.2 or R2 10.0.0.5 | Any protocol/port unless a narrower rule is confirmed | DSCP 34 / queue 2 | Rescue endpoint, peer, protocol/ports, DSCP, flow and queue evidence. |
| Services | Traffic involving Srv1 10.0.0.7 or Srv2 10.0.0.8 | Any protocol/port unless specified | DSCP 0 / queue 3, best effort | Service endpoint, peer, protocol/ports, DSCP, flow evidence. |
| Ordinary hospital | Traffic involving H1 10.0.0.1 or H2 10.0.0.4, excluding the exact emergency rule | Any protocol/port | DSCP 0 / queue 3, best effort | Hospital endpoint, peer, protocol/ports, DSCP; confirm it is not R1→H1 UDP/5001. |
| Public/default | P1 10.0.0.3, P2 10.0.0.6, or unmatched traffic | Any protocol/port | DSCP 0 / queue 3, best effort | Endpoint, protocol/ports, DSCP, whether a configured endpoint matched. |

## Implementation nuance

Classification order is emergency, rescue, services, ordinary hospital, then public/default. Emergency is narrower than “UDP” or “traffic to a hospital.” The helper labels ordinary hospital traffic with a public class name while describing it as ordinary hospital/best effort; use endpoints and matching rules rather than relying only on a log label.

DSCP is an IP-layer marking. Filter with ip.dsfield.dscp == 46, == 34, or == 0, then confirm endpoints and protocol. Queue IDs are OVS forwarding actions; check controller logs, ovs-ofctl flow dumps, and queue counters separately. DSCP does not prove bandwidth allocation.

The inspected controller appears to keep DSCP marking enabled when SDN_QOS_ENABLED=0; queue actions are disabled separately. Member 2 must clarify before a QoS-off comparison. No VLAN tagging was found in the inspected topology; use vlan only if Member 2 confirms tagging.

Record scenario, capture filename/interface, time, source/destination IP, protocol, ports, DSCP if present, VLAN presence/ID if applicable, and related controller/OVS evidence. Write “not observed” rather than inferring a field.
