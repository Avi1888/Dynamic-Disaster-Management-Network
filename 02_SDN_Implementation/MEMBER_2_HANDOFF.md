# Member 2 Handoff

## Current handoff status (2026-11-30)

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
Queue actions and counters have live evidence. End-to-end bandwidth guarantees
have not been proven by a controlled throughput comparison.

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
| Automated regression tests | **PASS** | Fresh package-preparation run on Windows Python 3.12.10: 152 passed. |
| Python syntax | **PASS** | AST parsing against Python 3.9 grammar for 39 Python files. |
| Shell launchers | **PASS** | `bash -n` on both launcher scripts. |
| Dijkstra live forwarding | **PASS** | Earlier runtime matrix recorded 0% ping loss and installed forwarding flows. |
| ECMP live path diversity | **PASS (observed)** | Two separate H2-to-Srv2 UDP flows selected different equal-cost paths. This is per-flow diversity, not simultaneous balancing; raw follow-up output is not yet archived. |
| Congestion live forwarding | **PARTIAL** | Congestion mode selected; H2-to-Srv2 forwarding verified on S2 and S5 via S2-S5-S6. No traffic-induced route change proven. |
| Hybrid live threshold transitions | **NOT TESTED** | Unit tests cover threshold and hysteresis; no controlled live 70% entry / 60% exit capture. |
| Emergency priority | **PASS** | Prior live REST ON/OFF and exact UDP/5001 flow evidence, DSCP 46, queue 1. |
| QoS queue actions/counters | **PASS** | Queue configuration, `set_queue` actions and counter increments observed. |
| QoS bandwidth enforcement | **NOT TESTED** | No valid controlled enabled/disabled throughput comparison. |
| Link failure/recovery | **FAIL / NOT VERIFIED** | Older matrix measured 28.57% loss while S1-S2 was down and 10.71% after restoration. Updated API-based pairwise probe is not yet run. |

### Fresh automated validation in this package

Executed from `02_SDN_Implementation` on Windows Python 3.12.10:

```bash
python -m pytest -q tests
```

Result: `152 passed`.

Additional checks:

```bash
python -m compileall -q controller topology scripts tests
bash -n scripts/start_controller.sh
bash -n scripts/run_topology.sh
```

All passed. Syntax was also checked against Python 3.9 grammar. A prior
coverage run reported 45% aggregate statement/branch coverage
across controller and topology modules. Pure helper modules have substantially
higher coverage; the Ryu application and Mininet topology entry point remain
lightly exercised by unit tests. The package validation environment does not
represent the target WSL Python 3.9.25 runtime. No live integration test was
run as part of this package update.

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

## Remaining live validation before claiming full completion

1. Archive raw logs/flow dumps for the observed ECMP path-diversity run.
2. Demonstrate congestion-driven route change under controlled offered load,
   with fresh utilization samples and before/after per-hop flow tables.
3. Demonstrate hybrid entering congestion mode at/above 70% and exiting below
   60%, with the selected algorithm and utilization captured.
4. Re-run S1-S2 failover with stable topology and pairwise pings before, during,
   and after the outage; do not claim lossless failover unless measured.
5. Run a controlled QoS-enabled versus QoS-disabled throughput comparison if
   making bandwidth-enforcement claims.
6. Verify the live environment's Ryu/Mininet/OVS versions and perform a clean
   startup on the target machine.

## Current runtime note (2026-12-02)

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
