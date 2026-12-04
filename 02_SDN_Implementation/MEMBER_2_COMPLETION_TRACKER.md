# Member 2 Completion Tracker

> Historical tracker from the standalone ZIP follow-up. For the current Git
> workspace and final 2026-12-03 status, use `MEMBER_2_HANDOFF.md`. Older
> baseline counts and pending items below are retained as historical records.

Inspection date: 2026-12-03 (standalone ZIP follow-up)

The Linux repository, branch, and commit below describe an earlier checkout
used to prepare this tracker. They do not identify the current standalone ZIP,
which has no Git metadata.

Historical repository: `$HOME/SDN-Clean-Replacement/SDN-Push-Workspace`

Branch: `member2-completion`

HEAD: `938acdebbe3a2778e22d7f6428edf0370da8df85`

Working tree before this tracker was created: clean. No branch, reset, push, or
force-push operation was performed. No implementation file was changed during
this inspection.

The dated issue notes below are historical implementation records. For the
current standalone ZIP status, test results, evidence, and remaining work, use
the Dec. 3 sections in `MEMBER_2_HANDOFF.md` and `FINAL_VALIDATION_PROGRESS.md`.

## Sources reviewed

- `MEMBER_2_HANDOFF.md`
- `FINAL_VALIDATION_PROGRESS.md`
- `README.md`
- `test_results.txt`
- `controller/`, `topology/`, `scripts/`, and `tests/`
- Latest saved test/syntax artifacts under `evidence/phase9/20261130_*`

## Current test baseline

The saved results are not all from the same interpreter, so they should not be
merged into one claim:

| Artifact | Result | Interpreter / limitation |
|---|---:|---|
| `evidence/phase9/20261130_probe_preparation/pytest.txt` | 152 passed, 2 subtests passed | Linux Python 3.13.5 artifact |
| `test_results.txt` | 152 passed, 2 subtests passed | Linux Python 3.13.5 artifact |
| `MEMBER_2_HANDOFF.md` | 152 passed | Claims Windows Python 3.12.10 |
| `evidence/phase9/20261130_regression_validation/pytest.txt` | 144 passed | Earlier 2026-11-30 regression snapshot |
| `evidence/phase9/20261130_probe_preparation/syntax_checks.txt` | PASS | Python compile, Python 3.9 grammar, both shell launchers |

During this inspection, `pytest` was not installed in the available base Python
3.14.9 environment or the `sdn-ryu` Python 3.9.25 environment. Therefore the
suite was not rerun here. The local checks that could run did pass:

- `python3 -m compileall -q controller topology scripts tests`: PASS
- `bash -n scripts/start_controller.sh`: PASS
- `bash -n scripts/run_topology.sh`: PASS
- `git diff --check`: PASS

### Implementation run — 2026-12-02

After the five fixes below were implemented, the full suite was run without
installing packages:

| Interpreter | Command | Result |
|---|---|---:|
| Base Python 3.14.9 | `python3 -m unittest discover -s tests` | **183 tests pass** |
| `sdn-ryu` Python 3.9.25 | `$HOME/miniconda3/envs/sdn-ryu/bin/python -m unittest discover -s tests` | **183 tests pass** |
| Base Python 3.14.9 | `python3 -m compileall -q controller topology scripts tests` | PASS |
| Base shell | `bash -n scripts/run_topology.sh && bash -n scripts/start_controller.sh` | PASS |
| Git | `git diff --check` | PASS |

`pytest` is still unavailable in both interpreters, so `unittest` was used.
One pre-existing REST test assertion was normalized to accept Ryu's
`"200 OK"` status representation in addition to integer `200`; this was an
environment sensitivity, not a routing behavior change.

The target live environment remains WSL2 Ubuntu with Mininet, Open vSwitch,
Ryu 4.34, Python 3.9, and iperf2.

## Issue status summary

| # | Issue | Status | Main reason |
|---:|---|---|---|
| 1 | QoS-disabled DSCP marking | **FIXED (unit-verified)** | `_forward_actions` now marks DSCP only when QoS is enabled; disabled actions are output-only. |
| 2 | OVS QoS/queue cleanup | **IMPLEMENTED (mock-verified)** | Added owned-row `--cleanup`, stale `--sweep`, configured-port teardown, and topology cleanup before `net.stop()`. |
| 3 | Hybrid routing utilisation measurement | **IMPLEMENTED (unit-verified)** | Hybrid entry/exit now uses candidate path utilisation; unrelated hot links no longer trigger congestion state. |
| 4 | QoS probe queue-error validation | **IMPLEMENTED (unit-verified)** | Nonzero error deltas, missing/failed captures, and counter resets now fail validation and are recorded in JSON. |
| 5 | STP startup-wait forwarding through sudo | **FIXED (shell-test verified)** | `run_topology.sh` forwards `SDN_STP_STARTUP_WAIT` through `sudo env` and rejects invalid values. |

All five issues have code and unit/mock/shell coverage. Live Mininet/OVS checks
listed in each section still require the target WSL environment and are not
claimed here.

---

## 1. QoS-disabled DSCP marking — FIXED (unit-verified)

### Current behaviour

`EmergencySDNController._forward_actions()` always passes `mark_dscp=True`:

- `controller/emergency_controller.py:439-461`
- `controller/qos.py:89-99` — `build_forward_actions()` adds
  `OFPActionSetField(ip_dscp=...)` whenever `mark_dscp` is true, independent of
  `queue_enabled`.

The controller disables `set_queue` when QoS is off, but still installs the DSCP
set-field action. This contradicts the documented contract:

- `README.md:347-348`: disabling setup and controller queue/DSCP actions together
  with `SDN_QOS_ENABLED=0`.
- `README.md:373-375`: with QoS disabled, forwarding uses ordinary output
  actions without DSCP/queue actions.

The existing unit test currently codifies the opposite behaviour:

- `tests/test_qos.py:97-102`,
  `test_queue_disabled_keeps_dscp_classification_without_set_queue`, expects
  `["set_field", "output"]` with DSCP 34 when `queue_enabled=False`.

That test name describes classification retention, not DSCP marking. The
intended separation is: classification/logging may remain, but forwarding must
not mark DSCP when QoS is disabled.

### What is already fixed

- IPv4-constrained matches before DSCP actions are already implemented and
  regression-tested. The historical OpenFlow `BAD_ACTION`/`MATCH_INCONSISTENT`
  issue is fixed; do not redo it.
- Queue confirmation/fallback (`set_queue` only on confirmed egress queues) is
  already implemented and tested.
- Rescue priority is already conditioned on `self.qos_enabled`.

### Relevant files

- `controller/emergency_controller.py`
- `controller/qos.py`
- `tests/test_qos.py`
- `tests/test_failover.py`
- `README.md`

### Tests that already exist

- `tests/test_qos.py`: classifier, action ordering, unconfirmed queue fallback,
  and the current queue-disabled DSCP expectation.
- `tests/test_failover.py::test_qos_actions_remain_well_formed_after_reroute`
- `tests/test_routing_diagnostics.py`: QoS state in runtime status.

### Tests to add / update

1. Replace or rename the current queue-disabled helper expectation:
   `build_forward_actions(..., mark_dscp=False, queue_enabled=False)` must yield
   only `output`.
2. Add a controller-level test for `_forward_actions()` with
   `controller.qos_enabled = False`; assert no `set_field` DSCP and no
   `set_queue`, regardless of the confirmed queue map.
3. Add normal learned-flow and emergency-flow tests proving the same disabled
   action set for IPv4 traffic.
4. Keep classification-log assertions: class, queue ID, and DSCP remain visible
   in logs even when forwarding does not apply them.
5. Confirm non-IPv4 forwarding stays L2-only.

### Implementation update

- `controller/emergency_controller.py`: `_forward_actions()` now passes
  `mark_dscp=self.qos_enabled`, so QoS-disabled IPv4 forwarding emits only
  `output` while classification logging remains intact.
- `tests/test_qos.py`: renamed the contradictory helper test to
  `test_qos_disabled_actions_are_output_only_while_classification_remains`
  and asserts classification still returns rescue/queue 2/DSCP 34 while the
  disabled action list is exactly `["output"]`.
- `tests/test_routing_diagnostics.py`: added
  `test_qos_disabled_forwarding_omits_dscp_and_queue_for_normal_and_emergency_flows`,
  covering both normal and emergency priorities through `_add_flow()`.

Verification: `test_qos.py` (16 tests) and `test_routing_diagnostics.py`
(12 tests) pass under both interpreters; full suite result is recorded above.

### Live Mininet/OVS test required

Requires the user's WSL environment:

1. Start Ryu and Mininet with `SDN_QOS_ENABLED=0` for both processes.
2. Generate normal, rescue, and emergency R1-to-H1 UDP/5001 traffic after host
   discovery.
3. Dump flows on the relevant switches and verify **no** `set_field:...ip_dscp`
   and **no** `set_queue` actions, while controller classification logs still
   appear.
4. Confirm `scripts/configure_ovs_qos.py` does not create QoS/queue rows in this
   mode.
5. Repeat with QoS enabled to verify DSCP/queue actions return.

---

## 2. OVS QoS/queue cleanup — IMPLEMENTED (mock-verified)

### Current behaviour

`scripts/configure_ovs_qos.py:35-80` already provides useful same-port
repeat-run handling:

- It reads the current `Port.qos` row.
- It refuses to replace a QoS row not owned by `ddmn-phase7`.
- It creates replacement Queue/QoS rows, attaches the new QoS to the port, then
  destroys the previous owned QoS and queue rows.

This is not full cleanup:

- Cleanup only runs when `configure_port()` is called for the same port name.
- There is no teardown/sweep for managed QoS/Queue rows belonging to removed or
  renamed ports, a stopped topology, or a prior failed run.
- The new configuration is installed before the old rows are destroyed. If the
  teardown command fails, `configure_port()` returns an error but the port still
  points at the new QoS; the old owned rows can remain orphaned.
- `topology/disaster_topology.py:84-109` calls `net.stop()` but has no explicit
  managed-QoS cleanup before or after shutdown.
- Whether OVS removes detached QoS/Queue rows automatically is
  environment-dependent and is not validated in this repository.
- There is no unit test file for `configure_ovs_qos.py`; the existing QoS tests
  cover arithmetic/classification, not OVSDB lifecycle or cleanup.

### What is already fixed / do not repeat

- Same-port idempotent replacement and ownership protection are implemented.
- The topology already configures all 26 data ports, including host-facing
  ports needed for the local S1 R1-to-H1 emergency path.
- Queue validation (positive capacity, min/max, total minimum) is implemented
  and tested in `tests/test_qos.py`.

### Relevant files

- `scripts/configure_ovs_qos.py`
- `topology/disaster_topology.py`
- `controller/qos.py`
- `scripts/run_topology.sh`
- `tests/test_qos.py`
- `README.md`

### Tests that already exist

- `tests/test_qos.py`: queue settings and bandwidth validation only.
- No tests for `managed_rows()`, `configure_port()`, ownership refusal, repeated
  configuration, partial failure, or teardown.

### Tests to add

Add a focused test module, for example `tests/test_configure_ovs_qos.py`, with a
mocked `vsctl`/`subprocess.run`:

1. First configuration creates three Queue rows and one owned QoS row.
2. Second configuration on the same port replaces only owned rows.
3. Unrelated QoS ownership is refused without modifying it.
4. A failed teardown does not silently report success, and does not leave the
   old rows untracked.
5. Explicit cleanup/teardown removes only `managed-by=ddmn-phase7` rows for the
   requested ports.
6. Stale owned rows for ports no longer in the current port list are either
   removed by an explicit sweep or reported as an actionable cleanup failure.
7. `SDN_QOS_ENABLED=0` performs no OVSDB changes.
8. Ensure failure reporting does not claim complete QoS setup when any port
   fails.

If implementation introduces a cleanup entry point, test its exit status as
well as the exact `ovs-vsctl` commands.

### Implementation update

- `scripts/configure_ovs_qos.py`: added `cleanup_port()`,
  `sweep_managed_rows()`, `--cleanup`, and `--cleanup --sweep`. Only rows with
  `external_ids:managed-by=ddmn-phase7` are selected; port attachment is
  cleared with `--if-exists` before `QoS`/`Queue` destruction. Teardown failure
  is reported and points to the sweep; unrelated QoS ownership is still
  refused.
- `topology/disaster_topology.py`: computes switch data ports once, runs
  current-port cleanup when QoS is disabled, and runs an owned-row sweep in
  `finally` before `net.stop()`, while bridges/ports still exist.
- `tests/test_configure_ovs_qos.py`: new mocked OVSDB suite covering first
  configuration, same-port replacement, unrelated-row refusal, failed
  teardown, explicit port cleanup, stale-row sweep, sweep CLI path, disabled
  mode, partial failure, and no false success.

Verification: `test_configure_ovs_qos.py` (10 tests) passes. The mocked tests
do not prove OVS garbage-collection behavior, so the live OVSDB checks below
remain required.

### Live Mininet/OVS test required

Requires root/sudo and OVS access:

1. Capture `sudo ovs-vsctl list QoS` and `list Queue` before startup.
2. Start the topology with QoS enabled; confirm 26 ports have owned QoS rows and
   three queues each.
3. Exit Mininet and capture the OVSDB tables again; verify no stale owned rows
   remain.
4. Start/stop the topology twice and verify repeat runs do not multiply rows.
5. Run once with a deliberately failing/unsupported port and inspect the
   reported cleanup state.
6. Verify unrelated pre-existing QoS rows are preserved.

---

## 3. Hybrid routing utilisation measurement — IMPLEMENTED (unit-verified)

### Current behaviour

The measurement freshness layer is substantially improved, but the hybrid
decision is still driven by a single network-wide maximum:

- `controller/emergency_controller.py:1249-1267` builds edge metrics for all
  active directed fabric links and sets
  `current_utilization = max(utilization_values)`.
- `controller/emergency_controller.py:1268-1280` passes only that scalar to
  `HybridRoutingPolicy.select()`.
- `controller/hybrid.py:22-39` changes hysteresis state from that scalar.

Consequences:

- A hot link unrelated to the source/destination or candidate route can flip
  hybrid into congestion mode.
- The decision does not distinguish the utilisation of the candidate path from
  the utilisation of the rest of the fabric.
- Once congestion mode is active, route selection uses the congestion-weighted
  graph, but the entry/exit trigger remains network-wide.
- The live probe validates `max_utilization` only:
  `scripts/hybrid_hysteresis_probe.py:99-119` and `168-208`. It does not record
  or assert route/path-scoped utilisation.
- `tests/test_hybrid.py` tests the scalar policy and threshold boundaries, not
  the controller's mapping from fabric measurements to the hybrid decision.

### What is already fixed / do not repeat

The 2026-11-30 regression work already fixed:

- Freshness checking via `sample_is_fresh()`.
- Coverage of both directed egresses of each active fabric link.
- Exclusion of host-facing ports from congestion signatures.
- Stale/missing/invalid statistic rejection and safe static fallback.
- Initial measurement-coverage transitions invalidating fallback-installed
  routes.
- Exact policy boundaries: entry at 70%, remain active at exactly 60%, exit
  below 60%.

These are covered by `tests/test_congestion.py`,
`tests/test_hybrid.py`, `tests/test_routing_diagnostics.py`, and
`tests/test_runtime_matrix.py`. Do not redo them.

### Relevant files

- `controller/emergency_controller.py`
- `controller/hybrid.py`
- `controller/congestion.py`
- `controller/routing.py`
- `scripts/hybrid_hysteresis_probe.py`
- `tests/test_hybrid.py`
- `tests/test_routing_diagnostics.py`
- `README.md`

### Tests that already exist

- `tests/test_hybrid.py`: policy selection, hysteresis boundaries, fallback,
  path mapping, flow stability.
- `tests/test_congestion.py`: freshness, invalid counters, weighted paths,
  significant-change detection.
- `tests/test_routing_diagnostics.py`: runtime status, fresh/stale coverage,
  signature invalidation.
- `tests/test_runtime_matrix.py`: convergence and probe-supporting checks.

### Tests to add

1. Add a pure helper test for the intended utilisation aggregation policy. If
   the intended policy is route/path-scoped, verify a hot unrelated edge does
   not trigger hybrid congestion mode.
2. Add a controller-level routing test with:
   - one quiet candidate path,
   - one hot unrelated fabric link,
   - valid fresh samples for all active edges,
   and assert the selected algorithm/path matches the intended policy.
3. Add the inverse case: a hot edge on the only candidate path must trigger
   congestion selection and choose an alternate path when one exists.
4. Add a live-probe parsing/attribution test so hybrid evidence records which
   path's utilisation caused entry/exit, not just `max_utilization`.
5. Keep the existing exact 70/60 boundary tests unchanged.

### Implementation update

Chosen policy: **candidate-path scope**, using the maximum utilization over all
equal-cost candidate path edges for that source/destination. This keeps the
existing 70%/60% thresholds and hysteresis unchanged, ignores unrelated hot
links, and still reacts when any candidate is hot.

- `controller/congestion.py`: added `path_utilization()` and
  `candidate_path_utilization()` with safe `None` when any candidate edge lacks
  a valid fresh metric.
- `controller/emergency_controller.py`: computes `route_utilization` from the
  candidate paths, passes it to `HybridRoutingPolicy.select()`, keeps the
  fabric maximum for congestion diagnostics, and records
  `hybrid_last_decision` (candidate paths/value, fabric maximum, algorithm,
  reason, fallback) for probes and `GET /topology/status`.
- `scripts/validation_metrics.py` and `scripts/hybrid_hysteresis_probe.py`:
  probe phases now record route-scoped attribution alongside
  `max_utilization`.
- Tests added: `test_congestion.PathUtilizationTests` (5), controller-level
  hot-unrelated/hot-candidate/missing-unrelated-sample tests in
  `test_routing_diagnostics.py`, and probe-attribution tests in
  `test_validation_metrics.py`. Existing exact-boundary tests were not changed.

Verification: targeted congestion/routing/probe-attribution tests pass; full
suite result is recorded above.

### Live Mininet/OVS test required

Requires controlled traffic and the user's environment:

1. Start Ryu with `SDN_ROUTING_ALGORITHM=hybrid`, QoS enabled, and full
   6-switch/18-directed-link discovery.
2. Load a known route rather than an arbitrary fabric link; record
   `/topology/status` plus controller route decisions.
3. Verify the utilisation attributed to the candidates, not only the global
   maximum.
4. Demonstrate entry at/above 70% on the measured route, continued congestion
   state at 60%, and exit below 60%.
5. Capture per-hop flow dumps on the before/after paths.
6. Run the updated hybrid probe and archive its JSON as evidence.

---

## 4. QoS probe queue-error validation — IMPLEMENTED (unit-verified)

### Current behaviour

`scripts/qos_enforcement_probe.py:197-232` validates each class with:

- client completion,
- receiver throughput at least 80% of the configured minimum,
- positive queue byte/packet deltas,
- a matching `set_queue` flow.

It never rejects a nonzero queue error delta. The probe therefore can report
`PASS` while a queue is recording errors.

The parser already exposes the required field:

- `scripts/validation_metrics.py:12-16` parses `errors=`.
- `scripts/validation_metrics.py:42-51` retains `errors` per queue.
- `scripts/validation_metrics.py:54-62` includes `errors` in deltas.

`tests/test_validation_metrics.py:35-57` confirms parsing and delta calculation,
including `errors`, but there is no validation rule or probe-level test.

Additional robustness gap: `queue_counter_deltas()` is documented as returning
nonnegative deltas but does not clamp or reject a counter reset that produces a
negative delta. That should be checked when error validation is added.

### What is already fixed

- Queue counter parsing and delta calculation exist.
- Throughput/minimum checks, matching flow checks, and emergency-mode restore
  exist.
- Saved QoS probe tooling is regression-supported by parser tests only.

### Relevant files

- `scripts/qos_enforcement_probe.py`
- `scripts/validation_metrics.py`
- `tests/test_validation_metrics.py`
- `MEMBER_2_HANDOFF.md`

### Tests that already exist

- `tests/test_validation_metrics.py`: iperf UDP receiver parsing, OVS queue
  parsing, queue-counter deltas.
- No unit tests exercise the probe's PASS/FAIL decision logic or queue errors.

### Tests to add

1. Extract or expose a pure check function so the probe can be tested without
   creating an evidence directory at import time.
2. A queue delta with positive bytes/packets and zero errors passes.
3. Any nonzero error delta marks the class/probe `NOT DEMONSTRATED` (or the
   agreed explicit error policy).
4. Missing queue counters, failed `queue-stats` command, and counter resets are
   not treated as success.
5. Ensure the result JSON includes the error delta and the error-policy outcome
   for each class.
6. Keep throughput and matching-flow checks.

### Live Mininet/OVS test required

Requires the user's Mininet/OVS environment:

1. Run the existing concurrent 3-class QoS contention probe.
2. Confirm the JSON records `queue_counter_delta.errors` for queues 1/2/3.
3. Verify `PASS` requires zero (or policy-approved) queue errors and positive
   byte/packet growth.
4. Repeat if a queue error is observed, or inject a controlled/forced failure
   only in a disposable test environment; do not manipulate shared OVS state
   without approval.

---

## 5. STP startup-wait forwarding through sudo — PRESENT

### Current behaviour

The topology reads the startup wait directly:

- `topology/disaster_topology.py:89-91`:
  `time.sleep(float(os.environ.get("SDN_STP_STARTUP_WAIT", "30")))`.

But the privileged launcher forwards only QoS-related variables:

- `scripts/run_topology.sh:5-13` builds `qos_env` from
  `SDN_QOS_ENABLED`, the QoS rate variables, and then runs
  `exec sudo env "${qos_env[@]}" python3 topology/disaster_topology.py`.

Therefore `SDN_STP_STARTUP_WAIT=5 bash scripts/run_topology.sh` does not reach
the topology process; the process sees the default 30 seconds. The variable
name is also historical: OVS STP is now explicitly disabled, and the wait is for
controller link/port discovery and managed-broadcast readiness.

### What is already fixed / do not repeat

- OVS STP is explicitly disabled per bridge in `topology/stp.py:4-17`.
- `tests/test_topology_stp.py` covers the exact `ovs-vsctl` disable commands and
  fail-closed behaviour.
- The current architecture uses the controller-managed spanning forest, not OVS
  STP. Do not reintroduce STP or the old `stp=True` experiment.
- The topology already has a startup sleep and the controller already has
  convergence/readiness logic.

### Relevant files

- `scripts/run_topology.sh`
- `topology/disaster_topology.py`
- `topology/stp.py`
- `tests/test_topology_stp.py`
- `README.md`
- `MEMBER_2_HANDOFF.md`

### Tests that already exist

- `tests/test_topology_stp.py`: STP disable command construction and failure
  propagation.
- No test verifies that the launcher forwards the startup-wait variable through
  `sudo env`, or that an invalid value fails clearly.

### Tests to add

1. A launcher/environment test that stubs `sudo` and `python3`, runs
   `scripts/run_topology.sh`, and captures the environment passed to the child.
2. `SDN_STP_STARTUP_WAIT=5` is present with value `5`.
3. When the variable is unset, the child receives either no override or the
   documented default, with the topology applying the default.
4. All existing QoS variables remain forwarded.
5. Invalid/non-numeric/negative values are rejected or bounded rather than
   causing an unclear traceback.
6. If the implementation chooses a cleaner variable name, keep backward
   compatibility or document the rename.

### Live Mininet/OVS test required

Requires sudo and the user's WSL environment:

1. Run `SDN_STP_STARTUP_WAIT=5 bash scripts/run_topology.sh` and confirm the
   topology process actually receives the value.
2. Confirm the CLI appears after approximately 5 seconds, not 30.
3. Confirm all QoS environment variables still arrive at the child.
4. Run once with the default and once with an invalid value to verify clear
   behaviour.
5. Verify OVS STP remains disabled and the controller-managed broadcast path is
   active after startup.

---

## Completed work that must not be repeated

These items are already implemented and/or covered by saved evidence and tests:

- OpenFlow DSCP/IPv4 match correction; DSCP actions now require IPv4-constrained
  matches. Historical type-2/code-10 rejection investigation is complete.
- ECMP `UnboundLocalError` and selected-path cost fix with regression coverage.
- Congestion freshness, directed-egress coverage, stale-sample rejection,
  fallback handling, and initial-coverage route invalidation.
- Hybrid exact threshold semantics at 70%, 60%, and below 60% at policy level.
- Controller-managed broadcast/spanning-forest forwarding; uncontrolled
  `OFPP_FLOOD` is not used.
- OVS STP disable helper and tests.
- Runtime-matrix convergence checks for six switches and expected directed-link
  counts.
- QoS-off matrix baseline correction.
- Pairwise link-recovery probe instrumentation and log-segment handling.
- Emergency REST ON/OFF, priority-300 rule, exact UDP/5001 match, and
  barrier/cookie behavior.
- Read-only `GET /topology/status` endpoint.
- Existing QoS queue arithmetic, classification, and OVS queue parser tests.

## Suggested implementation order

1. **QoS-disabled DSCP marking** — smallest, well-isolated change; update the
   contradictory helper test and add controller-level coverage.
2. **STP startup-wait forwarding** — small launcher change; add environment
   forwarding test.
3. **QoS probe queue-error validation** — isolate probe decision logic, add
   error-policy tests.
4. **OVS QoS/queue cleanup** — design explicit teardown/stale-row handling and
   mock OVSDB tests.
5. **Hybrid utilisation measurement** — largest behavioural change; confirm
   route-scoped versus network-wide policy before changing routing behaviour.

## Open decisions before implementation

1. For issue 3, confirm whether hybrid entry/exit should use the maximum
   utilisation on the **candidate route/path** or the network-wide maximum. The
   issue wording and current code point to path-scoped measurement, but the
   existing probe and status endpoint expose only `max_utilization`.
2. For issue 2, confirm whether cleanup should run automatically on
   `net.stop()` only, or also provide an explicit cleanup/sweep command for
   stale owned rows. Automatic cleanup is preferable for normal use; an explicit
   sweep is safer for interrupted runs.
3. For issue 4, confirm whether any nonzero queue error is a hard failure or
   whether a documented tolerance is required for live contention tests.

## Final execution update (2026-12-02)

The authoritative Linux checkout was validated during the completion run:

- sdn-ryu Python 3.9: python -m pytest -q tests -> **186 passed** (3
  dependency deprecation warnings, no failures or skips).
- compileall for controller, topology, scripts, and tests: PASS.
- bash -n for both launchers: PASS.
- git diff --check: PASS.

A live read-only check explained the zero-switch REST report: two Ryu processes
were sharing ports 6653 and 8080. PID 6411 owned all six established switch
sessions and reported the complete 6-switch/9-link fabric; PID 7707 had no
switch sessions and empty topology state. The project launcher now uses a
nonblocking flock lock and checks both listener ports, with three added
regression tests. Running the launcher against the live session safely refused
to create a duplicate. No running service, bridge, link, or flow table was
stopped or changed. See
evidence/phase9/20261202T1517Z_duplicate_ryu/observation.md.

This paragraph is a Dec. 2 historical snapshot. The Dec. 3 standalone ZIP
follow-up below supersedes its live-validation statuses; see
`MEMBER_2_HANDOFF.md` for the current evidence and limitations.

## Standalone ZIP follow-up (2026-12-03)

The present folder is not the historical Git checkout named at the top of this
file. Do not use the branch, commit, working-tree, or environment claims above
as provenance for this ZIP. Current authoritative status is in
`MEMBER_2_HANDOFF.md`.

- The complete Windows Python 3.12.10 suite passed: **201 passed** using Git
  Bash and `TEMP`, `TMP`, and `TMPDIR` pointed to
  `%USERPROFILE%\sdn-member2-test-temp` outside the project.
- All 56 Python files parsed and all 83 JSON files validated.
- The launcher supports a test-only `SDN_CONTROLLER_LOCK_FILE` override; its
  default Linux lock path is unchanged. Launcher tests use a temporary lock
  file and pass without touching `/tmp`.
- The fabric test now verifies that two distinct H2-to-Srv2 UDP flow keys map
  to both equal-cost S2 egress ports. This is unit evidence, not live ECMP
  evidence.
- Dec. 2 saved probes support congestion rerouting, hybrid hysteresis, QoS
  class throughput under the tested load, and zero-loss pairwise connectivity
  after convergence during link-down and restored phases. Historical runtime
  failures remain preserved.
- A current archived live ECMP per-flow run and a fresh target Linux/Ryu/
  Mininet/OVS compatibility run remain pending.

## Final 2026-12-03 evidence update

The genuine capture archive was refreshed at
`evidence/member2_fresh_20261203T182134Z/`.

| Deliverable | Status | Evidence |
|---|---|---|
| PCAP categories 1-8 | **PARTIAL / PASS** | Packet-bearing PCAPs exist for normal, emergency, ECMP, link failure, hybrid, QoS enabled, and QoS disabled. The fresh congestion PCAP was empty; the prior genuine congestion PCAP remains valid but rerouting is not proven. |
| Fresh ECMP | **PASS** | 10 TCP and 10 UDP flows split across both S2 branches with consistent per-hop rules and counters. |
| Congestion rerouting | **NOT DEMONSTRATED** | Probe stopped before load because OVS QoS was absent on `s2-eth3`; no threshold or rerouting claim is made. |
| Fresh failover | **PASS for convergence and loss measurement** | 177 sent, 173 received, 4 lost; down 4.046 s, restore 4.061 s, 9.153 s down-to-restore. |
| Topology diagram | **PASS** | `evidence/member2_fresh_20261203T182134Z/topology.svg` and `.dot` |
| Probe return/handoff fix | **PASS (unit)** | `congestion_reroute_probe.py` now exposes `result = run_probe(net)` at CLI entry; 4 focused tests pass. |

The congestion probe fix and handoff update are in
`scripts/congestion_reroute_probe.py`. The tested fix uses the actual controller
cookie value and accepts both OpenFlow field-name representations.

## Final repair update (2026-12-03 18:59 UTC)

| Deliverable | Final status | Evidence |
|---|---|---|
| Congestion rerouting | **PASS** | Baseline `s2-s5-s6` port 4 changed to `s2-s4-s6` port 3. Loaded utilization was 0.86346675 versus 0.70 threshold. |
| Emergency validation | **PASS** | R1→H1 UDP/5001 capture has 4460 packets; DSCP 46, priority 300, and queue 1 are confirmed with queue counters. |
| QoS-enabled validation | **PASS** | Probe passed emergency/rescue/public queue classes with live flow actions, queue deltas, no queue errors, and receiver throughput. |

Root causes fixed:

- Fresh topology starts did not reapply OVS QoS after bridge creation. The
  capture wrapper and focused repair runner now configure every switch data
  port immediately after topology startup.
- Congestion UDP flow detection only matched a cookie string and one match
  representation. It now parses the normal controller cookie and supports
  `nw_src/nw_dst/tp_dst` and `ipv4_src/ipv4_dst/udp_dst` field forms.
- The QoS probe's Mininet CLI entrypoint now exports `result = run_probe(net)`.
- Emergency-only setup omitted R1/H1 host-learning warmup before `/emergency/on`;
  the repair runner now warms both directions before changing emergency mode.

Exact repair evidence:

- Emergency/QoS: `evidence/member2_final_repair_20261203T185930Z/`
- Congestion: `evidence/member2_final_repair_20261203T185019Z/`
- Congestion JSON: `evidence/phase9/20261203T185033501915Z_congestion_reroute/congestion_reroute_results.json`
- QoS JSON: `evidence/phase9/20261203T185951Z_qos_enforcement_probe/qos_enforcement_results.json`

## Final closeout update (2026-12-03 19:26 UTC)

| Requirement | Status | Evidence |
|---|---|---|
| Fresh ECMP path diversity | **PASS** | 10 TCP and 10 UDP flows used both `s2-s4-s6` and `s2-s5-s6`; 20 flows, consistent per-hop rules, counters increased. |
| Clean startup | **PASS** | 6 switches, 9 physical/18 directed links, Dijkstra/QoS active, REST status available, second warm pingall 56/56 reachable. |
| Topology PNG/SVG/DOT | **PASS** | PNG 2400x1500, SVG, and DOT are in the Member 1 handover. |
| Failover transient loss | **PASS** | 177 total pings, 173 received, 4 lost; estimated transition window 4/91, 9.692 s silence, first reply 0.516 s after restore. |
| Member 1 PCAP handover | **PASS** | Eight packet-bearing PCAPs, SHA-256 manifest, supporting logs/JSON, and topology assets. |

Member 1 handover:
`evidence/member1_handover_20261203T192611Z/`

Clean startup evidence:
`evidence/closeout_startup_20261203T192344Z/`
