# Phase 9 runtime matrix results

- Started UTC: 2026-11-21T07:52:09.139855+00:00
- Finished UTC: 2026-11-21T08:02:11.477562+00:00
- Original Mininet topology was reused; the script restores S1-S2 and the Dijkstra/QoS-on controller.
- Detailed raw results: `runtime_matrix_results.json`, per-mode Ryu logs, and switch snapshots.
- Do not treat a completed command as a PASS: inspect packet loss, actual selected routes, flow actions/counters, and throughput outputs.
- Current topology STP blocks redundant physical ports; ECMP distribution requires observed equal-cost active paths.

## Cleanup

- Ryu restored to Dijkstra with QoS enabled; six switches reconnected
