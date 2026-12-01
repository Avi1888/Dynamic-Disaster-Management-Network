# Scenario Plan: QoS Enabled Versus Disabled

## Preparation now

- REQUIRED — CAN START NOW: prepare comparison fields for DSCP, matching flow actions, queue counters, and receiver throughput.
- WAIT FOR MEMBER 2: clarify DSCP behavior when QoS is disabled and provide a valid matched comparison procedure.

## What to compare

For identical traffic, capture the same endpoint flow in both states. Record IP DSCP and transport fields. Separately collect controller mode, OVS set_queue flow action, queue configuration/counters, and approved receiver-throughput results.

- DSCP is an IP header marking.
- set_queue is an OpenFlow action selecting an OVS queue.
- OVS queue configuration and counters show setup/use.
- Controlled throughput comparison is needed for bandwidth-enforcement claims.

## Known discrepancy

In the inspected branch, the controller calls build_forward_actions with DSCP marking enabled independently from queue_enabled=self.qos_enabled. Turning QoS off appears to disable queue actions while DSCP marking can remain active. This conflicts with the handoff text. Do not interpret a QoS-off capture as proof markings were disabled until Member 2 confirms/fixes the behavior.

The existing QoS enforcement probe checks an enabled run; it is not a full enabled/disabled comparison. No comparison command is supplied here.

## Status

PREPARE NOW, EXECUTE LATER — pending Member 2 clarification and an approved repeatable procedure. No QoS comparison was run.
