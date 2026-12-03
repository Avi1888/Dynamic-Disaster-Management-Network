# Member 2 final validation progress

> Historical engineering log. Its dated snapshots and earlier "Remaining"
> checklists are not current status. The final controlled validation is
> recorded in `MEMBER_2_HANDOFF.md` under "Final controlled live-validation
> record (2026-12-03)".

Branch observed: `sdn-implementation`. Scope: `02_SDN_Implementation/` only.
No commit or push was made.

## Completed

- Decoded 23 captured OpenFlow type 2/code 10 errors. The rejected priority-100
  learned IPv4 rules had only L2 match fields but set IPv4 DSCP. The fallback
  now installs protocol-aware IPv4 matches before DSCP actions; non-IP rules
  remain L2-only. Details are in
  `evidence/phase9/20261120T172432Z_fix_validation/flowmod_diagnosis.md`.
- Added two regression tests. Full suite: **80 passed**. Python compile,
  Bash syntax, and `git diff --check` passed.
- Guarded Ryu-only restart: old PID 7265, new PID 7755; Mininet PID 5187 was
  unchanged. All six switches reconnected using OpenFlow 1.3.
- Post-fix live probe:
  `evidence/phase9/20261120T173113Z/` recorded 56/56 pingall, 0% loss, 6/6
  flow table captures, 6/6 queue-stat captures, 8 hosts, 6 switches, and 17
  discovered link records. The Ryu log after traffic contains zero OpenFlow
  errors, including zero BAD_ACTION/MATCH_INCONSISTENT. This **PASSes the
  targeted OpenFlow correction under ICMP traffic**.
- The same live probe records Dijkstra route decisions and installed
  multi-switch learned flows, so **Dijkstra baseline forwarding is PASS** for
  the observed traffic. It does not test the other three algorithms.
- All six flow tables show IPv4 DSCP actions only with IPv4 fields. Queue
  counters: queue 2 = 313 packets and queue 3 = 524 packets across switches;
  queue 1 = 0 in the ICMP probe. Details:
  `evidence/phase9/20261120T173113Z/flow_queue_audit.md`. Queue 2/3
  `set_queue` actions and nonzero counters **PASS for captured ICMP traffic**;
  counters do not establish bandwidth enforcement.
- Live connected-switch emergency REST GET/ON/OFF/GET returned HTTP 200 and
  ended OFF; Ryu logged the R1-to-H1 path and ON/OFF transitions without
  FlowMod errors. Evidence:
  `evidence/phase9/20261120T173113Z/emergency_api_on_off.txt`. Priority-300
  table/counter and emergency UDP traffic were not captured during ON.
- Added `scripts/audit_phase9_snapshot.py` and a batched live matrix runner at
  `scripts/phase9_runtime_matrix.py`. The runner compiles, but has not been
  executed in Mininet.

## Remaining

- Live ECMP/congestion/hybrid comparison and path logs under each
  configuration. Existing post-fix evidence is Dijkstra-only. STP blocks four
  ports and sampled Dijkstra logs report one equal-cost path; ECMP distribution
  cannot be claimed without multiple active equal-cost paths.
- Emergency UDP/5001 traffic, observed priority-300 flow packets, queue-1
  counter increase, and direct post-OFF flow-table comparison.
- QoS concurrent offered-load comparison with queue actions enabled/disabled;
  bandwidth enforcement must be based on measured throughput.
- S1-S2 failure/recovery, alternate path, restoration/topology logs, and
  latency/loss/throughput measurements.
- Final regression checks after the latest README edits (the suite and
  compilation passed before those documentation-only changes).

## Next single live action

The Mininet CLI is not attached to this execution session. At its existing
root prompt, run this one batch command (several minutes; it restarts Ryu only,
temporarily disables/restores S1-S2, and restores Dijkstra with QoS enabled):

```text
py exec(open('scripts/phase9_runtime_matrix.py').read(), dict(globals(), net=net))
```

Send the printed timestamped evidence path. The script saves raw per-mode
logs, switch flows, queue counters, iperf outputs, ping results, and cleanup
status. Do not infer a PASS from completion alone; inspect those outputs.

## Authoritative runtime matrix update (2026-11-20)

This section supersedes the earlier “Remaining” / “Next single live action”
status above. The runtime matrix is now complete and audited at
`evidence/phase9/20261120T175449Z_runtime_matrix/`; see its `report.md`,
`runtime_matrix_results.json`, `routing_matrix.json`, per-switch snapshots,
Ryu logs, and `matrix_audit.md`.

### Verified outcomes

- Dijkstra: **PASS**. 0% loss, route selections logged, installed flows on all
  six switches.
- OpenFlow DSCP FlowMod correction: **PASS for captured traffic**. Matrix
  logs after the earlier fix show no OpenFlow errors. The previously rejected
  action was DSCP marking on an L2-only IPv4 match.
- Emergency: **PASS** for the tested R1→H1 UDP/5001 traffic. API ON/OFF
  returned HTTP 200. The priority-300 rule matched source `10.0.0.2`,
  destination `10.0.0.1`, UDP destination port 5001, set DSCP 46 and queue 1;
  its counter reached 34,701 packets and iperf reported 0% receiver loss.
  OFF removed all priority-300 flows and retained normal learning-cookie
  rules. Final API status was OFF.
- QoS queue actions/counters: **PASS** for the enabled run. Flow dumps show
  `set_queue` followed by output and queue 1/2/3 counters increased during
  matching traffic. Bandwidth enforcement is **NOT TESTED**.
- All four matrix configurations connected all six switches. Congestion and
  hybrid connectivity probes lost 0%, but their algorithm-specific claims are
  limited below.

### Defects and incomplete checks

- ECMP: captured result **FAIL** (100% loss). Its log has 342
  `UnboundLocalError` exceptions because selected path cost was not assigned.
  Fixed by routing helper `select_ecmp_route` and covered by a regression
  test. Post-fix ECMP live retest is **NOT TESTED**; the live failure cannot be
  retroactively relabeled as a pass.
- Congestion: **PARTIAL**. 0% connectivity loss and 120 route selections, but
  all 73 fallback records reported missing/stale utilization. No
  congestion-driven route change was proven.
- Hybrid: **PARTIAL**. 0% connectivity loss and logs show safe Dijkstra
  fallback, normal Dijkstra choices, and some congestion choices at logged
  utilization above threshold. The evidence does not demonstrate ECMP choice
  or a controlled hysteresis transition.
- Link failure/recovery: **FAIL for end-to-end recovery**. The test took
  `pingall` after 32 seconds with S1-S2 down: 28.57% loss. After restoration
  and another 32 seconds, loss was 10.71%. Ryu logs show link removals/adds
  and matrix cleanup restored S1-S2; the residual losses mean neither
  failover nor recovery passes. The stored probe only recorded percentages,
  not the individual failed endpoint pairs. Do not infer the exact lost pairs
  or root cause from these logs.
- QoS-off comparison: **NOT TESTED**. Controller restart cleared host
  learning; the matrix captured flows and ran load without a baseline
  `pingall`, causing empty flow snapshots and incomplete/warned iperf receiver
  output. The runner now calls baseline `pingall` after this restart, but the
  corrected comparison has not been executed.

### Current status and tests

- Current WSL process query found Ryu PID 9131 and the existing Mininet host
  namespace processes; Mininet was not restarted. Emergency API GET returned
  `OFF`. Ryu process command is the expected project controller. Its process
  environment and descriptors were not readable due `/proc` permissions.
- The matrix cleanup record and final log report Dijkstra, QoS enabled, all
  six switches reconnected, and S1-S2 restored. Direct current `ovs-vsctl`
  verification was **BLOCKED** because `sudo -n` requires interactive
  authentication. Do not claim a fresh live OVS-state read.
- The complete automated suite after the ECMP fix: **81 passed**. The
  ECMP regression verifies a selected path returns the shared shortest cost.
- Corrected the matrix runner to perform host discovery and a baseline ping
  before QoS-off flow snapshots/load. Existing invalid QoS-off results remain
  invalid until rerun.

### Remaining validation before a full integration handoff

1. From the already-running Mininet CLI, perform a focused post-fix ECMP live
   smoke test (controller-only restart, `pingall`, flow/log capture), then
   restore Dijkstra with QoS enabled and verify all six reconnect. This is
   needed because the current running Ryu predates the source fix.
2. Re-run the corrected QoS-off comparison and compare receiver throughput
   alongside queue actions/counters under identical traffic.
3. Re-run link failure/restoration with per-host targeted ping output and
   collect live STP/port state before, during, and after. Current evidence has
   persistent packet loss and insufficient pair-level detail.
4. Capture fresh live `ovs-vsctl` state once authenticated sudo is available.

No Member 1/3 files were changed. No commit or push was made.

## Follow-up: failure-test diagnosis and instrumentation (2026-11-20)

Reviewed the controller handlers, STP topology setup, the complete saved
link-failure Ryu log, the before/down/restored snapshots, and the matrix JSON.
During the S1-S2 outage, the port-down event invalidated 24 normal routes.
The active discovered graph then shrank from 10 to 8 and 6 directed links;
Ryu logged repeated “No active route” messages. Link and port events continued
to change during restoration. This supports an incomplete/changing
STP/LLDP topology view as the evidenced down-period cause, rather than stale
flows as the primary cause. It does not establish why the restored `pingall`
still lost 10.71%: the old run did not store endpoint-level ping results or
stable-state markers. No controller recovery defect is confirmed yet, so no
speculative routing change was made.

Changes made:

- Added `topology_observation_ready` and a regression covering incomplete
  switch/link observations.
- Added `scripts/phase9_link_recovery_probe.py`. It avoids controller/Mininet
  restarts, waits for six switches and 10 directed discovered links plus
  stable STP state, records per-pair ping results, OVS STP/link state, OpenFlow
  port descriptions, all switch flows, controller events/routes, and restores
  S1-S2 in `finally`.
- Improved the runtime matrix's link test to use convergence detection and
  pairwise results instead of fixed 32-second sleeps and aggregate ping only.
- Added INFO port-utilization readiness counters. The old matrix started
  traffic four seconds after Ryu reconnect while stats poll every five seconds
  and utilization requires two samples. Topology changes also invalidate
  measurements. This is consistent with startup/staleness fallback; 47
  congestion routes were nevertheless logged after measurements became
  usable. Exact attribution of each of the 73 fallbacks is unavailable in the
  old log. Congestion/hybrid runs in the matrix now wait for full fresh port
  utilization before baseline pings and record if readiness times out.
- The QoS-off matrix phase now records and requires a clean post-restart
  baseline before it snapshots flows or compares throughput.

Validation for these instrumentation changes: **82 automated tests passed**;
Python compilation and `git diff --check` passed. No live link toggle,
Mininet restart, or Ryu restart was performed. The focused probe is
ready for the existing Mininet CLI:

```text
py exec(open('scripts/phase9_link_recovery_probe.py').read(), dict(globals(), net=net))
```

Current live link recovery remains **NOT VERIFIED after instrumentation**.
The previous measured 28.57% loss while down and 10.71% after restore remain
FAIL evidence. Do not claim failover/recovery PASS until stable topology and
all pairwise pings show 0% loss.

## Completion audit update (2026-11-21)

### Confirmed implementation fixes

- Replaced text-mode Ryu log seeking in the link probe with byte-offset log
  segment reads.
- The probe now uses one probe-start offset for before, down, and restored
  observations instead of advancing the offset after each phase.
- Added full-log switch baseline observation while retaining probe-scoped
  topology events for convergence and route evidence.
- Added pairwise ping-summary and log-segment regression coverage.

### Current automated result

- Python 3.12 suite: **85 passed, 0 failed, 0 errors, 0 skipped**.
- Python AST parsing: **PASS**.
- Bash syntax for `run_topology.sh` and `start_controller.sh`: **PASS**.
- `git diff --check -- 02_SDN_Implementation`: **PASS**.

### Evidence status

- Dijkstra live baseline: **PASS**.
- ECMP code and unit tests: **PASS**.
- ECMP post-fix live test: **NOT TESTED**.
- Congestion code/unit tests: **PARTIAL**.
- Hybrid code/unit tests: **PARTIAL**.
- Emergency live ON/UDP/OFF test: **PASS**.
- QoS queue actions/counters: **PASS**.
- QoS bandwidth enforcement: **NOT TESTED**.
- Link failure/recovery live evidence: **FAIL/NOT VERIFIED**.
- Corrected probe live execution: **NOT TESTED**.

No live services were restarted or links toggled during the completion audit.
The remaining link, ECMP, congestion, hybrid, and throughput confirmations
require participation in an existing root Mininet/WSL session.


## Package validation update (2026-11-30)

A fresh validation run was performed against the current source in this
package. This update supersedes earlier test-count snapshots for the current
source tree; earlier live runtime results remain historical and are not
reclassified.

- `python -m pytest -q tests` on Windows Python 3.12.10: **144 passed**.
- Python compilation: **PASS**, controller/topology/scripts/tests compiled.
- Python 3.9 grammar parsing: **PASS**, all 35 Python files parsed.
- `bash -n scripts/start_controller.sh`: **PASS**.
- `bash -n scripts/run_topology.sh`: **PASS**.
- Python 3.9 grammar check: **PASS**.
- The test interpreter was Windows Python 3.12.10, not the target WSL Python
  3.9.25 environment. No live controller/topology test was run during this
  update; no Ryu/Mininet restart, link toggle, or traffic experiment was done.
- Raw test and syntax output:
  `evidence/phase9/20261130_regression_validation/`.

### Fixes made in this update

- Congestion route signatures include both active directed egress ports,
  require fresh finite nonnegative utilization, and exclude host-facing ports.
  Initial measurement coverage also invalidates flows previously installed
  during safe static fallback. Regression tests cover host-port noise, stale
  samples, and changed measurement coverage.
- Runtime topology convergence requires complete Ryu discovery (six connected
  switches and 18 directed links, or 16 while one expected physical link is
  down), in addition to physical connectivity and stability. Regression tests
  cover incomplete discovery and the expected-down-link case.
- Runtime-matrix controller restarts preserve the original controller
  statistics/routing environment when restoring state.
- Hybrid boundary regression verifies entry at 70%, continued congestion
  routing at exactly 60%, and exit below 60%.
- Updated the controller description to reflect explicit controller-managed
  broadcast-tree forwarding rather than unrestricted flooding.

### Current live status carried forward from the project validation session

- ECMP: two separate H2-to-Srv2 UDP flows were observed on different
  equal-cost paths. This proves per-flow path diversity only; raw output still
  needs to be archived.
- Congestion: congestion mode was selected and H2-to-Srv2 normal forwarding
  was verified on S2 and S5. No load-induced route adaptation was proven.
- Hybrid: live threshold/hysteresis transitions remain unverified.
- Failover: the earlier matrix's down/restored packet loss remains failed
  evidence; the corrected pairwise recovery probe remains unrun.
- QoS: queue actions/counters and emergency classification have live evidence;
  QoS bandwidth enforcement remains untested.

No live runtime result was changed or reclassified by this update.

### Documentation and diagnostics maintenance

- Corrected the current topology description: OVS STP is disabled and BUM
  traffic uses the controller-managed spanning forest; known unicast uses the
  verified active fabric.
- Corrected current traffic examples to use `iperf` (the tested WSL setup has
  `/usr/bin/iperf`; `iperf3` was unavailable).
- Added opt-in DEBUG logging via `SDN_RYU_VERBOSE=1`; default logging remains
  unchanged. This exposes per-port utilization diagnostics on a future
  controlled congestion run.


## Focused live-probe preparation update (2026-11-30)

The package was extended with a read-only controller runtime-status endpoint
and focused live validation probes. This is implementation/test tooling only;
no WSL live tests were executed in this update.

- Added `GET /topology/status`, reporting connected switches, active physical
  and directed links, fresh utilization coverage, maximum utilization,
  hybrid congestion-active state, routing mode, QoS state, and emergency mode.
- Updated `phase9_link_recovery_probe.py` to consume the status API instead of
  requiring an accessible Ryu stdout log file. It warms up each directed host
  pair and measures three packets per pair after stable convergence. It still
  temporarily disables S1-S2 and restores it in a `finally` block.
- Added `hybrid_hysteresis_probe.py` to generate controlled H1-to-H2 traffic
  and record actual controller utilization/state for high, middle, and low
  load phases. Exact threshold boundaries remain covered by unit tests.
- Added `qos_enforcement_probe.py` and `validation_metrics.py` to capture
  iperf2 receiver throughput/loss, matching `set_queue` flows, and queue 1/2/3
  counter deltas under concurrent emergency/rescue/public traffic.
- Added regression tests for the runtime-status payload, REST response, and
  iperf/OVS queue metric parsing.
- Latest offline result: **152 tests passed, 2 subtests passed**; Python
  compilation, Python 3.9 grammar parsing, and both shell syntax checks passed.

The new probes are not live PASS evidence. The updated controller must be
started before `/topology/status` is available. Congestion, hybrid, and QoS
probes generate temporary traffic. The link-recovery probe additionally takes
S1-S2 down temporarily and must only be run after explicit approval.

---

## Standalone ZIP handoff update (2026-12-03)

This section supersedes the older current-status summaries above where newer
Dec. 2 evidence exists. Older failures and results remain historical records.

- Windows Python 3.12.10 regression run:
  `python -B -m pytest -p no:cacheprovider -q tests` — **201 passed**.
  `TEMP`, `TMP`, and `TMPDIR` used the external
  `%USERPROFILE%\sdn-member2-test-temp` directory. Launcher test helpers use
  installed Git Bash on Windows. No result file was written by the run.
- All 56 Python files passed AST parsing; all 83 JSON files parsed.
- Added a configurable `SDN_CONTROLLER_LOCK_FILE` override for launcher tests;
  the Linux default remains `/tmp/member2-sdn-controller.lock`.
- Strengthened the fabric ECMP unit regression to verify two distinct H2-to-
  Srv2 flow keys select different actual S2 egress ports (3 and 4). This does
  not replace live per-flow evidence; a current raw ECMP run remains pending.
- Saved Dec. 2 live evidence records congestion route change, hybrid hysteresis
  entry/persistence/exit, measured QoS class throughput and queue counters, and
  zero-loss pairwise reachability after convergence during link down/restored
  phases. See the current traceability table in `MEMBER_2_HANDOFF.md`.
- Older runtime-matrix ECMP and link-loss failures remain preserved and must be
  described as historical, not deleted or presented as current successful
  runs.
- No controller, Mininet, OVS, bridge, link, or traffic probe was run during
  this handoff update. Target Linux environment compatibility still requires
  confirmation on that environment.
