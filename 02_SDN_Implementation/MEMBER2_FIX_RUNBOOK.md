# Member 2 SDN standalone handoff — December 3, 2026

This ZIP contains a standalone extracted project at `02_SDN_Implementation`.
It is not the repair overlay described in the legacy notes below. The overlay's
`apply_fixes.py`, pinned source checkout, and `member2-fixed` output directory
are not included. Do not run those legacy commands against this project.

## Use this standalone implementation

1. Keep this folder separate from both older GitHub branches. This project is
   not a Git repository; do not initialize or connect it during review.
2. For the offline regression suite on Windows, open PowerShell in
   `02_SDN_Implementation` and run:

   ```powershell
   $testTemp = Join-Path $env:USERPROFILE 'sdn-member2-test-temp'
   New-Item -ItemType Directory -Force -Path $testTemp | Out-Null
   $env:TEMP = $testTemp
   $env:TMP = $testTemp
   $env:TMPDIR = $testTemp
   python -B -m pytest -p no:cacheprovider -q tests
   ```

   Git for Windows Bash is required for the launcher tests. The tests select
   `C:\Program Files\Git\bin\bash.exe` when available. The verified run used
   Python 3.12.10 and passed 201 tests.
3. Live operation requires the documented Linux/WSL environment: Python 3.9,
   Ryu 4.34, Mininet, Open vSwitch, iperf2, `ss`, and `flock`. See the setup
   section in `README.md`; `requirements.txt` pins Ryu only.
4. Use separate Linux terminals in this directory. Start the controller with
   `SDN_ROUTING_ALGORITHM=dijkstra bash scripts/start_controller.sh`, then
   start the topology with `bash scripts/run_topology.sh`. The topology
   launcher uses sudo and changes local OVS/network state; first verify this is
   a disposable, idle environment and that ports 6653 and 8080 are free.
5. Confirm six connected switches and 18 directed links using
   `curl -fsS http://127.0.0.1:8080/topology/status`. Do not run the live
   congestion, hybrid, QoS, or link-recovery probes against a shared network.
   The link-recovery probe deliberately takes S1-S2 down temporarily.
6. The Dec. 2 live probe evidence is already in `evidence/phase9/`. A fresh
   ECMP live run remains pending; see `MEMBER_2_HANDOFF.md` and the ECMP
   instructions in `README.md` for the flow diversity procedure.
7. For a later handoff to Member 1, review this standalone folder first, then
   place it on a separate third branch only after the repository and branch
   target are explicitly agreed. This runbook performs no Git operations.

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
