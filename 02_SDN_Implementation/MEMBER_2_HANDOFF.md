# Member 2 Handoff

## Current handoff status (2026-12-03)

**Implementation and automated regression suite are ready for handoff; live
integration validation is partial.** Do not describe the project as 100% live
validated. This handoff is the current source of truth; older dated records in
`README.md` and `FINAL_VALIDATION_PROGRESS.md` are retained as historical
engineering evidence.

Status vocabulary:
- **PASS**: supported by implementation and relevant test/live evidence.
- **PARTIAL**: implemented, but required live behavior is not fully proven.
- **FAIL / NOT VERIFIED**: available evidence shows failure or is insufficient
  to establish success.
- **NOT TESTED**: no conclusive test evidence is available.

## Topology

Six OpenFlow 1.3 switches (`s1`-`s6`), eight hosts, and nine inter-switch links
(17 links total including host links). The host attachment map is:

| Logical host | Address | Switch / port |
|---|---|---|
| H1 | 10.0.0.1 | S1 / 1 |
| R1 | 10.0.0.2 | S1 / 2 |
| P1 | 10.0.0.3 | S1 / 3 |
| H2 | 10.0.0.4 | S2 / 1 |
| R2 | 10.0.0.5 | S3 / 1 |
| P2 | 10.0.0.6 | S4 / 1 |
| Srv1 | 10.0.0.7 | S5 / 1 |
| Srv2 | 10.0.0.8 | S6 / 1 |

Inter-switch links (switch-side ports):

| Link | Endpoints |
|---|---|
| L1 | S1/4 - S2/2 |
| L2 | S1/5 - S3/2 |
| L3 | S2/3 - S4/2 |
| L4 | S3/3 - S4/3 |
| L5 | S2/4 - S5/2 |
| L6 | S3/4 - S6/2 |
| L7 | S4/4 - S5/3 |
| L8 | S4/5 - S6/3 |
| L9 | S5/4 - S6/4 |

OVS STP is explicitly disabled. Loop prevention for broadcast, multicast, ARP,
and unknown-unicast traffic is performed by the controller's deterministic
spanning forest (`controller/broadcast.py`). The controller does not rely on
unrestricted `OFPP_FLOOD`. Known unicast can use all verified active fabric
links, including redundant links outside the broadcast tree.

## Implemented features

### Routing

- `dijkstra`: deterministic lowest-cost route; default mode.
- `ecmp`: enumerates equal-cost shortest paths and assigns new flows to the
  least-used path with deterministic SHA-256 tie-breaking; existing assignments
  remain sticky while their path is available.
- `congestion`: weights links using fresh TX-byte counter deltas and configured
  link capacity; missing/stale/invalid samples trigger safe static fallback.
- `hybrid`: Dijkstra in normal conditions, ECMP when equal-cost alternatives
  exist, congestion routing at or above 70%, and hysteresis exit below 60%
  (defaults: threshold 0.70, hysteresis 0.10).

Congestion utilization is an estimate based on a configured capacity. The
current topology does not apply Mininet `TCLink` bandwidth limits by default;
the default 100 Mbps value is therefore a controller-side assumption, not a
measured physical link capacity. Delay and end-to-end packet loss are not
fabricated or used as route metrics.

### QoS and emergency traffic

| Traffic class | Match / endpoints | Queue | DSCP |
|---|---|---:|---:|
| Emergency | R1 10.0.0.2 -> H1 10.0.0.1, UDP dst 5001 | 1 | 46 |
| Rescue | Configured rescue endpoint IPs | 2 | 34 |
| Best effort / public / hospital / services | Other configured/default traffic | 3 | 0 |

Default queue minimum rates are 20 Mbps (emergency), 30 Mbps (rescue), and
10 Mbps (best effort), with a configured 100 Mbps maximum/capacity default.
The Dec. 2 concurrent-load probe measured each class above its configured
minimum while queue counters increased and queue-error deltas remained zero.
This supports the tested setup only; it does not establish a general bandwidth
guarantee or a universal enabled-versus-disabled comparison.

Emergency REST API (port 8080):
- `GET /emergency/status`
- `POST /emergency/on`
- `POST /emergency/off`
- `GET /topology/status` (read-only runtime/discovery/utilization snapshot)

Emergency rules use priority 300 and a dedicated cookie. Prior live tests
verified ON/OFF responses and the exact R1-to-H1 UDP/5001 DSCP/queue behavior.

## Current validation results

| Area | Current status | Evidence / limitation |
|---|---|---|
| Automated regression tests | **PASS** | Dec. 3 Windows Python 3.12.10 run: 201 passed using Git Bash and an external temp directory. |
| Python and JSON syntax | **PASS** | AST parse of all 56 Python files; all 83 JSON files parsed successfully. |
| Shell launchers | **PASS** | All six launcher behavior tests passed under Git Bash. |
| Dijkstra live forwarding | **HISTORICAL PASS** | Earlier runtime matrix recorded baseline forwarding; not rerun for this handoff update. |
| ECMP live path diversity | **PARTIAL** | Unit tests verify distinct H2-to-Srv2 UDP tuples map to both equal-cost S2 egress ports. Current post-fix live flow evidence remains unarchived. |
| Congestion live rerouting | **PASS (Dec. 2 probe)** | Route changed from S2-S4-S6 to S2-S5-S6 under offered load; see `evidence/phase9/20261202T192526136631Z_congestion_reroute/`. |
| Hybrid live hysteresis | **PASS (Dec. 2 probe)** | Entry, middle-band persistence, and exit phases passed; see `evidence/phase9/20261202T192057347085Z_hybrid_hysteresis_probe/`. |
| Emergency priority | **PASS for tested flow** | Saved REST and flow evidence for R1-to-H1 UDP/5001, priority 300, DSCP 46, queue 1. |
| QoS configured throughput | **PASS for tested load** | Each class exceeded configured minima, with queue counter increases and zero queue errors; see `evidence/phase9/20261202T175517Z_qos_enforcement_probe/`. Not a universal guarantee. |
| Link failure/recovery | **Latest probe PASS after convergence; historical failures retained** | Dec. 2 probe recorded zero loss for 56 directed pairs in baseline, down, and restored phases. Transient convergence loss was not measured. |

### Fresh automated validation in this package

Executed from `02_SDN_Implementation` on Windows Python 3.12.10 with
`TEMP`, `TMP`, and `TMPDIR` set to the dedicated external directory
`C:\Users\Mahati\sdn-member2-test-temp`:

```bash
python -B -m pytest -p no:cacheprovider -q tests
```

Result: `201 passed`. The launcher tests selected the installed Git Bash
executable instead of the WSL app alias. No test result artifact was written
into the project by this run.

Additional checks:

```bash
python -m compileall -q controller topology scripts tests
bash -n scripts/start_controller.sh
bash -n scripts/run_topology.sh
```

Historical compileall and shell syntax checks passed in the Linux checkout.
In this audit, AST parsing passed for all 56 Python files and JSON parsing
passed for all 83 JSON files. A prior coverage run reported 45% aggregate statement/branch coverage
across controller and topology modules. Pure helper modules have substantially
higher coverage; the Ryu application and Mininet topology entry point remain
lightly exercised by unit tests. The Windows validation environment does not
represent the target WSL Python 3.9.25 runtime. No live integration test was
run as part of the Dec. 3 handoff audit; the Dec. 2 saved probe results are
summarized above.

## Acceptance traceability

| Requirement | Implementation | Test / expected result | Latest actual result and evidence | Status |
|---|---|---|---|---|
| Six-switch, eight-host OpenFlow 1.3 topology | `topology/disaster_topology.py`, `controller/fabric.py` | `tests/test_fabric.py`; 6 switches, 9 physical / 18 directed links | Recent probe snapshots report the expected fabric; no new topology launch in this audit | Implemented; saved live evidence |
| Dijkstra routing | `controller/routing.py`, controller `_route_from_switch` | `tests/test_dijkstra.py`; shortest path and correct port rules | Earlier runtime matrix records zero-loss baseline forwarding | Historical live pass |
| ECMP flow distribution | `controller/routing.py`, `FlowPathSelector` | `tests/test_ecmp.py`, `tests/test_fabric.py`; different flow tuples map across equal-cost egresses | Current unit regression verifies S2 ports 3 and 4; current live raw output unavailable | Partial |
| Congestion detection and reroute | `controller/congestion.py`, controller `_route_from_switch` | `scripts/congestion_reroute_probe.py`; measured load triggers alternate route | Dec. 2 probe changed S2-S4-S6 to S2-S5-S6; raw JSON and flow dumps in `20261202T192526136631Z_congestion_reroute/` | Live pass for tested load |
| Hybrid mode and hysteresis | `controller/hybrid.py`, controller `_route_from_switch` | `tests/test_hybrid.py`; live thresholds at 70%, persistence near 60%, exit below 60% | Dec. 2 probe passed entry, middle, and exit phases in `20261202T192057347085Z_hybrid_hysteresis_probe/` | Live pass for tested phases |
| Emergency traffic | Controller emergency rules and REST controller | Emergency tests; ON/OFF and exact UDP/5001 flow with priority 300, DSCP 46, queue 1 | Saved REST and flow evidence under `evidence/` and `evidence/phase9/20261120T173113Z/` | Pass for tested flow |
| QoS queues and classification | `controller/qos.py`, `scripts/configure_ovs_qos.py` | QoS tests; correct queues/actions and measured class throughput | Dec. 2 concurrent-load probe passed all configured minima with zero queue errors in `20261202T175517Z_qos_enforcement_probe/` | Live pass for tested scenario |
| Link failure and recovery | `controller/failures.py`, link / port event handlers | Failover tests; stable connectivity across all directed host pairs | Dec. 2 probe measured 168/168 packets per phase after convergence; earlier loss results retained under older runtime-matrix evidence | Latest after-convergence pass; transient loss unknown |
| Broadcast and STP | `controller/broadcast.py`, `topology/stp.py` | `tests/test_broadcast.py`, `tests/test_topology_stp.py`; loop-free controller tree | Unit tests pass; saved topology observations exist; no new live test in this audit | Implemented; unit tested |
| REST topology/status endpoints | `EmergencyRestController` | `tests/test_routing_diagnostics.py`; expected status fields and responses | Saved live probe JSON includes `/topology/status` responses | Pass for observed responses |
| Startup checks and launchers | `scripts/start_controller.sh`, `scripts/run_topology.sh` | `tests/test_start_controller.py`, `tests/test_launchers.py`; guard duplicates and forward config | All six launcher tests pass in the current suite | Unit / shell behavior pass |

The standalone ZIP contains no separate assignment rubric defining distribution
ratios, maximum failover convergence loss, or QoS comparison thresholds. Those
acceptance details remain ambiguous and need confirmation from the assignment
owner before making broader guarantees.

### Latest regression fixes (2026-11-30)

- Congestion-route invalidation now tracks fresh utilization coverage for both
  directed egresses of every active fabric link. The initial coverage
  transition also invalidates cached fallback routes. Host ports are excluded;
  stale or missing fabric samples invalidate the route signature.
- Runtime-matrix convergence now requires six Ryu-connected switches and the
  expected directed-link count (18 normally; 16 for a single expected link
  outage), in addition to physical topology readiness and stable samples.
- Matrix restarts preserve the running controller's statistics and routing
  settings when restoring the original mode. The pairwise failover probe also
  waits for complete Ryu discovery before collecting results.
- Raw regression and syntax-check logs are saved in
  `evidence/phase9/20261130_regression_validation/`.
- Added a read-only `GET /topology/status` endpoint to expose connected
  switches, directed-link discovery, fresh utilization coverage, maximum
  utilization, and hybrid hysteresis state for live probes.
- Reworked the link-recovery probe to use the status API rather than requiring
  Ryu stdout to be redirected to a file. It warms up each directed host pair
  and measures three packets after stable convergence.
- Added `hybrid_hysteresis_probe.py` for live high/middle/low utilization
  phases, and `qos_enforcement_probe.py` for actual iperf2 receiver throughput,
  matching queue actions, and per-queue counter deltas.
- These new live probes were syntax-checked and unit-supported but were not
  executed against WSL in this package-preparation pass.

## Setup and startup

Run inside WSL2 Ubuntu with Mininet, Open vSwitch, Ryu 4.34, Python 3.9, and
`iperf` installed. Activate the environment that contains Ryu, then open two
terminals in this folder.

Terminal 1 (controller):

```bash
conda activate sdn-ryu
bash scripts/start_controller.sh
```

Optional DEBUG-level port-statistics logging:

```bash
SDN_RYU_VERBOSE=1 bash scripts/start_controller.sh
```

Terminal 2 (topology; requires sudo):

```bash
conda activate sdn-ryu
bash scripts/run_topology.sh
```

The topology script starts Mininet and opens its CLI. Wait for the startup
message and controller port readiness before generating traffic.

Select routing mode before starting the controller:

```bash
SDN_ROUTING_ALGORITHM=dijkstra bash scripts/start_controller.sh
SDN_ROUTING_ALGORITHM=ecmp bash scripts/start_controller.sh
SDN_ROUTING_ALGORITHM=congestion bash scripts/start_controller.sh
SDN_ROUTING_ALGORITHM=hybrid bash scripts/start_controller.sh
```

Do not run multiple controller instances on the same OpenFlow/REST ports.

## Useful live checks

At the Mininet CLI:

```text
nodes
net
links
pingall
h2 ping -c 3 10.0.0.8
sh ovs-ofctl -O OpenFlow13 dump-flows s2
sh ovs-ofctl -O OpenFlow13 dump-flows s5
```

Use `iperf` (not `iperf3`) if following the included WSL test instructions.
For congestion and hybrid experiments, wait for two fresh port-statistics
samples and confirm readiness before sending the test flow. Compare route logs
and flow tables before and after offered load. A successful connectivity ping
alone does not prove congestion-aware route adaptation.

The updated controller also provides a read-only runtime snapshot:

```bash
curl -s http://127.0.0.1:8080/topology/status | python -m json.tool
```

Focused probes (run at the Mininet CLI after starting the controller in the
required mode):

```text
# Congestion mode
py exec(open('scripts/congestion_reroute_probe.py').read(), dict(globals(), net=net))

# Hybrid mode
py exec(open('scripts/hybrid_hysteresis_probe.py').read(), dict(globals(), net=net))

# QoS enabled
py exec(open('scripts/qos_enforcement_probe.py').read(), dict(globals(), net=net))

# Disruptive: temporarily takes S1-S2 down, then restores it
py exec(open('scripts/phase9_link_recovery_probe.py').read(), dict(globals(), net=net))
```

The hybrid and QoS probes generate temporary traffic but do not restart the
controller, stop Mininet, or change links. The failover probe is disruptive
and must only be run after explicit approval of the S1-S2 outage. All new
probes require the updated controller source; restart Ryu deliberately after
installing this package so `/topology/status` is available.

Live probes that can modify topology or restart Ryu are under `scripts/`:

- `phase9_link_recovery_probe.py`: temporarily disables/restores S1-S2; run
  only when accepting a controlled link-failure experiment.
- `phase9_runtime_matrix.py`: restarts Ryu for routing/QoS variants and changes
  link state; run only after reviewing its cleanup behavior and accepting the
  disruption.
- `congestion_reroute_probe.py`: controlled congestion experiment; review
  script arguments and controller/topology state before use.

Run these only from the existing root Mininet CLI and do not run them during
other users' experiments. The link probe restores S1-S2 in a `finally` block,
but a cleanup path is not a substitute for verifying the final link state.

## Evidence locations

- Baseline and early live evidence: `evidence/phase9/20261120T173113Z/`
- Runtime matrix: `evidence/phase9/20261120T175449Z_runtime_matrix/`
- Link recovery probe snapshot: `evidence/phase9/20261120T183030Z_link_recovery_probe/`
- Full historical engineering notes: `README.md` and `FINAL_VALIDATION_PROGRESS.md`

## Remaining validation before claiming full completion

1. Run a current live ECMP probe and archive distinct flow tuples, selected
   paths, per-hop flow rules, and receiver success.
2. Measure packet loss during failover convergence if making transient-loss
   claims; the latest pairwise recovery probe measures only after convergence.
3. Verify Ryu/Mininet/OVS versions and perform a clean startup on the target
   Linux environment before handoff.

## Historical runtime note (2026-12-02)

A live read-only check found two Ryu processes sharing ports 6653 and 8080.
PID 6411 owns the six established OpenFlow switch sessions and reports
6 switches/9 physical links/18 directed links. PID 7707 has no switch sessions
and reports an empty topology. Requests to the shared REST port can reach
either process, explaining the intermittent empty /topology/status result.
This is a duplicate-process state issue, not a failure of switch registration
in the connected controller.

scripts/start_controller.sh now serializes project starts with flock and
refuses to start if either controller port is already listening. Regression
tests cover all guard paths. The launcher was run against the current listeners
and safely refused; neither Ryu process nor Mininet was stopped. Direct
ryu-manager launches bypass the guard. The existing duplicate should be
reconciled by the session owner when it is safe to stop the stale controller.
Full details and exact observations are saved in
evidence/phase9/20261202T1517Z_duplicate_ryu/observation.md.
