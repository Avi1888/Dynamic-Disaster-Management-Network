# Member 2 pre-submission audit — Stage 1

Audit scope: all current files under `02_SDN_Implementation/`, including the
controller and helper modules, topology/STP code, startup and QoS scripts,
unit-test modules, README, and the timestamped Phase 9 evidence inventory.
Repository branch observed: `sdn-implementation`. No file outside the Member 2
directory was changed.

## Current live evidence

- The user reported Mininet `pingall` at 0% loss (56/56); see
  `live_pingall_reported.txt`.
- The persistent Ryu log shows six OpenFlow 1.3 switch-feature events,
  Dijkstra route decisions, emergency REST ON/OFF HTTP 200 responses, and 13
  OpenFlow error type 2/code 10 events.
- The six-switch flow snapshot confirms LLDP, priority-10 ARP, and priority-0
  table-miss entries. Its counters were captured before the later reported
  pingall and therefore are not a post-traffic flow-installation check.
- Code 10 is `OFPBAC_MATCH_INCONSISTENT` (`OFPET_BAD_ACTION`): an action is
  inconsistent with the flow match. The controller's error handler logs only
  type, code, and XID, not the original request data. The exact rejected
  action/match cannot be recovered from the current log.

## Findings that need follow-up

1. **FlowMod diagnostics are insufficient.**
   `flow_error_handler` discards `msg.data`, which contains the offending
   request bytes. This prevents mapping the 13 errors to a specific action,
   match, route, and traffic class. Add a bounded hexadecimal payload log (or
   equivalent parser) and a regression test before reproducing the error.
2. **QoS scope includes edge ports.**
   `topology/disaster_topology.py` passes every non-local switch interface to
   `configure_ovs_qos.py`, including host-facing ports. The controller also
   queries queues on all physical ports. This should be deliberately justified
   or narrowed to inter-switch egress ports; no bandwidth enforcement claim is
   supported by current evidence.
3. **Live probe scope is diagnostic, not a complete validator.**
   `phase9_live_probe.py` records state and generates ICMP, but does not
   exercise independent routing modes, emergency UDP/5001 counters, or link
   down/up recovery. Switching `SDN_ROUTING_ALGORITHM` is startup-only, so
   mode comparisons require controller restarts; Mininet can remain running.
4. **Test suite coverage is helper-level.**
   Existing Dijkstra/ECMP/congestion/hybrid/failure/QoS tests use pure helpers
   and fakes. There is no controller-to-OVS integration test for FlowMod
   acceptance, action prerequisites, or real queue counters.
5. **Environment forwarding is incomplete.**
   `run_topology.sh` forwards the QoS variables into its `sudo env` call but
   not `SDN_STP_STARTUP_WAIT`, even though the topology module reads it.
6. **Evidence/README status is historical and cumulative.**
   Earlier Phase 9 sections describe pre-fix failures. Later records now mark
   basic connectivity PASS and API behavior PASS at their stated scope. Final
   documentation must preserve that chronology and keep other runtime features
   NOT TESTED until captured.

No implementation fix was made during this read-only audit. Stage 2 should
first expose the rejected FlowMod bytes, reproduce one error, then adjust the
specific action/match construction and add a test. Do not use an algorithm
mode switch or a link-down test until that diagnostic is available.
