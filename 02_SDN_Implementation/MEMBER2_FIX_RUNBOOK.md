# Member 2 SDN handoff — December 3, 2026

This document originated with a standalone extracted package and has been
reconciled for the independent Git workspace described above. It is not the
repair overlay described in the legacy notes below. Do not run those legacy
commands against this project.

## Use this independent Git workspace

The active workspace is the Git checkout on branch
`member2-final-implementation`. Do not follow the legacy overlay workflow
below. The current implementation, setup instructions, and final validation
evidence are in this directory; `MEMBER_2_HANDOFF.md` is the current source of
truth.

- Controller dependencies are installed in an isolated Python 3.9.25
  environment. Install `requirements.txt` there, then run
  `python scripts/patch_ryu_eventlet_compat.py` and verify with
  `ryu-manager --version`. The version/source-checked adapter restores the
  Eventlet WSGI compatibility Ryu 4.34 expects. Do not apply it to system
  Python or another environment without reviewing the target environment.
- Final automated regression: 218 passed with 8 dependency deprecation
  warnings; focused live-probe tests: 6 passed. Compileall used an isolated
  cache under `/tmp`; `git diff --check` passed.
- Final live ECMP, failover, flow-expiry/emergency, and repeat-lifecycle
  results are recorded in `MEMBER_2_HANDOFF.md` and under
  `evidence/final_live/20261203T112027.955830Z_ecmp/`,
  `evidence/final_live/20261203T112127.686625Z_failover/`,
  `evidence/final_live/20261203T112423Z_flow_expiry_emergency/`, and
  `evidence/final_live/20261203T113744Z_repeat_lifecycle/`. Failover restored
  successfully but lost 7/176 packets; it is not lossless. Internal selector
  and congestion state was not directly exposed by the live API.
- The final lifecycle left OVS running and verified no project bridges,
  QoS/Queue rows, project processes, or listeners on 6653/8080. Do not run
  `mn -c` or broad process cleanup. Any future live link/QoS test needs its
  own controlled validation window and evidence capture.

Use the README Installation section for fresh environment setup and launcher
commands. The Windows ZIP instructions and external overlay workflow below
are historical and do not describe this Git workspace.

## Legacy external overlay notes (not included; do not follow)

The material below refers to a different package and historical checkout.
Its pinned commit, overlay installer, patch workflow, and `apply_fixes.py` are
not part of this standalone ZIP. It is retained only as provenance; it does
not describe the current project's installation or source state.

## Scope and baseline
This package applies to the existing `member2-completion` branch at commit
`311bb8f1dd63933e345d9706bbfa952d488ac17b`. It is an overlay, not a standalone
copy of the original repository. GitHub was readable through its connector but
archive download and git clone were unavailable in the packaging environment.
The installer clones the pinned source on your computer or copies a clean local
checkout at that commit. It never pushes to GitHub or modifies your original checkout.

Existing six-switch/eight-host topology, routing modules, emergency REST API,
classification, broadcast forest, OVS queues, failure handling and probes are retained.
The original branch reports 186 passing tests, not independently rerun here.

## Changes
- Normalize controller/topology capacity settings; reject conflicting or nonpositive values.
- Wait for three consecutive REST snapshots with six switches and 18 directed links
  before starting experiments instead of trusting a fixed sleep alone.
- Refuse to enter the CLI if enabled QoS setup fails.
- Apply a TBF rate cap to switch egress in QoS-disabled runs, so the baseline is not
  unlimited while the QoS-enabled run is shaped by OVS HTB. TBF and HTB are different
  schedulers; compare their results with that limitation. Do not run this on a shared network.
- Export actual saved probe metrics to CSV without filling in missing data.
- Preserve the existing duplicate-controller lock and port guard. The package does not
  automatically kill existing processes, manipulate a shared Mininet session or claim
  that live congestion, QoS or failover is now proven.

## 1. Build the fixed checkout (WSL Ubuntu)
Extract this ZIP. In its directory run:

```bash
python3 apply_fixes.py
cd member2-fixed/02_SDN_Implementation
```

If you already have a clean checkout at the pinned commit, you can instead use
`python3 apply_fixes.py --source /path/to/checkout`. The checkout will be copied.
If the source has advanced, use the pinned version rather than applying blindly.

## 2. Run regression tests
Activate the existing Python 3.9 Ryu environment (the project uses Ryu 4.34,
Mininet, OVS, iperf2, iproute2 and util-linux). The topology launcher uses system
Python with Mininet installed, whereas the controller uses the activated environment.

```bash
conda activate sdn-ryu
python -m pip install pytest
python -m pytest -q tests
python -m compileall -q controller topology scripts tests
bash -n scripts/start_controller.sh scripts/run_topology.sh
```

## 3. Resolve the duplicate controller safely
Before starting, run `sudo ss -ltnp '( sport = :6653 or sport = :8080 )'` and
`sudo ss -tnp state established '( sport = :6653 )'`. The saved December 2
observation found PID 6411 holding six sessions and PID 7707 holding none;
these are historical PIDs, not commands to kill now. Inspect current PID and
command using `ps -fp PID`. If this is your own session, exit Mininet and stop
both old controllers gracefully from their terminals (Ctrl-C). If one is stale,
only the session owner should terminate that verified process. Do not use
`pkill`, `killall`, or `mn -c` while another session is running. Check ports again.

## 4. Start a clean run
Terminal 1 (in the fixed SDN folder):
```bash
conda activate sdn-ryu
export SDN_DEFAULT_LINK_BPS=100000000 SDN_QOS_LINK_BPS=100000000 SDN_QOS_ENABLED=1
SDN_ROUTING_ALGORITHM=hybrid bash scripts/start_controller.sh
```
Terminal 2 (same folder):
```bash
export SDN_DEFAULT_LINK_BPS=100000000 SDN_QOS_LINK_BPS=100000000 SDN_QOS_ENABLED=1
bash scripts/run_topology.sh
```
Terminal 3:
```bash
curl -fsS http://127.0.0.1:8080/topology/status | python3 -m json.tool
curl -fsS http://127.0.0.1:8080/emergency/status
```
At the Mininet CLI: `nodes`, `net`, `links`, `pingall`. Require 6 switches,
18 directed fabric links and zero steady-state baseline loss before proceeding.
For other capacity values, also set compatible per-class queue min/max rates.

## 5. Live validation (dedicated lab only)
Execute one probe at a time at the Mininet prompt from the SDN folder.
For each mode change, exit Mininet and stop Ryu, then restart both in order.
Keep capacity and offered load identical across comparisons.

| Scenario | Controller mode | Mininet command |
|---|---|---|
| Hybrid thresholds | hybrid | `py exec(open('scripts/hybrid_hysteresis_probe.py').read(), dict(globals(), net=net))` |
| Congestion reroute | congestion | `py exec(open('scripts/congestion_reroute_probe.py').read(), dict(globals(), net=net))` |
| QoS enforcement | hybrid, QoS enabled | `py exec(open('scripts/qos_enforcement_probe.py').read(), dict(globals(), net=net))` |
| Link outage/recovery | hybrid | `py exec(open('scripts/phase9_link_recovery_probe.py').read(), dict(globals(), net=net))` |

The final test deliberately interrupts S1-S2 and restores it; only do this in
an isolated lab. Confirm link restoration with `links` and `pingall`. Its
existing probe measures steady state after convergence, not transient loss.
For the QoS-disabled baseline set `SDN_QOS_ENABLED=0` in BOTH terminals before
starting. The existing QoS enforcement probe expects enabled queues; do not
run it unchanged as a QoS-off measurement. Use matched iperf2 traffic scenarios
and capture receiver rates/loss, with the same duration, routes and offered load.
The existing runtime matrix is disruptive and can bypass the modified launchers;
review its restart/capacity behavior before using it for comparisons.

```bash
python scripts/export_member2_evidence.py
```
Output: `experiments/results/recorded_metrics.csv`. JSON evidence remains intact.
The export is a long-form index of recorded fields, including historical failures;
filter by experiment/date and metric before graphing. It does not certify a pass.

## 6. Acceptance / remaining work
- Verify actual congestion reroute from before/after flow tables and fresh utilization.
- Demonstrate hybrid entry at >=70%, retention at 60%, exit below 60%.
- Compare class receiver throughput and loss with QoS on/off under identical load;
  verify queue counters and errors, not just DSCP or flow priority.
- Check failover after convergence and separately measure transition outage time/loss.
- Confirm Wireshark captures on actual interfaces; VLAN tagging is not claimed.
- Delay/loss are not currently routing-cost inputs; utilization-based routing is retained.
- The provided CSV export does not invent route computation timings or missing metrics.
- No live Mininet or Ryu integration test was performed on this overlay here.
