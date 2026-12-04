# Scenario Plan: QoS Enabled Versus Disabled

## Preparation now

- REQUIRED — CAN START NOW: prepare comparison fields for DSCP, matching flow actions, queue counters, and receiver throughput.
- HANDOVER AVAILABLE: both enabled and disabled PCAPs and their state metadata are included. The captured runs are not a controlled loss comparison.

## What to compare

For identical traffic, capture the same endpoint flow in both states. Record IP DSCP and transport fields. Separately collect controller mode, OVS set_queue flow action, queue configuration/counters, and approved receiver-throughput results.

- DSCP is an IP header marking.
- set_queue is an OpenFlow action selecting an OVS queue.
- OVS queue configuration and counters show setup/use.
- Controlled throughput comparison is needed for bandwidth-enforcement claims.

## Current implementation and evidence

The supplied [QoS comparison analysis](../08_Captures/Project/QoS/Handover_20261203/analysis/QoS_Comparison_Analysis.md) records both PCAPs and their documented states. Enabled packets show DSCP 46/34/0 by class; disabled packets show CS0/DSCP 0 across classes. Separate enabled OVS evidence records `set_queue` flows and increasing queue counters. Marking alone does not prove enforcement.

For a future comparison, use identical flows, offered load, capture point, and duration in both modes. Confirm the state in controller/OVS evidence, then compare observed DSCP fields and matching flow/queue state. No QoS comparison PCAP is present. Packet markings alone do not establish throughput guarantees.

## Status

Member 1 analyzed both supplied QoS PCAPs and supporting state/queue evidence. A controlled enabled-versus-disabled loss or throughput comparison remains pending: the captures and supporting validation runs do not provide matched offered-load and receiver-side measurements from both states.
