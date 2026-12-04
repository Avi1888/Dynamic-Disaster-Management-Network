# SDN Implementation: Dynamic Disaster Management Network

This folder contains the Member 2 and Member 3 SDN implementation: a Ryu OpenFlow 1.3 controller and a six-switch, eight-host Mininet network. The root README describes the integrated project; this guide documents the SDN implementation's assumptions and run procedure.

## Current implementation and validation status (2026-12-04)

This is the current summary. Older dated sections below are retained as historical records; final controlled results and limitations are summarized in `MEMBER_2_HANDOFF.md`.

- **Automated tests:** The full pytest command stopped during collection with two errors because `eventlet` is missing from the available Windows Python 3.13.6 environment (pytest 9.2.0); Ryu is also absent. The remaining 196 collected tests passed, including 8 unittest subtests, when the two importing modules were excluded. A historical WSL Python 3.9.25 report states 218 passed with 8 deprecation warnings, but it used Eventlet 0.30.2; this repository pins 0.40.4. The historical result does not verify the current pin, and no current full-suite pass is claimed.
- **Dependency setup:** Requirements pin Ryu 4.34 and Eventlet 0.40.4. The version-checked compatibility adapter is documented below. Historical environment setup notes do not establish that the 218-test run used the current Eventlet pin.
- **Dijkstra:** implementation and earlier live baseline forwarding evidence are available. The Dec. 3 final run focused on ECMP, failover, flow expiry, and lifecycle, not a new Dijkstra comparison.
- **ECMP:** live probe passed 10/10 TCP and 10/10 UDP flows. Both protocols split 5/5 across S2-S4-S6 and S2-S5-S6; TCP succeeded on first attempts, each flow remained consistent across hops, and counters increased. Evidence: `evidence/final_live/20261203T112027.955830Z_ecmp/`.
- **Congestion-aware and hybrid routing:** Dec. 2 live probes recorded load-induced rerouting and hysteresis entry, persistence, and exit. Congestion-aware alternate route selection applies to new flows; established flows keep their installed paths. The top-level `hybrid_congestion_active` field reflects the most recently updated switch-pair decision and does not aggregate all directional pair states.
- **Emergency priority and QoS:** prior live tests verified configured emergency classification and queue actions/throughput under the tested load. These results do not imply a universal bandwidth guarantee; DSCP markings alone do not prove queue enforcement.
- **Failover/recovery:** the Member 3 Dec. 3 continuous probe restored the link and measured convergence, but lost 7 of 176 packets (3.97727% total; estimated failure-window loss 3/91). Member 1's separate PCAP-backed experiment recorded 177 sent, 173 received, and 4 lost. These are distinct runs and must remain separate. Neither run demonstrates lossless failover.
- **Flow expiry and lifecycle:** A normal H2-to-Srv2 flow expired and its S2 rule disappeared; an emergency rule remained until emergency mode OFF. Two controlled controller/topology cycles shut down cleanly. The saved evidence and direct-observation limits are recorded in `MEMBER_2_HANDOFF.md`.
- **Member 1 evidence:** Packet Tracer assets and the Wireshark integration are included at the repository root. Project captures, analyses, CSV exports, manifests, and screenshots are under `../Wireshark_Integration/`; the practice capture is identified separately from project evidence.

No live test is implied by unit-test results. The final controlled live records do not establish lossless failover or direct live access to FlowPathSelector/congestion dictionaries. See `MEMBER1_WIRESHARK_HANDOFF.md` for the SDN-to-Wireshark handoff.

## Phase 1 topology

All six switches use OpenFlow 1.3 and secure fail mode. Mininet node IDs are
lowercase (`s1` through `s6` and the host IDs below); S1-S6 and H1 etc. are the
logical project labels.

| Logical host | Mininet ID | Address | Switch port |
| --- | --- | --- | --- |
| H1 | `h1` | `10.0.0.1/24` | S1 port 1 |
| R1 | `r1` | `10.0.0.2/24` | S1 port 2 |
| P1 | `p1` | `10.0.0.3/24` | S1 port 3 |
| H2 | `h2` | `10.0.0.4/24` | S2 port 1 |
| R2 | `r2` | `10.0.0.5/24` | S3 port 1 |
| P2 | `p2` | `10.0.0.6/24` | S4 port 1 |
| Srv1 | `srv1` | `10.0.0.7/24` | S5 port 1 |
| Srv2 | `srv2` | `10.0.0.8/24` | S6 port 1 |

Every host-facing link uses host NIC port 0 and the listed switch port.
Switch-to-switch links (port numbers are shown at both ends):

| Link | Endpoint A | Endpoint B |
| --- | --- | --- |
| L1 | S1 port 4 | S2 port 2 |
| L2 | S1 port 5 | S3 port 2 |
| L3 | S2 port 3 | S4 port 2 |
| L4 | S3 port 3 | S4 port 3 |
| L5 | S2 port 4 | S5 port 2 |
| L6 | S3 port 4 | S6 port 2 |
| L7 | S4 port 4 | S5 port 3 |
| L8 | S4 port 5 | S6 port 3 |
| L9 | S5 port 4 | S6 port 4 |

This is a partially meshed fabric with multiple paths between the access
switches. S1 retains the three-host arrangement on ports 1-3. OVS STP is
explicitly disabled. The controller prevents Layer 2 broadcast loops by
computing a deterministic spanning forest and forwarding broadcast, multicast,
and unknown-unicast traffic only over its selected tree edges. Known unicast
uses the full set of verified active fabric links; it is not restricted by the
broadcast spanning forest.

## Controller routing architecture

The Ryu controller learns source MAC addresses on every switch and tracks host
attachment locations from ARP and IPv4 source packets received on host-facing
ports. It logs discovered host MAC, IP, switch, and port. An inter-switch
packet can update a switch's local MAC table but is not treated as a host
attachment.

Known unicast packets use the selected routing algorithm to install per-switch
priority-100 flows. Dijkstra remains the default baseline and chooses one
deterministic lowest-cost path. ECMP enumerates all equal-cost shortest paths
and assigns each new flow to a least-used path, using a stable SHA-256
tie-break. Existing flow assignments stay pinned while their path remains
available; forwarding rules match the flow's L2/L3 fields and TCP/UDP ports so
packets in a flow use the same end-to-end path. This balances flow assignments,
not bandwidth or packet volume. Assignments are deterministic for a given
ordered sequence of new flows and remain sticky until a topology change clears
the route cache.

The independent algorithms consume a graph built from Ryu-discovered
links. Reported blocked and down ports are excluded. Broadcast, multicast,
ARP, and unknown-unicast traffic are sent to explicit output ports selected
from the controller-managed spanning forest; unrestricted `OFPP_FLOOD` is not
used. `controller/broadcast.py` contains the loop-safe broadcast helpers,
while `controller/routing.py` keeps Dijkstra, ECMP enumeration, flow
selection, graph construction, and route-to-port conversion as reusable
helpers. ECMP selects one path per flow and does not replicate packets across
paths.

Choose the algorithm with `SDN_ROUTING_ALGORITHM`. The default is Dijkstra and
keeps the Phase 3 behavior:

```bash
bash scripts/start_controller.sh
```

To enable ECMP:

```bash
SDN_ROUTING_ALGORITHM=ecmp bash scripts/start_controller.sh
```

The controller logs its selected algorithm at startup. Each routed flow log
includes the chosen path, total cost, and number of equal-cost shortest paths
found. Set `SDN_RYU_VERBOSE=1` before starting the controller to pass Ryu's
`--verbose` flag and expose DEBUG-level per-port counter/utilization records;
leave it unset for the normal INFO log level. A topology with only one active path will correctly report one path and
cannot distribute flows until multiple equal-cost active paths are available.
Flow priorities are table-miss `0`, ARP-to-controller `10`, learned unicast
`100`, and emergency UDP `300`.

Link costs are static and configurable in
`EmergencySDNController.LINK_WEIGHTS`. Every link defaults to cost `1.0`; an
entry keyed by sorted DPID pair overrides it, for example `{(2, 4): 2.5}` for
the current S2-S4 link. Weights apply in both directions. Changing the
configuration requires a controller restart. The controller logs each
selected switch route and total cost. Link, port, and switch changes
invalidate affected normal route flows and ECMP assignments, so their next
packet is routed against the updated active graph; emergency rules are also
recalculated when their path changes.

### Phase 5 congestion-aware routing

Three independent choices are available through `SDN_ROUTING_ALGORITHM`:
`dijkstra` (default), `ecmp`, and `congestion`. Congestion mode leaves both
existing algorithms intact and installs the same per-switch flow rules after
choosing a congestion-weighted route. Existing flows keep their selected path;
a route refresh is triggered when utilization changes reach the configured
threshold or fresh measurement coverage changes. This includes the first valid
samples after routes were installed using the safe static fallback.

The controller requests OpenFlow port statistics every
`SDN_STATS_INTERVAL` seconds (default 5). It records TX/RX bytes, TX/RX
packets, and TX/RX drop/error counters where supplied by the switch. For a
switch port transmitting onto a link, utilization uses two monotonic TX-byte
samples:

```text
delta_bps = (tx_bytes_now - tx_bytes_previous) * 8 / elapsed_seconds
utilization = delta_bps / configured_link_bandwidth_bps
edge_cost = static_link_cost + SDN_CONGESTION_WEIGHT * u / (1 - u)
```

`u` is capped at 0.999 only for the cost calculation to avoid division by
zero. The default static link cost is `1.0`; `SDN_CONGESTION_WEIGHT` defaults
to `10`. Link bandwidth defaults to `SDN_DEFAULT_LINK_BPS` (100,000,000 bps).
Override individual links in `EmergencySDNController.LINK_BANDWIDTH_BPS`,
keyed by sorted DPID pair, for different link rates. The current topology does
not configure per-link speeds, so the default is an explicit capacity
assumption, not a measured switch value. `LINK_WEIGHTS` supplies the static
hop term.

The first sample, a counter reset, zero elapsed time, unavailable counter,
missing bandwidth, and stale samples are not treated as utilization readings.
If any active directed link lacks fresh utilization (default
`SDN_STATS_MAX_AGE=15` seconds), that route decision safely falls back to
static Dijkstra and logs why. `SDN_CONGESTION_THRESHOLD` defaults to `0.10`
utilization change, avoiding route invalidation for smaller fluctuations.
Configure collection/cost with `SDN_STATS_INTERVAL`, `SDN_STATS_MAX_AGE`,
`SDN_CONGESTION_THRESHOLD`, `SDN_CONGESTION_WEIGHT`, and
`SDN_DEFAULT_LINK_BPS`.

Delay is unavailable: OpenFlow echo RTT measures controller-switch control
plane round-trip time, not link forwarding delay. End-to-end packet loss is
also unavailable from these counters. Port drop/error counters are measured
directly but are not interpreted as path packet loss. Neither unavailable
metric receives an invented value or enters the route cost. Controller debug
logs expose raw counters, counter-derived TX utilization, and configured
bandwidth. Congestion route logs include selected path, total cost, path
utilization, and delay/loss availability; fallback decisions identify missing
or stale samples. Enable Ryu debug logging to see each port's counter record.

Select congestion mode with a fresh controller and topology:

```bash
SDN_ROUTING_ALGORITHM=congestion bash scripts/start_controller.sh
bash scripts/run_topology.sh
```

For the three-algorithm comparison, run the same topology and traffic sequence
separately with `unset SDN_ROUTING_ALGORITHM` (Dijkstra),
`SDN_ROUTING_ALGORITHM=ecmp`, and `SDN_ROUTING_ALGORITHM=congestion`. Restart
both processes between runs, allow stats to warm up, and record route logs.
Generate competing load in the Mininet CLI with iperf2 (the tested WSL
environment has `/usr/bin/iperf`; it does not have `iperf3`):

```text
h2 iperf -s -p 5201 &
h1 iperf -c 10.0.0.4 -p 5201 -t 30
h1 iperf -c 10.0.0.4 -p 5201 -t 30
```

Use additional endpoint pairs to load other fabric paths. Congestion routing
requires at least one active alternate path with fresh statistics; OVS STP is
disabled, and the broadcast spanning forest does not restrict known-unicast
route selection. Keep offered traffic,
duration, topology, and configured link bandwidth identical in all runs.
Inspect `ovs-ofctl -O OpenFlow13 dump-flows` on switches in each logged path
to confirm per-hop rules. These are manual live integration procedures; the
unit tests exercise helpers without Mininet/Ryu.

## Member 2 handoff

The current implementation, evidence status, known limitations, startup
procedure, test commands, integration requirements, and remaining manual
validation actions are documented in
`MEMBER_2_HANDOFF.md`. The authoritative live evidence directories are under
`evidence/phase9/`. The updated link-recovery probe at
`scripts/phase9_link_recovery_probe.py` uses the read-only `/topology/status`
API, waits for controller and physical topology convergence, warms up and
measures all directed host pairs, and restores S1-S2 in `finally`.

### Phase 6 hybrid routing

Hybrid is an adaptive policy over the existing independent Dijkstra, ECMP,
and congestion route calculators. Dijkstra remains the default when the
environment variable is unset. Select hybrid with:

```bash
SDN_ROUTING_ALGORITHM=hybrid bash scripts/start_controller.sh
```

For each new flow, the controller first evaluates active equal-cost paths and
fresh utilization samples across the active directed switch links. At normal
utilization, it chooses Dijkstra when there is one shortest path and ECMP
when multiple equal-cost paths exist. At or above
`SDN_HYBRID_CONGESTION_THRESHOLD` (default `0.70`), it selects the
congestion-cost route. The congestion-active state remains until utilization
falls below `threshold - SDN_HYBRID_HYSTERESIS` (defaults to `0.60`), which
prevents rapid strategy oscillation around the threshold. Configure both as
utilization fractions between 0 and 1; hysteresis must be no greater than the
threshold.

```bash
SDN_HYBRID_CONGESTION_THRESHOLD=0.75 SDN_HYBRID_HYSTERESIS=0.10 \
  SDN_ROUTING_ALGORITHM=hybrid bash scripts/start_controller.sh
```

Hybrid entry/exit uses the maximum utilization on the candidate equal-cost
paths for the current source and destination, not the fabric-wide maximum.
Congestion on an unrelated link therefore does not trigger a route change, and
congestion on every candidate path still does. When candidate paths disagree,
the hottest candidate is used so a hot equal-cost sibling cannot leave the
policy in ECMP. `GET /topology/status` keeps `max_utilization` for backward
compatibility and adds `hybrid_last_decision` with the candidate paths and
route-scoped utilization that drove the latest decision.

If any active link has missing or stale utilization, hybrid does not trust a
partial congestion view: it falls back to static ECMP if equal-cost paths
exist, otherwise static Dijkstra, and logs `fallback=true` with the reason.
Delay and end-to-end loss remain unavailable and are not used. Link add,
delete, down, blocked, and switch disconnect events invalidate affected normal
route flows and ECMP/congestion assignments so the next packet uses the active
graph. A meaningful measured utilization change also invalidates installed
routes according to `SDN_CONGESTION_THRESHOLD` (the Phase 5 change threshold).

New flows receive a strategy based on current conditions. Existing flows
continue on their installed per-hop rules and do not switch merely because the
hybrid policy changes; topology changes or meaningful utilization changes
invalidate those rules so they can be recalculated. Emergency traffic uses
the same selected routing path while retaining the exact R1-to-H1 IPv4/UDP
destination-port-5001 classification, priority 300, emergency cookie, REST
ON/OFF endpoints, and barrier acknowledgements. No other UDP traffic becomes
emergency traffic.

For each decision, controller logs report source/destination switch, chosen
strategy, path, path cost, equal-cost path count, utilization when available,
selection reason, and whether fallback was used. Delay/loss are identified as
unavailable; no synthetic values are logged. Review these lines in the Ryu
terminal, then inspect per-hop rules with
`sudo ovs-ofctl -O OpenFlow13 dump-flows sN` for each switch in the path.

Compare all four strategies by restarting the controller and topology between
runs and repeating identical host discovery and traffic workloads:

```bash
unset SDN_ROUTING_ALGORITHM                         # Dijkstra baseline
SDN_ROUTING_ALGORITHM=ecmp bash scripts/start_controller.sh
SDN_ROUTING_ALGORITHM=congestion bash scripts/start_controller.sh
SDN_ROUTING_ALGORITHM=hybrid bash scripts/start_controller.sh
```

The commands above are manual live-test procedures, not test results. The
standalone hybrid unit tests exercise strategy selection, hysteresis,
fallback, flow pinning, link failure, and port conversion without launching
Ryu or Mininet. They must not be presented as live integration coverage.

### Phase 7 traffic classification and OVS QoS

The controller classifies IPv4 packets from explicit endpoint addresses and,
for the emergency class, an exact UDP port match. It logs class, queue, DSCP,
and the reason. Specificity order is emergency, rescue, services, ordinary
hospital, public/default:

| Class | Match | OpenFlow priority | Queue | DSCP |
| --- | --- | ---: | ---: | ---: |
| Hospital / emergency | R1 `10.0.0.2` to H1 `10.0.0.1`, UDP destination port `5001` | 300 when emergency mode is ON; otherwise normal forwarding priority | 1 | 46 (EF) |
| Rescue | Any non-emergency IPv4 traffic with source or destination R1 `10.0.0.2` or R2 `10.0.0.5` | 200 | 2 | 34 (AF41) |
| Services | Traffic with source or destination Srv1 `10.0.0.7` or Srv2 `10.0.0.8`, unless a more specific class matched | 100 | 3 | 0 |
| Public / best effort | P1 `10.0.0.3`, P2 `10.0.0.6`, ordinary H1/H2 traffic, and other unmatched IPv4 | 100 | 3 | 0 |

Hospital H1/H2 addresses are recognized, but ordinary hospital traffic is
best effort. Only the R1-to-H1 UDP/5001 tuple is emergency; arbitrary UDP and
other hospital flows do not receive queue 1. Rescue classification is based
on the explicitly configured R1/R2 endpoint IPs and applies to their
non-emergency IPv4 traffic; it does not infer an application from arbitrary
UDP ports. Services remain reachable and use the best-effort queue unless a
more specific configured class applies. Non-IPv4 traffic is forwarded by the
existing controller behavior without a DSCP or queue action.

The endpoint sets can be overridden with comma-separated IPv4 values in
`SDN_HOSPITAL_IPS`, `SDN_RESCUE_IPS`, `SDN_PUBLIC_IPS`, and
`SDN_SERVICE_IPS`. The emergency tuple remains the existing R1
`10.0.0.2` to H1 `10.0.0.1`, UDP destination port `5001` match.

The Mininet topology invokes `scripts/configure_ovs_qos.py` after OVS switches
start and before the CLI accepts traffic. It configures OVSDB `QoS` rows of
type `linux-htb` and separate `Queue` rows on every switch data port (the 18
inter-switch ends and 8 host-facing ports). Access ports are included because
the current R1/H1 emergency path is local to S1 and exits through H1's host
port; configuring only inter-switch ports would not queue that traffic. The
setup owns and marks its rows in `external_ids`, replaces only its own prior
configuration on repeat runs, and refuses to overwrite an unrelated QoS row.
`scripts/configure_ovs_qos.py --cleanup --ports <ports>` detaches and destroys
only those owned rows, while `--cleanup --sweep` also removes owned rows left
on stale or renamed ports. The topology runs current-port cleanup on a
QoS-disabled start and runs the owned-row sweep when it exits, before
`net.stop()`, so interrupted or renamed runs are reconciled without touching
unrelated QoS configuration. Unsupported ports produce a warning and topology
startup continues; verify the configuration before relying on QoS. The
controller queries each switch
port's OpenFlow queue configuration and emits `set_queue` only for queue IDs
confirmed on that egress port; otherwise it logs a warning and forwards with
plain output (DSCP marking remains independent). You can disable setup and
controller queue/DSCP actions together with `SDN_QOS_ENABLED=0`.

Default per-port HTB capacity is 100,000,000 bps. Queue minimum and maximum
rates are:

| Queue ID | Class | Minimum rate | Maximum rate |
| ---: | --- | ---: | ---: |
| 1 | Emergency | 20 Mbps | 100 Mbps |
| 2 | Rescue | 30 Mbps | 100 Mbps |
| 3 | Best effort (public and services) | 10 Mbps | 100 Mbps |

The total minimum is 60 Mbps, below the configured 100 Mbps capacity. Set
`SDN_QOS_LINK_BPS`, `SDN_QOS_EMERGENCY_MIN_BPS`,
`SDN_QOS_EMERGENCY_MAX_BPS`, `SDN_QOS_RESCUE_MIN_BPS`,
`SDN_QOS_RESCUE_MAX_BPS`, `SDN_QOS_BEST_EFFORT_MIN_BPS`, and
`SDN_QOS_BEST_EFFORT_MAX_BPS` before starting the topology to change rates.
The setup validates positive capacity, valid per-queue min/max rates, and
minimum-rate sum before changing OVSDB. The same settings can be passed through
`scripts/run_topology.sh` to its `sudo` process.

The topology waits for controller link/port discovery before opening the
Mininet CLI. `SDN_STP_STARTUP_WAIT` controls that delay in seconds (default
`30`); despite the historical name, OVS STP is disabled and the wait covers
managed-broadcast and discovery readiness. `scripts/run_topology.sh` forwards
the variable through `sudo`, and rejects non-numeric, negative, or non-finite
values before launching. Set it only when the default needs adjustment:

```bash
SDN_STP_STARTUP_WAIT=5 bash scripts/run_topology.sh
```

For each IPv4 forwarding rule, the controller installs the class-specific
DSCP set-field action (46, 34, or 0), then `set_queue:<id>`, immediately
followed by `output:<port>`. This is done for every switch hop, including the
first packet's PacketOut. The existing emergency cookie, exact match, ON/OFF
REST contract, and barriers are preserved; ON still installs the priority-300
path rule, and OFF removes only emergency-cookie flows. With QoS disabled,
classification logs remain available but forwarding uses ordinary output
actions without DSCP/queue actions.

Inspect configured OVS QoS and queues from a Linux/WSL shell while Mininet is
running:

```bash
sudo ovs-vsctl get Port s1-eth1 qos
qos_id=$(sudo ovs-vsctl get Port s1-eth1 qos)
sudo ovs-vsctl list QoS "$qos_id"
sudo ovs-vsctl list Queue
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | grep -E 'set_queue|ip_dscp'
sudo ovs-ofctl -O OpenFlow13 queue-stats s1 1
```

Generate representative flows at the Mininet prompt (start a corresponding
server on each destination first):

```text
h1 iperf -s -p 5001 &
r1 iperf -c 10.0.0.1 -u -p 5001 -t 20 -b 20M
srv1 iperf -s -p 5202 &
r2 iperf -c 10.0.0.7 -u -p 5202 -t 20 -b 20M
h2 iperf -s -p 5203 &
p1 iperf -c 10.0.0.4 -u -p 5203 -t 20 -b 20M
```

Compare QoS enabled and disabled by stopping both processes and restarting
them between runs. For the disabled run, set `SDN_QOS_ENABLED=0` for both
controller and topology; for enabled, leave it unset or set it to `1`. Keep
traffic endpoints, durations, rates, and routing algorithm unchanged. Compare
iperf throughput and OVS queue counters. Controller classification logs and
flow actions confirm the selected class/queue mapping; only live OVS queue
counters and throughput tests validate runtime shaping. Unit tests validate
the classifier, configuration arithmetic, and action order only. No live QoS
bandwidth enforcement result is claimed here.

### Read-only live validation status API

The updated controller exposes `GET /topology/status`. It reports connected
switches, active physical/directed links, fresh utilization coverage, maximum
fresh utilization, current hybrid hysteresis state, routing mode, QoS state,
and emergency mode. It does not change controller or network state.

```bash
curl -s http://127.0.0.1:8080/topology/status | python -m json.tool
```

The endpoint is part of the updated controller package. Restart Ryu with the
updated source before using the new probes; an older already-running Ryu
process will continue serving only its previously loaded routes.

### Focused live probes

Run these commands at the existing `mininet>` prompt, from
`02_SDN_Implementation`, after confirming the requested controller mode and
waiting for all 18 utilization ports to become fresh. Each probe writes a
separate timestamped evidence directory under `evidence/phase9/`.

**Congestion-aware route change** (Ryu must be started with
`SDN_ROUTING_ALGORITHM=congestion`, QoS enabled):

```text
py exec(open('scripts/congestion_reroute_probe.py').read(), dict(globals(), net=net))
```

The probe sends a temporary UDP load along the currently selected S2 branch,
measures the OpenFlow TX-byte utilization, and checks whether a new H2-to-Srv2
flow selects the alternate route. It does not restart Ryu/Mininet, reconfigure
queues, or toggle links. A result of `NOT DEMONSTRATED` is not a pass.

**Hybrid hysteresis** (Ryu must be started with
`SDN_ROUTING_ALGORITHM=hybrid`, QoS enabled):

```text
py exec(open('scripts/hybrid_hysteresis_probe.py').read(), dict(globals(), net=net))
```

The probe generates temporary H1-to-H2 UDP load to reach at least 70%, the
60%-to-70% band, and below 60%; a fresh flow triggers a policy decision in
each phase. It records measured utilization, the route-scoped candidate
utilization and candidate paths from `hybrid_last_decision`, and the
controller's actual `hybrid_congestion_active` state. The exact boundary
assertions at 70.0%, 60.0%, and below 60.0% remain covered by
`tests/test_hybrid.py`.

**QoS throughput enforcement** (Ryu must have QoS enabled):

```text
py exec(open('scripts/qos_enforcement_probe.py').read(), dict(globals(), net=net))
```

The probe concurrently offers 50 Mbps each from R1, R2, and P1 to H1, then
records iperf2 receiver throughput/loss and queue 1/2/3 counter deltas on the
shared S1-H1 egress. It checks receiver rates against 80% of the configured
20/30/10 Mbps queue minimums, verifies matching `set_queue` flows, requires
positive queue byte/packet growth with a **zero queue-error delta**, rejects
failed/missing queue-stat captures and counter resets, and restores the
emergency mode that was active before the probe. Each class record includes
the error delta and the `any nonzero queue-error delta fails validation`
policy outcome. This validates the configured minimum-rate behavior under the
tested load; it is not a QoS-enabled-versus-disabled comparison.

**S1-S2 failover and recovery** (this is disruptive because it temporarily
brings one physical link down):

```text
py exec(open('scripts/phase9_link_recovery_probe.py').read(), dict(globals(), net=net))
```

The probe requires the updated `/topology/status` endpoint, does not restart
Ryu or Mininet, and restores S1-S2 in a `finally` block. It warms up each host
pair, measures three packets for each of the 56 directed pairs after stable
convergence, and records baseline, outage steady-state, and restored
steady-state results. It does not claim zero packet loss during the transition.
Run it only after explicitly accepting the temporary S1-S2 outage.

### Phase 8 link failure detection and recovery

The controller responds to OpenFlow `EventOFPPortStatus`, Ryu topology
`EventLinkDelete`/`EventLinkAdd`, and datapath disconnect events. Port-down,
link-down, STP-blocked, and administratively down states immediately exclude
the affected port from the route graph. A confirmed link-delete removes both
directed link records immediately. Switch disconnect removes its links and
learned host locations. A port restoration or confirmed link-add makes the
link eligible again, subject to current port/STP state. Empty or partial Ryu
link snapshots are treated as discovery delay and never erase known links by
themselves; explicit failure events control removal.

The controller records each learned flow's switch path and exact per-hop
match. Failure handling removes only normal-cookie rules on affected paths
(plus any normal-cookie rule outputting directly to the failed port), forgets
the matching ECMP/congestion assignment, clears link counter samples for
changed ports, and requests fresh statistics/queue configuration. Unaffected
installed paths remain in place. The next packet for an invalidated flow is
recalculated using the currently active graph. Dijkstra, ECMP, congestion, and
hybrid all share that graph; blocked or down links cannot be chosen. New links
are included after discovery confirms them. Congestion modes safely use their
existing static fallback until fresh counter deltas are available.

Emergency rules use the same active path calculation. A topology change while
emergency mode is ON removes stale emergency-cookie rules and installs the
new path, or emits an explicit error log and leaves no emergency-cookie rule
if no active R1-to-H1 route exists. A REST ON request without a path returns
HTTP 503; the existing REST status reports configured ON/OFF mode and is not
a separate path-health endpoint. Emergency ON/OFF cookie, priority 300, exact
R1-to-H1 UDP destination-port-5001 match, and barrier behavior remain
unchanged. In this topology R1 and H1 both attach to S1, so an inter-switch
failure does not move their local emergency path. Alternate emergency-path
testing requires moving one endpoint to another switch in a future topology
change; this phase does not alter their placement.

After a port/link change the controller re-queries OpenFlow queue IDs on
affected switches. Rerouted normal and emergency rules use `set_queue` only
when the queue ID is confirmed for the selected egress port. If it is absent,
the controller logs the port and forwards without the queue action while
retaining IPv4 DSCP marking. OVSDB queue setup remains repeatable through the
topology launcher; verify queue counters on the actual alternate egress ports
before claiming bandwidth enforcement.

#### Reproducible Mininet failure/recovery procedure

Run the controller and topology in separate WSL/Linux terminals from this
directory. Keep the same routing algorithm and QoS settings for the run. The
topology launcher configures queues before opening the Mininet CLI. At the
Mininet prompt, establish baseline connectivity:

```text
nodes
net
pingall
h1 ping -c 3 -W 1 10.0.0.4
p1 ping -c 3 -W 1 10.0.0.4
```

In another terminal, turn emergency mode on and start an H1 UDP listener:

```bash
python3 scripts/set_emergency_mode.py on
```

```text
h1 iperf -s -p 5001 &
```

Record a timestamp, fail the direct S1-S2 link (S1 port 4 ↔ S2 port 2), then
exercise public traffic from P1 to H2. The alternate candidate is
S1-S3-S4-S2; STP and current port state determine which links are active:

```text
sh date --iso-8601=ns
link s1 s2 down
h1 ping -c 8 -W 1 10.0.0.4
p1 ping -c 8 -W 1 10.0.0.4
```

During the failure, send the existing narrowly matched emergency traffic and
check that it continues on S1 (the selected failure is outside its local
path):

```text
r1 iperf -c 10.0.0.1 -u -p 5001 -t 8 -b 2M
```

Check the controller terminal for port/link failure, invalidated-flow,
alternate-route, emergency refresh, and any no-route errors. Inspect flows and
queue counters on the switches and ports named in those logs. Restore the
link, timestamp the action, and repeat connectivity checks:

```text
sh date --iso-8601=ns
link s1 s2 up
h1 ping -c 8 -W 1 10.0.0.4
p1 ping -c 8 -W 1 10.0.0.4
```

Inspect queue configuration and counters on the restored direct egress and
the alternate candidate egress ports:

```bash
sudo ovs-vsctl get Port s1-eth4 qos
sudo ovs-ofctl -O OpenFlow13 queue-stats s1 4
sudo ovs-vsctl get Port s1-eth5 qos
sudo ovs-ofctl -O OpenFlow13 queue-stats s1 5
sudo ovs-ofctl -O OpenFlow13 queue-stats s3 3
sudo ovs-ofctl -O OpenFlow13 queue-stats s4 2
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
sudo ovs-ofctl -O OpenFlow13 dump-flows s2
sudo ovs-ofctl -O OpenFlow13 dump-flows s3
sudo ovs-ofctl -O OpenFlow13 dump-flows s4
```

Check priority `300` and cookie `0xd15a57e` during emergency traffic. After
turning the mode off, verify emergency-cookie entries disappear while
normal-cookie routes remain:

```bash
python3 scripts/set_emergency_mode.py off
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
```

Capture actual controller output, Mininet pings, timestamps, flows, and queue
counters in a new run-specific directory such as
`evidence/phase8-YYYYMMDD-HHMMSS/`; do not overwrite historical evidence.
These commands are procedures, not reported test results. Limitations include
R1/H1 sharing S1, STP potentially leaving no active alternate path, and
platform-dependent OVS HTB/queue support.

The existing REST endpoints and success response bodies are preserved:
`GET /emergency/status`, `POST /emergency/on`, and `POST /emergency/off`.
ON still waits for each connected switch's OpenFlow barrier acknowledgement;
it reports HTTP 503 if R1/H1 have not been discovered, no active path exists,
or a switch rejects/times out a flow update. OFF deletes only flows tagged
with the emergency cookie, leaving normal learned forwarding intact.

Emergency matching remains specific to UDP from R1 (`10.0.0.2`) to H1
(`10.0.0.1`) with destination port `5001`. Its priority-300 rule is installed
on each switch along the active R1-to-H1 path, with the correct ingress and
egress port at each hop. In this Phase 1 topology R1 and H1 both attach to S1,
so that path currently contains only S1. R2/H2 traffic is not classified as
emergency; extending the source/destination classification is later work.
Emergency priority demonstrates rule selection. It does **not** reserve
bandwidth, guarantee lower latency, or guarantee delivery.

Run the standalone routing unit tests from this directory with:

```bash
python -m unittest discover -s tests -v
```

## Compatibility and platform

- The controller uses Ryu 4.34 and OpenFlow 1.3; the Mininet switches are
  configured for OpenFlow13.
- The verified project environment is Ubuntu 26.04.1 under WSL2, Python
  3.9.25 in Conda environment `sdn-ryu`, Ryu 4.34, Mininet 2.3.0, and Open
  vSwitch 3.7.1.
- Mininet and Open vSwitch run inside Ubuntu/WSL2 or another Linux environment.
  Windows PowerShell and Windows Python cannot run Mininet's Linux namespaces.
- These instructions use the existing Conda environment and do not create or
  activate a `.venv`.

## Installation

Mininet and Open vSwitch are Linux system packages. For a new Ubuntu setup,
install them with:

```bash
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf tcpdump iproute2 util-linux
sudo systemctl enable --now openvswitch-switch
```

Create an isolated Conda environment for the controller. First change to this
folder; replace the placeholder with the location where you checked out the
project:

```bash
cd /path/to/Dynamic-Disaster-Management-Network/02_SDN_Implementation
conda create --name sdn-ryu python=3.9 -y
conda activate sdn-ryu
python -m pip install -r requirements.txt
python scripts/patch_ryu_eventlet_compat.py
python -c 'import eventlet, ryu.app.wsgi; print(eventlet.__version__)'
ryu-manager --version
```

The tested Python runtime is 3.9.25. Requirements pin Ryu 4.34 and Eventlet
0.40.4. Ryu 4.34 imports the Eventlet `ALREADY_HANDLED` symbol removed in
Eventlet 0.30.3; the explicit, idempotent installer adapts the installed Ryu
WSGI class to Eventlet's `WSGI_LOCAL` API. It refuses other Ryu/Eventlet
versions or an unrecognized Ryu source file, so rerun it only after installing
the pinned requirements. It changes only
`<environment>/site-packages/ryu/app/wsgi.py`, not project controller code.

Eventlet 0.40.4 is above the fixed version for CVE-2023-29483, avoiding the
known-vulnerable Eventlet 0.30.x workaround. Eventlet is in maintenance mode
and emits a deprecation warning; Ryu 4.34 is also an older framework. A
maintained Ryu replacement is not part of this project. The compatibility
installer was verified by imports, the Ryu version CLI, and an in-process
WSGI-local response check; it does not prove a live controller startup.

The topology launcher uses the system Python where Mininet is installed; the
controller and REST helper use the active Conda environment. Do not upgrade
packages in an environment currently serving a live network; prepare a new
environment and switch during a planned maintenance window.

### WSL2 path examples (replace for your checkout)

Use your own checkout location and Conda install paths. In each Ubuntu
terminal, set the working directory:

```bash
cd /path/to/Member2-Independent-Workspace/02_SDN_Implementation
```

In controller/helper terminals, if Conda is not initialized automatically,
load this machine's Conda shell setup before running `conda activate`:

```bash
source "$HOME/miniconda3/etc/profile.d/conda.sh"
```

## Setup and execution

Use separate Ubuntu terminals, with the working directory set to
`02_SDN_Implementation` (the portable location depends on where you checked
out the project; the example path is shown above).

**Terminal 1 — controller**

```bash
conda activate sdn-ryu-final-validation-20261203
python --version
ryu-manager --version
bash scripts/start_controller.sh
```

Leave this terminal running. The REST API listens at `127.0.0.1:8080`. After
the topology starts, the Ryu log should report each switch connected using
OpenFlow 1.3. The launcher enables `--observe-links` for switch-link discovery.
Do not start a second controller on these ports.

**Terminal 2 — topology**

```bash
bash scripts/run_topology.sh
```

This invokes `sudo` because Mininet creates network namespaces and configures
Open vSwitch. Enter your Ubuntu sudo password if prompted. Keep this terminal
open at the `mininet>` prompt. Do not run a second topology while this one is
active.

Inspect the running topology at the Mininet prompt with:

```text
nodes
net
dump
```

`net` lists host and switch links with their interface names; compare them to
the host and switch port tables above. To inspect OVS bridge ports from that
prompt, use `sh ovs-vsctl show`.

After changing controller code, stop the topology with `exit` and stop the
controller with Ctrl+C. Restart Terminal 1 first, then Terminal 2, so Ryu is
listening before the switch starts.

## Testing

### Automated tests and syntax checks

In the `sdn-ryu` environment, install the test runner if needed and run the
unit/regression suite from this folder:

```bash
python -m pip install pytest
python -m pytest -q tests
python -m compileall -q controller topology scripts tests
bash -n scripts/start_controller.sh
bash -n scripts/run_topology.sh
```

Use the explicit `tests` path: the preserved root-level `test_results.txt` is
historical UTF-16 evidence and should not be collected as a test module. These
checks do not require restarting or connecting to the live Mininet topology.

### Ping connectivity

At the `mininet>` prompt, run:

```text
pingall
```

Run `pingall` to test all 56 directed source/destination pairs among the eight
hosts. It generates ARP and IPv4 traffic for host discovery. In Terminal 1,
confirm eight distinct `Discovered host` log entries with the expected IP,
switch, and host-facing port. Repeat `pingall` after STP has converged and
before launching a background iperf server. Run these direct checks too; each
should report 0% packet loss:

```text
h1 ping -c 2 -W 1 10.0.0.8
h2 ping -c 2 -W 1 10.0.0.1
r1 ping -c 2 -W 1 10.0.0.7
r2 ping -c 2 -W 1 10.0.0.6
p1 ping -c 2 -W 1 10.0.0.5
p2 ping -c 2 -W 1 10.0.0.4
srv1 ping -c 2 -W 1 10.0.0.2
srv2 ping -c 2 -W 1 10.0.0.3
```

For the required direct path checks, run these at the `mininet>` prompt after
the host-discovery `pingall`:

```text
h1 ping -c 2 -W 1 10.0.0.4
r1 ping -c 2 -W 1 10.0.0.1
p1 ping -c 2 -W 1 10.0.0.6
srv1 ping -c 2 -W 1 10.0.0.8
```

Confirm each result and inspect Terminal 1 for a `selected route` log showing
the algorithm, switch path, cost, and equal-path count. Inspect learned
per-hop rules with
`sudo ovs-ofctl -O OpenFlow13 dump-flows s1` (repeat for the switches named in
the selected route); match `priority=100`, source/destination MACs, `in_port`,
and output port against the route and topology port table. `pingall` remains
the complete all-pairs test. If Mininet reports `fping: command not found` or
cannot parse ping output, use direct checks to diagnose paths; do not treat a
partial set as a full eight-host connectivity pass.

### Comparing Dijkstra and ECMP in Mininet

Stop the topology with `exit` and stop the controller with Ctrl+C before
changing algorithms. Start the controller with the default Dijkstra baseline:

```bash
unset SDN_ROUTING_ALGORITHM
bash scripts/start_controller.sh
```

In Terminal 2, start the topology with `bash scripts/run_topology.sh`, run
`pingall`, then repeat the four direct path checks above. Stop both processes,
start ECMP in Terminal 1, and restart the topology in Terminal 2:

```bash
SDN_ROUTING_ALGORITHM=ecmp bash scripts/start_controller.sh
```

```bash
bash scripts/run_topology.sh
```

For multiple distinct flows, start UDP servers on H2 and send separate H1
flows to them:

```text
h2 iperf -s -u -p 6001 &
h2 iperf -s -u -p 6002 &
h2 iperf -s -u -p 6003 &
h1 iperf -c 10.0.0.4 -u -p 6001 -t 3
h1 iperf -c 10.0.0.4 -u -p 6002 -t 3
h1 iperf -c 10.0.0.4 -u -p 6003 -t 3
```

Confirm ECMP logs show the same active equal-cost path count and that distinct
flow tuples select different paths when multiple equal-cost paths exist. Dump
flows on the switches in each logged path and compare the UDP port matches and
output ports. STP can leave this topology with a single active path; if logs
report `equal_cost_paths=1`, ECMP has no alternate path to distribute across.
Do not interpret a single-path result as ECMP distribution. Stop the servers
with `h2 pkill -x iperf` when finished.

### Emergency ON/OFF mode and flow-table verification

In terminal 3, use the same working directory and Conda environment as
Terminal 1. Generate host traffic with `pingall` first so R1 and H1 are learned.

```bash
conda activate sdn-ryu-final-validation-20261203
python3 scripts/set_emergency_mode.py status
```

Expected output is `Emergency mode: OFF`. Run `pingall` while OFF and inspect
normal forwarding on a switch:

```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
```

Enable emergency mode, then inspect the emergency cookie on all switches:

```bash
python3 scripts/set_emergency_mode.py on
for sw in s1 s2 s3 s4 s5 s6; do
  echo "$sw"
  sudo ovs-ofctl -O OpenFlow13 dump-flows "$sw" | grep 'cookie=0xd15a57e' || true
done
```

The helper should report `Emergency mode: ON` only after all connected
switches acknowledge the update with OpenFlow barriers. The priority-300 flow
matches IPv4 source `10.0.0.2`, IPv4 destination `10.0.0.1`, UDP destination
port `5001`, and the route's `in_port`; its output action advances to the next
hop. R1 and H1 currently both attach to S1, so this topology has one emergency
flow on S1. A future multi-switch R1/H1 placement gets one matching flow per
switch on the discovered active path.

At the Mininet prompt, send matching UDP traffic and inspect the counter again:

```text
h1 iperf -s -u -p 5001 &
r1 iperf -c 10.0.0.1 -u -p 5001 -t 3
```

The priority-300 flow's packet and byte counters should increase. Turn the
mode off and confirm only emergency-cookie flows were removed:

```bash
python3 scripts/set_emergency_mode.py off
python3 scripts/set_emergency_mode.py status
for sw in s1 s2 s3 s4 s5 s6; do
  echo "$sw"
  sudo ovs-ofctl -O OpenFlow13 dump-flows "$sw" | grep -E 'cookie=0xd15a57e|cookie=0xd15a5701' || true
done
```

Expected status is `Emergency mode: OFF`; no `0xd15a57e` flow remains, while
learned priority-100 `0xd15a5701` flows remain. Run `pingall` again to verify
normal forwarding after OFF. Stop the background server:

```text
h1 pkill -x iperf
```

This demonstrates classification and rule priority; it does not establish
bandwidth reservation or lower latency.

`-O OpenFlow13` is important when querying an OpenFlow 1.3 switch. Run the
`ovs-ofctl` commands in a WSL Linux shell, not at the Mininet prompt.

## Historical verification record (original three-host topology)

These checks were run in the stated WSL2 environment for the original
single-switch, three-host topology. They are retained as historical evidence
and do not verify the expanded Phase 1 topology:

- Python 3.9.25 and Ryu 4.34 were queried from the active `sdn-ryu` Conda
  environment. The running controller's REST status initially returned OFF.
- Ubuntu 26.04.1 and Open vSwitch 3.7.1 were confirmed. OVS showed `s1`
  configured for OpenFlow13 and connected to `tcp:127.0.0.1:6653`.
- Initial `pingall` returned `0% dropped` (6/6 received).
- Emergency ON returned after the barrier acknowledgement and installed
  cookie `0xd15a57e`, priority 300, UDP, source `10.0.0.2`, destination
  `10.0.0.1`, destination port 5001, output port 1.
- iperf 2.2.1 sent rescue-to-hospital UDP traffic; the emergency rule counter
  increased to 270 packets and 408240 bytes.
- Emergency OFF removed the priority 300 entry. All six priority 100 IPv4
  entries and the priority 10 ARP entry remained. Six direct pings afterwards
  each reported 0% packet loss.
- A later `pingall` after the UDP test did not produce a reliable result:
  background iperf output interfered with ping parsing and Mininet reported
  `fping: command not found`. Stop the server and use the direct-ping fallback
  above for a clean post-traffic connectivity check.

## Evidence collection

Capture real evidence from the Linux VM after running the demo; do not fill in
screenshots or logs with expected output. Suggested files to save in a local
evidence directory (not required by the source code):

1. Screenshot of the Ryu terminal showing switch connection and protocol.
2. Screenshot of `pingall` showing the actual packet loss result.
3. Terminal capture of the ON/status/OFF helper responses.
4. `sudo ovs-ofctl -O OpenFlow13 dump-flows s1` output with emergency ON and
   again with it OFF.
5. Optional: client/server output for the UDP port 5001 example.

For text logs, redirect commands to files, for example:

```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | tee flows-emergency-on.txt
```

Include the OS, Mininet, Open vSwitch, and Ryu versions with any submitted
evidence. The expected outputs above are guidance only; they are not reported
test results.

## Troubleshooting

- **Controller helper cannot connect:** check that terminal 1 is running and
  that local ports 6653 (OpenFlow) and 8080 (REST) are available.
- **Switch does not connect:** confirm the topology's controller address is
  `127.0.0.1:6653`, OVS is running, and both sides use OpenFlow 1.3.
- **No emergency flow appears:** first run `python3 scripts/set_emergency_mode.py on`,
  and inspect the helper's error response and Ryu terminal for a FlowMod error
  or barrier timeout. Confirm the dump uses `-O OpenFlow13` and runs in WSL.
- **Ping fails:** verify all nine switch links and host ports, controller
  connection, OVS service, STP convergence, and host addresses. The topology
  must run with root privileges.
- **Emergency ON returns 503:** run `pingall` first; the controller needs to
  learn R1/H1 and discover their active path before it can install the flow.
- **`ovs-ofctl` reports a version mismatch:** include `-O OpenFlow13` exactly
  as shown.
- **Conda command is unavailable:** source
  `$HOME/miniconda3/etc/profile.d/conda.sh`, then run
  `conda activate sdn-ryu-final-validation-20261203`.

## Project files

- `controller/emergency_controller.py` — OpenFlow 1.3 learning/routing app and emergency API.
- `controller/routing.py` — pure Dijkstra and route-to-port helpers.
- `controller/congestion.py` — utilization and congestion cost helpers.
- `controller/hybrid.py` — hybrid algorithm selection and hysteresis policy.
- `controller/failures.py` — active link registry and affected-route helpers.
- `controller/qos.py` — traffic classification and queue/action helpers.
- `tests/test_dijkstra.py` — standalone routing unit tests.
- `tests/test_ecmp.py`, `tests/test_congestion.py`, `tests/test_hybrid.py`, and
  `tests/test_qos.py`, `tests/test_failover.py` — routing, classification,
  QoS, and failure-recovery helper tests.
- `topology/disaster_topology.py` — eight hosts, six OVS switches, fixed ports.
- `scripts/configure_ovs_qos.py` — repeatable OVSDB HTB queue configuration.
- `scripts/start_controller.sh` — controller launcher.
- `scripts/run_topology.sh` — privileged topology launcher.
- `scripts/set_emergency_mode.py` — emergency mode control/status helper.
- `requirements.txt` — pinned Ryu dependency.

## References

- [Ryu 4.34 OpenFlow 1.3 reference](https://ryu.readthedocs.io/en/stable/ofproto_v1_3_ref.html)
- [Ryu OpenFlow 1.3 example switch](https://github.com/faucetsdn/ryu/blob/master/ryu/app/example_switch_13.py)
- [Mininet download and installation guide](https://mininet.org/download/)
- [Mininet walkthrough](https://mininet.org/walkthrough/)

## Phase 9 live runtime validation record

Validation was run on 2026-11-20 in Ubuntu WSL 2. The documented environment
was present: Python 3.9.25, Ryu 4.34, Mininet 2.3.0, and Open vSwitch tools
3.7.1; the `openvswitch-switch` service reported active. The read-only OVS DB
query returned a permission error. `sudo -n true` reported that interactive
authentication is required. The user approved this test session, but the
interactive sudo credential was not available to the agent, so the Mininet
topology was not launched.

The Ryu controller did start through `scripts/start_controller.sh` with the
default Dijkstra selection and REST server at `127.0.0.1:8080`. Live API
results without connected switches were: status GET returned 200 and OFF;
ON and OFF POST each returned 503 with `No connected OpenFlow switch; mode
was not changed.`; status remained OFF. This confirms the no-switch error
response, not flow installation or emergency forwarding.

The complete existing unit suite ran under the Ubuntu Python 3.9 environment:
74 tests passed. It also ran under Windows Python 3.12: 74 tests passed. These
are unit tests, not Mininet/Ryu network integration tests. Bash syntax checks
passed for both launchers after the fixes below.

The first Linux launch checks exposed CRLF line endings in both shell scripts,
which made Bash parsing fail. A direct Ryu launch also showed that Ryu could
not import the local `controller` package. Within this directory only,
`scripts/start_controller.sh` and `scripts/run_topology.sh` were normalized to
LF; the controller launcher now adds its Member 2 root to `PYTHONPATH`. The
controller then started through the launcher. Its subprocesses did not exit
on the first Ctrl+C; the two PIDs created by this session were identified and
terminated, and ports 6653 and 8080 were confirmed closed. No topology, OVS
bridge, or network interface was changed by the validation session.
Historical evidence files were preserved.

Evidence from this run is stored in
[`evidence/phase9/20261120T143912Z/`](evidence/phase9/20261120T143912Z/):
environment observations, controller/API results, launcher diagnostics,
runtime blockers, and the full test output for both Python environments.

### Phase 9 continuation (2026-11-20)

The Ryu controller was started again through the fixed project launcher.
`GET /emergency/status` returned HTTP 200 with OFF, and listeners were present
on 6653 and 8080. No switch was connected at this point. Although sudo was
authenticated in the user's interactive WSL terminal, a Codex-launched WSL
process does not share that terminal's sudo authentication: `sudo -n true`
still required interactive authentication. The topology launcher was therefore
not run from this process. The controller remains available while waiting for
the baseline Mininet output from the authenticated terminal. `iperf` is
installed at `/usr/bin/iperf`; `iperf3` was not found. No performance test has
run in this continuation. See
[`evidence/phase9/20261120T144743Z/`](evidence/phase9/20261120T144743Z/)
for the continuation controller, sudo context, and tool-availability notes.

### Live-debugging continuation (2026-11-20)

Read-only process inspection confirmed Ryu PID 2150 and Mininet topology PID
2220. The live probe recorded six switches, eight hosts with the configured
IPs, 17 links with all endpoints up, six OVS bridges connected to Ryu, and
OVS QoS/Queue rows. The probe measured `pingall` at 100% loss; H1 pings to all
other hosts timed out, and host neighbor tables showed peer entries as
`FAILED`. REST status was HTTP 200 / OFF. Evidence is in
[`evidence/phase9/20261120T154901Z/`](evidence/phase9/20261120T154901Z/).

### Historical STP configuration investigation (superseded by the current controller-managed broadcast design)

The following records the intermediate STP-based design investigated on 2026-11-20. It is retained as history; it is not the current topology configuration. The current topology disables OVS STP and uses the controller-managed spanning forest described near the top of this README.

The topology requested `stp=True` while also setting `failMode="secure"`.
Inspection of the installed Mininet 2.3.0 `OVSSwitch.bridgeOpts()` showed it
adds `stp_enable=true` only when STP is requested with `failMode="standalone"`.
Thus the project's secure-mode switches were created without Mininet enabling
OVS STP. The nine-link fabric contains cycles, and the controller floods ARP
with `OFPP_FLOOD`; without loop prevention, the recorded ARP failures and
complete packet loss follow. No controller forwarding changes were made.

The targeted topology fix explicitly applies
`ovs-vsctl set Bridge <switch> stp_enable=true` after bridge creation, while
retaining secure fail mode, and waits 30 seconds by default before presenting
the CLI. A regression test covers the explicit OVSDB commands. All 76 unit
tests passed under Ubuntu Python 3.9.25; Python compilation, both shell syntax
checks, and `git diff --check` passed. The fix has **not** been tested on the
live network yet. The currently running topology predates this code change
and was left untouched. Analysis and test evidence are in
[`evidence/phase9/20261120T160047Z/`](evidence/phase9/20261120T160047Z/).

For a safe snapshot of an already-running Mininet topology, run the probe from
the existing Mininet prompt (do not start another controller or topology):

```text
py exec(open('scripts/phase9_live_probe.py').read(), dict(globals(), net=net))
```

The probe records actual host IP/MAC/interface and ARP state, links and ports,
process and listener state, OVS/STP/QoS configuration, flows before and after
ICMP probes, H1-to-host pings, `pingall`, controller REST status, and queue
statistics. It creates a new UTC timestamped JSON/Markdown evidence folder and
does not start or stop processes or change links/bridges. Run it only from the
current Mininet CLI, where the `net` object exists. It sends ICMP traffic, so
the controller may install normal forwarding flows during the probe.

### Basic topology connectivity PASS

After the Ryu-only restart, the user reported the latest live Mininet
`pingall` result as **0% packet loss (56/56 received)**; all eight hosts
successfully reached the other seven. This marks basic all-host topology
connectivity **PASS**. The result is recorded in
[`evidence/phase9/20261120T163718Z_ryu_restart/live_pingall_reported.txt`](evidence/phase9/20261120T163718Z_ryu_restart/live_pingall_reported.txt).
The report is user-provided; a raw Mininet terminal transcript and exact test
timestamp were not supplied. The same run's Ryu log records Dijkstra route
selections. This does not establish the ECMP, congestion, hybrid, emergency,
QoS, or link-recovery checks below.

### Phase 9 continued checks

The persistent Ryu capture at
[`evidence/phase9/20261120T163718Z_ryu_restart/`](evidence/phase9/20261120T163718Z_ryu_restart/)
records six OpenFlow 1.3 switch-feature events and 84 Dijkstra route decisions.
It also records 13 OpenFlow errors with type 2/code 10
(`OFPET_BAD_ACTION` / `OFPBAC_MATCH_INCONSISTENT`). Thus host reachability
passed, but complete per-flow rule installation is not established; the log
does not include the offending FlowMod payload needed to identify the exact
action/match pair.

The same Ryu access log records status GET, emergency ON, and emergency OFF
responses with HTTP 200, and controller mode transitions ON then OFF. This is
a **PASS for REST API behavior only**. The priority-300 flow, UDP/5001 counter
increase, and removal of only emergency flows were not verified in an ON/OFF
flow-table comparison. Ryu also logged queue IDs 0 through 3 in queue
configuration replies; actual set-queue application, counters, and bandwidth
enforcement remain **NOT TESTED**. ECMP, congestion-aware, hybrid, and live
link-failure/recovery tests also remain **NOT TESTED**. The active controller
selected Dijkstra; changing algorithms requires restarting Ryu, but not the
working Mininet topology.

The safest next validation is one run of the existing `phase9_live_probe.py`
from the current Mininet CLI. It leaves Ryu, Mininet, bridges, and links
running, repeats reachability probes, and saves post-traffic flow tables,
controller status, STP/QoS state, and queue counters in a fresh timestamped
folder. Inspect that snapshot against the Ryu `BAD_ACTION` entries before
testing link failure or making controller changes. The exact command is shown
above in this section.

### Remaining live checks

Basic connectivity and the emergency REST API ON/OFF responses are **PASS** at
the scope described above. The following remain **NOT TESTED**: ECMP flow
distribution, congestion and hybrid decisions under controlled runtime
conditions, priority-300 flow installation and counter increase, selective
emergency-flow removal, DSCP and queue actions on selected routes, queue
statistics or bandwidth enforcement, congestion-driven route changes, link
failure/recovery, iperf performance, and post-fix topology cleanup. Do not
infer these from the passing unit suite or from historical three-host evidence.

To continue after authenticating sudo locally in the WSL terminal, start the
controller and topology in separate WSL terminals from this directory:

```bash
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate sdn-ryu-final-validation-20261203
bash scripts/start_controller.sh
```

```bash
bash scripts/run_topology.sh
```

At the Mininet prompt, save actual output for topology and baseline connectivity:

```text
nodes
net
dump
pingall
h1 ping -c 3 10.0.0.4
r1 ping -c 3 10.0.0.1
p1 ping -c 3 10.0.0.6
srv1 ping -c 3 10.0.0.8
```

For each routing algorithm, restart both processes and repeat the same traffic
sequence, selecting `dijkstra` (unset/default), `ecmp`, `congestion`, or
`hybrid` with `SDN_ROUTING_ALGORITHM`. Capture controller route logs and
`sudo ovs-ofctl -O OpenFlow13 dump-flows sN` on each path switch. Confirm
queues with `sudo ovs-vsctl list QoS`, `sudo ovs-vsctl list Queue`, and inspect
egress queue counters before making a QoS enforcement claim. Use the existing
emergency procedure above to test UDP/5001 and the emergency cookie.

For failure testing, first identify a confirmed active switch-to-switch link
and save the baseline. At the Mininet prompt, take that link down (for example,
`link s1 s2 down` only if S1-S2 is confirmed active), repeat the same pings and
traffic, then restore it with `link s1 s2 up`. Capture controller link/route
logs and flow dumps after both transitions. For performance, start matching
iperf servers/clients only after baseline connectivity succeeds, and record
the actual reported throughput with the topology and offered load. Exit the
Mininet CLI normally so its `finally: net.stop()` runs; do not use a broad
`mn -c` cleanup that could affect unrelated Mininet users.

### Final validation continuation (2026-11-20)

The 23 captured OpenFlow type 2/code 10 (`BAD_ACTION / MATCH_INCONSISTENT`)
responses were decoded from their embedded FlowMods. The rejected rules were
priority-100 learned flows whose matches contained only ingress/source/dest
MAC fields while their action list marked IPv4 DSCP. The local MAC-learning
fallback now uses the protocol-aware match builder, including IPv4 ethertype,
addresses and protocol for parsed IPv4 packets. Non-IP packets stay L2-only.
Regression tests cover both cases. See
[`evidence/phase9/20261120T172432Z_fix_validation/flowmod_diagnosis.md`](evidence/phase9/20261120T172432Z_fix_validation/flowmod_diagnosis.md)
and the payload decoder in
[`evidence/phase9/20261120T171510Z/decode_flow_errors.py`](evidence/phase9/20261120T171510Z/decode_flow_errors.py).

The complete unit suite ran after the fix: **80 passed**. Python compilation,
the controller/topology launcher Bash syntax checks, and `git diff --check`
also passed. A guarded Ryu-only restart loaded the change as PID 7755; all six
switches reconnected and Mininet PID 5187 remained running. The new Ryu log is
[`evidence/phase9/20261120T172432Z_fix_validation/ryu.log`](evidence/phase9/20261120T172432Z_fix_validation/ryu.log).
Because no post-restart host traffic has yet been generated, the FlowMod fix
is **not live-verified** and post-fix connectivity is **NOT TESTED**.

For one consolidated diagnostic run from the existing Mininet CLI, use:

```text
py exec(open('scripts/phase9_final_validation.py').read(), dict(globals(), net=net))
```

This preserves running processes, captures the existing probe's host/link/IP,
ARP, STP, flows, queues, REST status, pingall and targeted ping data, and
snapshots the active Ryu stdout log when it is a file. It does not change
emergency mode or links. The script explicitly limits its claims: an
all-host ping does not establish algorithm comparison, emergency flow
counters, queue enforcement, or failure recovery.

Current final evidence status is updated below with the post-fix probe. The
prior restart and decoded defect report are in
[`evidence/phase9/20261120T172432Z_fix_validation/`](evidence/phase9/20261120T172432Z_fix_validation/);
the persistent checklist is [FINAL_VALIDATION_PROGRESS.md](FINAL_VALIDATION_PROGRESS.md).

### Post-fix live evidence and remaining matrix (2026-11-20)

The consolidated probe at
[`evidence/phase9/20261120T173113Z/`](evidence/phase9/20261120T173113Z/)
measured 0% packet loss (56/56), captured all 6 switch tables and queue
statistics, and observed 8 hosts, 6 switches, and 17 discovered link records.
The captured Ryu log after actual ping traffic contains **zero** OpenFlow
errors and **zero** `BAD_ACTION / MATCH_INCONSISTENT` events. All decoded IPv4
DSCP flows have IPv4 source/destination matches, while the L2-only learned
entries have no DSCP action. The live probe therefore **PASSes the targeted
OpenFlow fix** under ICMP traffic. Per-switch flow/queue counts are summarized
in [`evidence/phase9/20261120T173113Z/flow_queue_audit.md`](evidence/phase9/20261120T173113Z/flow_queue_audit.md).

That probe's queue counters showed 313 cumulative queue-2 packets and 524
queue-3 packets across switches, with zero queue errors. Queue 1 had no
packets because the probe sent no emergency UDP. These are observed queue
actions/counters under ICMP traffic; they do not demonstrate bandwidth
enforcement. **Dijkstra live forwarding is PASS**: the controller logged
route selections and the same probe captured learned rules with successful
all-host communication. Four STP ports were blocked in the captured topology,
and sampled Dijkstra routes reported one equal-cost path. ECMP distribution
has not been demonstrated.

A separate live API test at
[`evidence/phase9/20261120T173113Z/emergency_api_on_off.txt`](evidence/phase9/20261120T173113Z/emergency_api_on_off.txt)
returned HTTP 200 for status, ON, and OFF with connected switches and ended
OFF. Ryu logged the selected R1-to-H1 route and ON/OFF transitions without
FlowMod errors. The test did not capture the table while ON or generate UDP,
so priority-300 table counters and queue-1 traffic are still **NOT TESTED**.
The nonzero queue-2/queue-3 counters and corresponding `set_queue` actions
are **PASS for the captured ICMP traffic**; queue-1 and bandwidth enforcement
remain **NOT TESTED**.

[`scripts/phase9_runtime_matrix.py`](scripts/phase9_runtime_matrix.py) is a
single Mininet-CLI batch runner for live Dijkstra/ECMP/congestion/hybrid
selection, high then low H1-H2 offered loads for congestion/hybrid observations,
simultaneous emergency/rescue/public traffic with QoS enabled and disabled,
and S1-S2 failure/restoration. It saves
per-mode logs, flow tables, queue statistics, and offered-load output. It
requires the existing root Mininet CLI because it performs controlled
Ryu-only restarts and temporarily changes S1-S2 link state; it restores the
link and Dijkstra/QoS-on controller in its cleanup path. This runner has been
compiled but **has not yet been run live**. Until it produces evidence,
algorithm comparison, emergency flow/counter cleanup, QoS bandwidth
enforcement, and link recovery remain **NOT TESTED**. A high/low sample only
supports hybrid hysteresis if the resulting logs show the selected algorithm,
utilization, reason, and fallback around both transitions. The current observed
controller algorithm is Dijkstra; its route logs report one equal-cost path
for sampled endpoint pairs, so no live ECMP distribution has been shown.

### Runtime matrix review (2026-11-20)

The matrix was run against the existing Mininet topology and saved at
[`evidence/phase9/20261120T175449Z_runtime_matrix/`](evidence/phase9/20261120T175449Z_runtime_matrix/).
The raw JSON, six-switch snapshots, and all per-mode controller logs were
audited; see `report.md` and `matrix_audit.md` in that directory.

| Requirement | Result | Evidence |
|---|---|---|
| Dijkstra live forwarding | **PASS** | 0% `pingall` loss; 57 route selections in its Ryu log and installed forwarding flows on all six switches. |
| ECMP before fix | **FAIL** | 100% `pingall` loss; the ECMP branch raised `UnboundLocalError` (`cost` unassigned), 342 times, and installed almost no application flows. A fix and regression test now exist; post-fix live ECMP is **NOT TESTED**. |
| Congestion-aware mode | **PARTIAL** | 0% `pingall` loss and route selections were logged, but all 73 controller fallback records report missing/stale port utilization. This does not validate a congestion-driven route choice. |
| Hybrid mode | **PARTIAL** | 0% `pingall` loss. Most observed decisions safely fell back to Dijkstra for missing/stale utilization; the log also contains normal Dijkstra and high-utilization congestion decisions. ECMP selection and a controlled hysteresis transition are not established. |
| Emergency ON / exact UDP 5001 | **PASS** | API returned HTTP 200; S1 captured priority-300 match `in_port=2,nw_src=10.0.0.2,nw_dst=10.0.0.1,udp,tp_dst=5001`, DSCP 46, queue 1; its counter rose to 34,701 packets with zero receiver loss in the R1-to-H1 run. |
| Emergency OFF cleanup | **PASS** | After OFF, no priority-300 flow remained on any switch; normal `cookie=0xd15a5701` learned flows remained. API ended OFF. |
| OVS queue actions/counters | **PASS** | Live flow actions include `set_queue:1/2/3` followed by output; corresponding queue packet counters increased during class traffic. |
| QoS bandwidth enforcement | **NOT TESTED** | The QoS-disabled controller restart cleared learned state. The matrix took its snapshot and launched traffic without a baseline discovery `pingall`; its receiver outputs are incomplete/warned. Queue counters alone do not prove bandwidth enforcement. The runner now requires a clean baseline before the disabled-QoS snapshot/load, but that corrected comparison has not been rerun. |
| S1-S2 failure and restoration | **FAIL for connectivity recovery** | Link-down and link-restoration events were logged, and the matrix cleanup restored S1-S2. Yet `pingall` after 32 seconds down reported 28.57% loss and after restoration plus 32 seconds reported 10.71% loss. The captured Mininet output contains percentages only, so failed endpoint pairs are unavailable. This is persistent measured loss, not a passing transition. |
| OpenFlow error regression | **PASS for the captured matrix traffic** | No BAD_ACTION/MATCH_INCONSISTENT or other OpenFlow errors occurred in the Dijkstra, congestion, hybrid, emergency, link, or final-controller logs. ECMP's recorded failure was a Python exception, not a rejected FlowMod. |

The percentages map to separate post-wait `pingall` probes: Dijkstra 0.00%
loss; ECMP 100.00%; congestion 0.00%; hybrid 0.00%; S1-S2 held down for 32
seconds 28.57%; and S1-S2 restored followed by a 32-second wait 10.71%. The
matrix records that it restored the link and restarted Ryu on Dijkstra with
QoS enabled. In the current WSL session, Ryu PID 9131 is running and the
emergency status endpoint returns OFF. The final matrix log reports all six
switches connected with Dijkstra and QoS enabled. Live OVS state could not be
queried from this execution because noninteractive sudo is unavailable; use
the saved restored snapshot and topology events as evidence of restoration,
not a fresh live `ovs-vsctl` read.

The single genuine runtime defect found and fixed is the ECMP unassigned-cost
exception. `tests/test_ecmp.py` now checks that a selected ECMP path carries
its shortest-path cost; the complete unit suite then reported **81 passed**.
QoS-disabled preflight in `scripts/phase9_runtime_matrix.py` was also corrected
to discover hosts and require a clean baseline after controller restart; it
skips comparison traffic if baseline connectivity fails.
That is a test-harness correction; it does not turn the existing QoS-off sample
into valid evidence. See [FINAL_VALIDATION_PROGRESS.md](FINAL_VALIDATION_PROGRESS.md)
for the handoff checklist and outstanding live checks.

### Focused link recovery diagnosis and probe (2026-11-20)

The previous matrix log shows the S1-S2 port-down event invalidated 24 cached
normal routes. During the same outage, the controller's discovered graph fell
from 10 to 8 and then 6 directed links, and packet-in handling repeatedly
logged “No active route.” This is direct evidence that forwarding attempts
occurred while STP/LLDP presented a disconnected active graph; stale flows are
not the primary evidenced cause of the down-period losses. The log also shows
port-state and link add/delete churn during restoration. Because that run
captured only aggregate ping loss, it does not identify the lost host pairs or
prove when the recovered topology became stable. No controller failover
algorithm defect is confirmed by that evidence.

The old test waited a fixed 32 seconds and then ran only aggregate `pingall`.
The updated matrix runner waits for six switches and 10 directed spanning-tree
links to remain stable across consecutive samples; it captures pairwise pings,
OVS STP/link state, OpenFlow port descriptions, flow tables, controller topology
events, route decisions, and a timestamp for each phase. It also reports a
failure if stable topology or 0% packet loss is not achieved. To test only this
behavior without restarting Mininet or Ryu, run at the existing Mininet CLI:

```text
py exec(open('scripts/phase9_link_recovery_probe.py').read(), dict(globals(), net=net))
```

This focused probe temporarily takes S1-S2 down, restores it in a `finally`
block, and saves a new timestamped directory under `evidence/phase9/`. It
requires the S1-S2 link to exist and records topology convergence separately
from connectivity. The previous 28.57% and 10.71% results remain FAIL evidence;
the improved probe has not yet been run live.

Congestion sampling requires two port-counter replies to calculate byte
deltas. The controller polls every 5 seconds, while the old runner began
traffic after a 4-second reconnect delay; topology changes also clear affected
samples. Thus initial missing/stale fallbacks are consistent with measurement
warm-up, and the 47 recorded congestion route decisions show later samples
were usable. The old logs lack per-port readiness records, so the exact cause
of each of the 73 fallbacks cannot be reconstructed. New INFO readiness logs
report usable/total active inter-switch egress ports. Future congestion/hybrid
matrix runs now wait for complete fresh utilization for five seconds before
the baseline traffic probe; if readiness times out, the result remains
explicitly unready and must not be described as congestion routing success.
The follow-up automated suite passed **82 tests**, including the topology
readiness regression; Python compilation and `git diff --check` passed.
