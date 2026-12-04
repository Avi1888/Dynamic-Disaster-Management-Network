# Member 2 Handoff

## Test-version reconciliation (2026-12-04)

The historical 218-passed report used Eventlet 0.30.2, while `requirements.txt` pins Eventlet 0.40.4. The report is retained as historical evidence and does not verify the pinned dependency set. In the final integration environment (Windows Python 3.13.6, pytest 9.2.0), the full suite stopped during collection with two errors because Eventlet was missing; Ryu was also absent. The remaining 196 collected tests passed, including 8 unittest subtests, when the two importing modules were excluded. No current full-suite pass is claimed. Existing raw test/evidence files were preserved.

## Current handoff status (2026-12-03)

**Implementation, automated regression, and the documented final controlled
live-validation stages are complete and ready for handoff.** This does not mean
failover is lossless or that internal FlowPathSelector/congestion state was
directly inspected live. Remaining evidence limitations are listed below. The Member 1 capture procedure
is in `MEMBER1_WIRESHARK_HANDOFF.md`. Genuine project PCAP captures and a
Member 1 handover bundle are present, including packet counts and SHA-256 hashes.
Switch-side interface names are recorded in saved startup logs. This handoff is the current source
of truth; older dated records in `README.md` and `FINAL_VALIDATION_PROGRESS.md`
remain historical engineering evidence.

Status vocabulary:
- **PASS**: supported by implementation and relevant test/live evidence.
- **PARTIAL**: implemented, but required live behavior is not fully proven.
- **FAIL / NOT VERIFIED**: available evidence shows failure or is insufficient
  to establish success.
- **NOT TESTED**: no conclusive test evidence is available.

## Software maintenance update (2026-12-03)

- Normal learned flows use `OFPFF_SEND_FLOW_REM` with their 300-second idle
  timeout. The handler correlates by normal cookie, table, switch, priority,
  and exact match; it retires the record, ECMP assignment, and congestion path,
  then deletes any remaining exact per-hop normal rules. Emergency-cookie,
  unknown, duplicate, and already-invalidated removals are ignored safely.
- `requirements.txt` now pins Ryu 4.34 and Eventlet 0.40.4. Since Ryu 4.34
  imports Eventlet's removed `ALREADY_HANDLED` symbol, run
  `python scripts/patch_ryu_eventlet_compat.py` after installing requirements.
  The adapter is version/source checked and idempotent. An isolated Python
  3.9.25 install, Ryu imports, version CLI, and in-process WSGI-local response
  check passed. The existing project venv was not changed.
- Automated regression: **218 passed, 8 dependency deprecation warnings** on
  WSL Python 3.9.25. Focused live-probe regression tests: **6 passed**.
  Compileall passed with an isolated `/tmp` bytecode cache;
  `git diff --check` passed. Root-owned cache files from the default compile
  attempt were left untouched. Controlled live validation is recorded below;
  this does not claim lossless failover or direct live inspection of internal
  selector state.
- Eventlet is in maintenance mode; Eventlet 0.40.4 is above the fixed version
  for CVE-2023-29483. Ryu 4.34 remains an older framework. The compatibility
  check does not establish controller behavior on a live network.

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
| Automated regression tests | **PASS** | Dec. 3 WSL Python 3.9.25 run: 218 passed, 8 dependency deprecation warnings; focused probe regressions: 6 passed. |
| Normal flow expiry cleanup | **PASS (live event plus regression)** | Live H2-to-Srv2 normal flow expired and its matching S2 rule disappeared; the priority-300 emergency rule remained after expiry and disappeared after emergency OFF. Internal selector/congestion dictionaries were not directly exposed; cleanup has focused regression coverage. |
| Reproducible Ryu/Eventlet setup | **PASS (isolated install)** | Fresh disposable Python 3.9.25 venv installed requirements, explicit adapter, Ryu import/version CLI, and Eventlet WSGI-local response check passed. Existing project venv untouched. |
| Python and JSON syntax | **PASS** | AST parse of all 56 Python files; all 83 JSON files parsed successfully. |
| Shell launchers | **PASS** | All six launcher behavior tests passed under Git Bash. |
| Dijkstra live forwarding | **HISTORICAL PASS** | Earlier runtime matrix recorded baseline forwarding; not rerun for this handoff update. |
| ECMP live path diversity | **PASS for tested flows** | Live probe: 10/10 TCP and 10/10 UDP succeeded; TCP succeeded on first attempts. Each protocol split 5/5 across S2-S4-S6 and S2-S5-S6 with consistent per-hop forwarding and increasing counters. `evidence/final_live/20261203T112027.955830Z_ecmp/` |
| Congestion live rerouting | **PASS (Dec. 2 probe)** | Route changed from S2-S4-S6 to S2-S5-S6 under offered load; see `evidence/phase9/20261202T192526136631Z_congestion_reroute/`. |
| Hybrid live hysteresis | **PASS (Dec. 2 probe)** | Entry, middle-band persistence, and exit phases passed; see `evidence/phase9/20261202T192057347085Z_hybrid_hysteresis_probe/`. |
| Emergency priority | **PASS for tested flow** | Saved REST and flow evidence for R1-to-H1 UDP/5001, priority 300, DSCP 46, queue 1. |
| QoS configured throughput | **PASS for tested load** | Each class exceeded configured minima, with queue counter increases and zero queue errors; see `evidence/phase9/20261202T175517Z_qos_enforcement_probe/`. Not a universal guarantee. |
| Link failure/recovery | **PASS for convergence/restoration; loss observed** | Dec. 3 continuous probe: down convergence 4.058 s, restore convergence 4.073 s; 176 sent, 169 received, 7 lost (3.97727% total; estimated fault-window 3/91). Not lossless. `evidence/final_live/20261203T112127.686625Z_failover/` |

### Historical package-preparation validation (Windows Python 3.12.10)

This subsection records the earlier Windows package audit only; its counts and
"no live test" statements do not describe the later final controlled run below.
The latest results are in "Final controlled live-validation record
(2026-12-03)".

Executed from `02_SDN_Implementation` on Windows Python 3.12.10 with
`TEMP`, `TMP`, and `TMPDIR` set to the dedicated external directory
`%USERPROFILE%\sdn-member2-test-temp`:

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
represent the target WSL Python 3.9.25 runtime. The package-preparation audit
did not run live integration tests; the separate controlled Dec. 3 results
are summarized in the current validation table and final live-validation
record below.

## Acceptance traceability

| Requirement | Implementation | Test / expected result | Latest actual result and evidence | Status |
|---|---|---|---|---|
| Six-switch, eight-host OpenFlow 1.3 topology | `topology/disaster_topology.py`, `controller/fabric.py` | `tests/test_fabric.py`; 6 switches, 9 physical / 18 directed links | Live Mininet nodes/net/links/dump output supplied in the conversation verified all 8 host IP/interface mappings, all 9 inter-switch endpoint pairs, and OK OK status on all 9 links. Controller endpoint: 127.0.0.1:6653. Full mapping is in `MEMBER1_WIRESHARK_HANDOFF.md`; no local transcript exists. | Implemented; live CLI mapping verified |
| Dijkstra routing | `controller/routing.py`, controller `_route_from_switch` | `tests/test_dijkstra.py`; shortest path and correct port rules | Earlier runtime matrix records zero-loss baseline forwarding | Historical live pass |
| ECMP flow distribution | `controller/routing.py`, `FlowPathSelector` | `tests/test_ecmp.py`, `tests/test_fabric.py`; distinct flows use equal-cost paths consistently | Live probe: 10 TCP + 10 UDP; both protocols split 5/5 over S2-S4-S6 and S2-S5-S6; per-hop consistency and counter increases. `evidence/final_live/20261203T112027.955830Z_ecmp/` | PASS for tested flows |
| Congestion detection and reroute | `controller/congestion.py`, controller `_route_from_switch` | `scripts/congestion_reroute_probe.py`; measured load triggers alternate route | Dec. 2 probe changed S2-S4-S6 to S2-S5-S6; raw JSON and flow dumps in `20261202T192526136631Z_congestion_reroute/` | Live pass for tested load |
| Hybrid mode and hysteresis | `controller/hybrid.py`, controller `_route_from_switch` | `tests/test_hybrid.py`; live thresholds at 70%, persistence near 60%, exit below 60% | Dec. 2 probe passed entry, middle, and exit phases in `20261202T192057347085Z_hybrid_hysteresis_probe/` | Live pass for tested phases |
| Emergency traffic | Controller emergency rules and REST controller | Emergency tests; ON/OFF and exact UDP/5001 flow with priority 300, DSCP 46, queue 1 | Saved REST and flow evidence under `evidence/` and `evidence/phase9/20261120T173113Z/` | Pass for tested flow |
| QoS queues and classification | `controller/qos.py`, `scripts/configure_ovs_qos.py` | QoS tests; correct queues/actions and measured class throughput | Dec. 2 concurrent-load probe passed all configured minima with zero queue errors in `20261202T175517Z_qos_enforcement_probe/` | Live pass for tested scenario |
| Link failure and recovery | `controller/failures.py`, link / port event handlers | Failover tests plus continuous traffic across controlled outage/restoration | Dec. 3: 4.058 s down convergence; 4.073 s restoration convergence; 176 sent / 169 received / 7 lost; fault-window estimate 3/91. `evidence/final_live/20261203T112127.686625Z_failover/` | Convergence/restoration pass; not lossless |
| Broadcast and STP | `controller/broadcast.py`, `topology/stp.py` | `tests/test_broadcast.py`, `tests/test_topology_stp.py`; loop-free controller tree | Unit tests pass; saved topology observations exist; no new live test in this audit | Implemented; unit tested |
| REST topology/status endpoints | `EmergencyRestController` | `tests/test_routing_diagnostics.py`; expected status fields and responses | Saved live probe JSON includes `/topology/status` responses | Pass for observed responses |
| Startup checks and launchers | `scripts/start_controller.sh`, `scripts/run_topology.sh` | `tests/test_start_controller.py`, `tests/test_launchers.py`; guard duplicates and forward config | All six launcher tests pass in the current suite | Unit / shell behavior pass |
| Wireshark/PCAP prerequisite | **PARTIAL** | Live Mininet CLI output supplied in the conversation verified all eight host IP/interface mappings and nine inter-switch endpoint pairs; all nine inter-switch links reported OK OK, as did the two server links. No local transcript or project PCAP is included. Member 1 owns captures and analysis; see `MEMBER1_WIRESHARK_HANDOFF.md`. |
| Repeat startup/shutdown | Controller/topology launchers and owned QoS cleanup | Two controlled start/normal-stop cycles; verify ports, project processes, bridges, QoS, and Queue rows | Two cycles completed; second reached 6 switches/18 directed links; ports 6653/8080 free and project resources absent after both shutdowns. OVS service remained running. `evidence/final_live/20261203T113744Z_repeat_lifecycle/` | PASS for tested cycles |
| Normal learned-flow expiry | `EmergencySDNController._add_flow`, `flow_removed_handler` | `tests/test_flow_expiry.py`; retire normal controller/ECMP/congestion state and exact per-hop rules | Live H2-to-Srv2 expiry logged and matching normal S2 rule absent; emergency priority-300 rule remained, then disappeared after OFF. Internal state retirement is directly asserted by tests, not exposed via live API. `evidence/final_live/20261203T112423Z_flow_expiry_emergency/` | PASS with stated inspection limitation |

The assignment materials reviewed for this implementation do not define
distribution ratios, maximum failover convergence loss, or QoS comparison
thresholds. Those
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

Run inside WSL2 Ubuntu with Mininet, Open vSwitch, Python 3.9, and `iperf`
installed. In a fresh isolated controller environment, install and prepare
Ryu before starting it:

```bash
python -m pip install -r requirements.txt
python scripts/patch_ryu_eventlet_compat.py
ryu-manager --version
```

The adapter modifies only the installed Ryu 4.34 WSGI module in that
environment. See the README Installation section for the compatibility
boundary, Eventlet maintenance/security limitation, and fresh-environment
procedure. Activate the prepared environment, then open two terminals in this
folder.

Terminal 1 (controller):

```bash
conda activate sdn-ryu-final-validation-20261203
bash scripts/start_controller.sh
```

Optional DEBUG-level port-statistics logging:

```bash
SDN_RYU_VERBOSE=1 bash scripts/start_controller.sh
```

Terminal 2 (topology; requires sudo; uses system Python/Mininet):

```bash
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

## Validation status

The final controlled live-validation record below supersedes the earlier remaining-validation checklist. See its results and explicit limitation regarding direct live inspection of internal controller state.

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

## Final controlled live-validation record (2026-12-03)

Environment: Ubuntu WSL 2, Python 3.9.25 in a dedicated isolated
environment, Ryu 4.34,
Mininet 2.3.0, Open vSwitch 3.7.1. The existing Eventlet compatibility
adapter was used. Ryu emitted the known warning about one RLock not being
greened; the controller initialized and served its API successfully.

Automated validation:
- Focused live-probe regression tests: 6 passed.
- Full suite: 218 passed, 8 dependency deprecation warnings.
- Python compileall: passed using an isolated `PYTHONPYCACHEPREFIX` under
  `/tmp`. The initial default compileall attempt could not write two
  root-owned topology cache files; those files were left untouched.
- `git diff --check`: passed.

ECMP live validation: PASS. The corrected probe verified 10/10 TCP and
10/10 UDP client processes. All TCP connections connected on the first
attempt. Both protocols distributed five flows over S2-S4-S6 and five over
S2-S5-S6. Per-flow forwarding was consistent across S2, the selected
middle switch, and S6 in both samples, and packet counters increased.
Evidence: `evidence/final_live/20261203T112027.955830Z_ecmp/`.

Failover live validation: PASS for convergence and link restoration. S1-S2
was restored. Down convergence was 4.058 s, restore convergence 4.073 s, and
the down-to-restore interval was 9.155 s. Continuous ping reported 176 sent,
169 received, 7 lost, 0 errors, and 3.97727% total packet loss. The estimated
failure-window loss was 3/91 (3 packets); the silence interval across the
fault was 9.484 s and first reply followed restoration by 0.255 s. This was
not lossless failover.
Evidence: `evidence/final_live/20261203T112127.686625Z_failover/`.

Flow expiry and emergency protection:
- With emergency mode ON, a normal H2-to-Srv2 ICMP flow was installed with
  idle_timeout=300. The controller later logged
  `Retired expired normal flow` for the flow key and path (2, 5, 6), and the
  matching normal rule was absent from the subsequent S2 dump.
- The priority-300 emergency UDP rule remained present after that expiry,
  with one packet counted; emergency mode was then switched OFF and the
  emergency-cookie rule disappeared from the final dumps.
- The controller logged ignored unknown/duplicate FlowRemoved events without
  an observed controller exception. Focused automated tests directly verify
  that duplicate/unknown events are no-ops, the FlowPathSelector assignment
  and path-load counter are retired, congestion-path state is removed, and
  emergency-cookie events cannot retire normal-flow state.
- The live status API does not expose the controller's internal selector or
  congestion dictionaries, so their live in-memory values were not directly
  queried; their retirement is covered by the handler's live event/log plus
  the direct regression assertions.
- The initial emergency activation attempt correctly refused because R1/H1
  had not yet been learned. After the documented host-discovery pingall, mode
  activation succeeded. That pingall received 51/56 packets (8% dropped);
  this was discovery traffic, not a zero-loss connectivity result.
Evidence: `evidence/final_live/20261203T112423Z_flow_expiry_emergency/`,
including before/after switch dumps, controller expiry-event excerpts,
emergency mode responses, and the observed emergency flow after expiry.

Repeat startup/shutdown: two controlled controller/topology cycles completed.
The repeat startup reached ECMP mode with six connected switches and 18
directed links. Both topologies exited normally and both controllers stopped
gracefully. After each shutdown, ports 6653/8080 were free, no project
controller/topology processes remained, and OVS had no project bridges, QoS
rows, or Queue rows. The OVS service itself was left running.
Evidence: `evidence/final_live/20261203T111906Z_ecmp_final/` and
`evidence/final_live/20261203T113744Z_repeat_lifecycle/`.

Final quality evidence:
`evidence/final_live/20261203T114119Z_final_quality/`.

Failed intermediate attempts are retained unchanged, including
`20261203T105641.530007Z_ecmp` (buffered readiness), the earlier
`20261203T110208.026658Z_ecmp` probe-parser failure, and the prior original
ECMP/failover evidence directories. They are not marked as passing runs.

### Changes from the live-validation execution

That controlled validation session changed `scripts/ecmp_live_probe.py`,
`tests/test_live_probe_fixes.py`, and this handoff record. Earlier worktree
changes in the controller, README, requirements, tests, probe scripts, and
evidence were preserved. No controller source was changed during that live
validation session. No commits or pushes were made.

### Final documentation reconciliation (2026-12-03)

The current summary and acceptance results in this handoff and README were
reconciled against the saved final evidence. Historical progress and runbook
sections were labeled as historical, and setup examples were made portable.
This reconciliation changed documentation only; the saved 218-test, compile,
and diff-check results remain the latest code validation evidence.

## Final Member 2 PCAP and evidence update (2026-12-03)

The fresh packet-capture archive is
`evidence/member2_fresh_20261203T182134Z/`.
It contains genuine, packet-bearing PCAPs for normal traffic, emergency traffic,
ECMP, link failure/recovery, hybrid routing, QoS enabled, and QoS disabled.
All packet-bearing captures were validated by `tcpdump -r`.

### Scenario status

- **Normal:** PASS, 20 packets.
- **Emergency:** PARTIAL: 4460 UDP packets and DSCP evidence exist; the fresh
  orchestrator did not confirm a queue-1 counter delta.
- **ECMP:** PASS. A fresh 10 TCP / 10 UDP run split flows across
  `s2-s4-s6` and `s2-s5-s6`; per-hop rules and counters were consistent.
- **Congestion rerouting:** NOT DEMONSTRATED. The probe stopped with
  `OVS QoS is not configured on s2-eth3`, before an actual offered load.
- **Link failure/recovery:** PASS for transient loss measurement. 177 pings
  transmitted, 173 received, 4 lost; down convergence 4.046 s, restore 4.061 s,
  down-to-restore 9.153 s, first reply 0.516 s after restore.
- **Hybrid:** PASS for the separate probe run; the capture archive contains a
  packet-bearing hybrid capture.
- **QoS enabled/disabled:** packet captures are present. Enabled throughput
  queue enforcement was not freshly proven after the final archive run.

The fresh congestion capture files were 24-byte empty PCAP shells and were
removed. The original packet-bearing congestion capture remains
`evidence/member1_pcap_captures_20261203_153800/congestion_rerouting.pcap`;
it does not prove rerouting.

The exact environment and handoff index are in
`evidence/member2_fresh_20261203T182134Z/HANDOFF_MANIFEST.md`.

## Final repaired status (2026-12-03 18:59 UTC)

### Congestion rerouting — PASS

Root cause: the direct fresh topology wrapper recreated Mininet bridges without
running `scripts/configure_ovs_qos.py`; the congestion probe then correctly
failed because `s2-eth3` had no OVS QoS row. The wrapper and probe now apply
QoS to every switch data port after topology creation.

Measured evidence:

- Baseline route: `s2-s5-s6`, S2 port 4
- Loaded route: `s2-s5-s6` before the post-load probe
- Post-congestion route: `s2-s4-s6`, S2 port 3
- Baseline utilization: 0.00000832
- Loaded utilization: 0.86346675
- Loaded TX delta: 53,968,056 bytes / 5 seconds
- Post-reroute utilization: 0.86303084
- Offered UDP load: 80 Mbps for 40 seconds from H2 to Srv1

Evidence:

- `evidence/member2_final_repair_20261203T185019Z/`
- `evidence/phase9/20261203T185033501915Z_congestion_reroute/congestion_reroute_results.json`

### Emergency — PASS

The R1→H1 UDP/5001 capture was revalidated with R1/H1 host learning, emergency
mode ON, and live QoS. The packet capture has 4460 packets; the S1 flow has
priority 300 and `set_queue:1`; verbose tcpdump verifies DSCP 46; queue 1
records 60282 packets / 91146384 bytes with zero errors.

Evidence:

- `evidence/member2_final_repair_20261203T185930Z/emergency_traffic.pcap`
- `evidence/member2_final_repair_20261203T185930Z/emergency_s1_flows.txt`
- `evidence/member2_final_repair_20261203T185930Z/emergency_queue_before.txt`
- `evidence/member2_final_repair_20261203T185930Z/emergency_queue_after.txt`
- `evidence/member2_final_repair_20261203T185930Z/emergency_dscp_verbose.txt`

### QoS enabled — PASS

The fresh QoS probe passed:

| Class | Queue | Receiver | Packet delta | Errors |
|---|---:|---:|---:|---:|
| Emergency | 1 | 35.4 Mbps | 60282 | 0 |
| Rescue | 2 | 41.9 Mbps | 71263 | 0 |
| Public | 3 | 19.8 Mbps | 33658 | 0 |

Evidence:

- `evidence/phase9/20261203T185951Z_qos_enforcement_probe/qos_enforcement_results.json`
- `evidence/member2_final_repair_20261203T185930Z/qos_results.json`

### Final repair handoff

Use `evidence/member2_final_repair_20261203T185930Z/HANDOFF_MANIFEST.md`
as the final repaired status index. The Dijkstra/QoS controller was restored
after the experiment and REST is available; the topology and traffic processes
were stopped.

## Final closeout (2026-12-03 19:26 UTC)

Member 1 handover:
`evidence/member1_handover_20261203T192611Z/`

### Verified status

- **ECMP:** PASS. A fresh 20-flow run demonstrated both
  `s2-s4-s6` and `s2-s5-s6` for TCP and UDP.
- **Clean startup:** PASS. The target Ryu/Mininet cycle discovered 6 switches,
  9 physical links, 18 directed links, Dijkstra routing, and QoS. After host
  learning, pingall reached 56/56 with 0% loss; topology shutdown completed.
- **Topology diagram:** PASS. PNG, SVG, and editable DOT are included.
- **Failover transient loss:** PASS for measured sequence-gap evidence.
  Overall: 177 sent, 173 received, 4 lost. Estimated transition window:
  4 lost / 91 sent, 9.692 s silence, first reply 0.516 s after restore.
- **Member 1 PCAP handover:** PASS. Eight genuine packet-bearing PCAPs with
  SHA-256 hashes and supporting JSON/log files are delivered.

### Handover PCAP inventory

| Capture | Packets | Status |
|---|---:|---|
| normal_traffic.pcap | 20 | PASS |
| emergency_traffic.pcap | 4460 | PASS |
| ecmp.pcap | 86966 | PASS |
| congestion_rerouting.pcap | 372 | PASS |
| link_failure_recovery.pcap | 340 | PASS |
| hybrid_routing.pcap | 201633 | PASS |
| qos_enabled.pcap | 213637 | PASS |
| qos_disabled.pcap | 165264 | PASS |

Supporting evidence:

- Startup: `evidence/closeout_startup_20261203T192344Z/`
- ECMP: `evidence/final_live/20261203T182256.981364Z_ecmp/`
- Failover: `evidence/final_live/20261203T182201.040321Z_failover/`
- Congestion: `evidence/phase9/20261203T185033501915Z_congestion_reroute/`
- QoS: `evidence/phase9/20261203T185951Z_qos_enforcement_probe/`

Topology assets are in the handover's `supporting/` directory. Member 1 remains
responsible for Wireshark/TShark analysis, CSVs, screenshots, observations,
and the final report.
