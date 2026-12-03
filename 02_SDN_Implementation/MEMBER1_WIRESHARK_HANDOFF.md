# Member 1 prerequisites from Member 2

Status: the host and switch interface mappings below are verified from live
Mininet evidence. Genuine PCAP captures are present in the timestamped
handover archive, with actual packet counts and SHA-256 hashes. tcpdump is
installed and verified (4.99.6, libpcap 1.10.6). Member 1 owns Wireshark/TShark
analysis, CSVs, screenshots, observations, and the final report.

This handoff covers only the independent Member 2 WSL workspace. The original team repository was not accessed or modified.

### Read-only preflight and subsequent live mapping

The earlier read-only preflight found no Mininet, mnexec, or Ryu process and no listeners on ports 6653 and 8080. At that time, unprivileged ovs-vsctl access failed with Permission denied, so no topology was started from that inspection context. The empty OVS state reported by the user at an earlier point was not treated as proof of the later state.

Subsequently, the user supplied the live Mininet nodes, net, links, and dump results in this conversation. The mappings and link statuses documented below reflect that supplied live CLI output. No local transcript was created or saved by this documentation update.


## 1. Environment, dependencies, startup, and shutdown

Verified:
- Ubuntu 26.04.1 LTS under WSL 2.
- Conda environment sdn-ryu-final-validation-20261203: Python 3.9.25, Ryu 4.34, Eventlet 0.40.4. Ryu/Eventlet imports and ryu-manager --version succeed; the compatibility adapter marker is present in that environment's Ryu WSGI module.
- Mininet 2.3.0; Open vSwitch 3.7.1.
- iperf 2.2.1 at /usr/bin/iperf.
- tcpdump 4.99.6 and libpcap 1.10.6.
- No Wireshark executable was found on the Windows PATH; Windows Wireshark availability/opening was not verified.
- Latest process and port check found no matching Ryu, Mininet, tcpdump, or iperf process and no listeners on 6653 or 8080.
- The user supplied authenticated OVS inspection: no bridges, QoS rows, or Queue rows. The OVS service itself was not changed.

The compatibility adapter has already been applied to the dedicated environment. For a newly created environment, install requirements and apply it explicitly:

~~~
python -m pip install -r requirements.txt
python scripts/patch_ryu_eventlet_compat.py
ryu-manager --version
~~~

It modifies only that environment's installed Ryu WSGI module. Do not apply it to system Python. Ryu 4.34 and Eventlet emit deprecation warnings; this compatibility adapter does not make Ryu a maintained framework.

Terminal 1, start the controller:

~~~
cd 02_SDN_Implementation  # from the workspace root
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate sdn-ryu-final-validation-20261203
SDN_ROUTING_ALGORITHM=dijkstra bash scripts/start_controller.sh
~~~

Choose dijkstra, ecmp, congestion, or hybrid in SDN_ROUTING_ALGORITHM before starting the controller. Do not start another controller while 6653 or 8080 is listening.

Terminal 2, start the topology; this launcher invokes sudo:

~~~
cd 02_SDN_Implementation  # from the workspace root
bash scripts/run_topology.sh
~~~

At the Mininet prompt, verify:

~~~
nodes
net
links
dump
pingall
~~~

In a third WSL shell, verify controller discovery:

~~~
curl -fsS http://127.0.0.1:8080/topology/status | python3 -m json.tool
~~~

Proceed only if six switches are connected and the controller reports 18 active directed inter-switch links. The interface/link map in Section 2 was verified from live Mininet CLI output supplied in this conversation; this documentation update did not start a topology.

For shutdown, stop foreground tcpdump jobs with Ctrl-C and wait for each summary; type exit at the Mininet prompt so the topology's own finally block runs; press Ctrl-C in the controller terminal. Then check:

~~~
ss -ltnp '( sport = :6653 or sport = :8080 )'
ps -eo pid,ppid,user,args | grep -E '[r]yu-manager|[m]nexec|[m]ininet|[t]cpdump|[i]perf'
sudo ovs-vsctl show
sudo ovs-vsctl list QoS
sudo ovs-vsctl list Queue
~~~

Never use mn -c, broad process termination, bridge deletion, or indiscriminate QoS cleanup. Leave the OVS service running.

## 2. Topology and interface map

The following mappings are verified from live Mininet nodes, net, links, and dump output supplied in this conversation. They are not inferred from topology source. No saved transcript of those CLI commands exists in the workspace.

Controller endpoint: 127.0.0.1:6653.

| Logical host | Mininet name | IP confirmed by live dump | Host interface | Connected switch interface |
|---|---|---|---|---|
| H1 | h1 | 10.0.0.1 | h1-eth0 | s1-eth1 |
| H2 | h2 | 10.0.0.4 | h2-eth0 | s2-eth1 |
| R1 | r1 | 10.0.0.2 | r1-eth0 | s1-eth2 |
| R2 | r2 | 10.0.0.5 | r2-eth0 | s3-eth1 |
| P1 | p1 | 10.0.0.3 | p1-eth0 | s1-eth3 |
| P2 | p2 | 10.0.0.6 | p2-eth0 | s4-eth1 |
| Srv1 | srv1 | 10.0.0.7 | srv1-eth0 | s5-eth1 |
| Srv2 | srv2 | 10.0.0.8 | srv2-eth0 | s6-eth1 |

| Link | Endpoint interfaces from live Mininet output | Reported link status |
|---|---|---|
| L1 | s1-eth4 ↔ s2-eth2 | OK OK |
| L2 | s1-eth5 ↔ s3-eth2 | OK OK |
| L3 | s2-eth3 ↔ s4-eth2 | OK OK |
| L4 | s3-eth3 ↔ s4-eth3 | OK OK |
| L5 | s2-eth4 ↔ s5-eth2 | OK OK |
| L6 | s3-eth4 ↔ s6-eth2 | OK OK |
| L7 | s4-eth4 ↔ s5-eth3 | OK OK |
| L8 | s4-eth5 ↔ s6-eth3 | OK OK |
| L9 | s5-eth4 ↔ s6-eth4 | OK OK |

All nine inter-switch links reported OK OK. The Srv1 and Srv2 host links also reported OK OK. The supplied live CLI output verified host connections and IP/interface mappings; no additional link-status claim is made for the other host links here.

After a safe startup, verify actual names from the live Mininet topology before substituting them into a capture command:

~~~
net
links
dump
sh ip -br link
sh ovs-vsctl list-ports s1
sh ovs-vsctl list-ports s2
sh ovs-vsctl list-ports s3
sh ovs-vsctl list-ports s4
sh ovs-vsctl list-ports s5
sh ovs-vsctl list-ports s6
~~~

The switch-side interfaces are in the root network namespace for this topology. Capture on those actual interfaces. For ECMP, capture both candidate paths at the S2 and S6 ends: S2-S4-S6 (L3 and L8) and S2-S5-S6 (L5 and L9). A file count does not prove path use; correlate packet timestamps/five-tuples with controller logs and the probe's flow dumps/counters.

## 3. Capture procedure

Use a real output path and a live-verified interface. Template:

~~~
sudo tcpdump -i <verified-interface> -nn -s 0 -U -w evidence/member1_wireshark/member2_<scenario>_<mode>_<UTC>_<interface>.pcap '<BPF-filter>'
~~~

Run one foreground capture per interface in separate WSL terminals for simultaneous path captures. Stop each capture with Ctrl-C. Do not use pkill. Confirm each PCAP is non-empty and readable:

~~~
ls -lh evidence/member1_wireshark/*.pcap
tcpdump -nn -r evidence/member1_wireshark/<actual-file>.pcap -c 10
~~~

Example BPF filters, usable only after verifying the target interface:

~~~
icmp and host 10.0.0.4 and host 10.0.0.8
udp and src host 10.0.0.2 and dst host 10.0.0.1 and dst port 5001
host 10.0.0.4 and host 10.0.0.8 and (tcp portrange 5300-5309 or udp portrange 5300-5309)
udp and dst host 10.0.0.1 and (dst port 5001 or dst port 5204 or dst port 5203)
icmp and host 10.0.0.1 and host 10.0.0.4
~~~

The five filters are respectively normal ping, emergency UDP, ECMP TCP/UDP, the three QoS streams, and failover ping.

## 4. Traffic and capture matrix

All commands below are existing project traffic generators or a basic host ping. Start the controller in the listed mode before starting Mininet. Capture commands require interfaces to be verified first.

| Scenario | Endpoints and traffic | Existing command | Capture and correlation | Previous status |
|---|---|---|---|---|
| Normal | H2 10.0.0.4 to Srv2 10.0.0.8, ICMP | Mininet CLI: h2 ping -c 5 10.0.0.8 | S2 host-facing port and actual routed egress; ICMP timestamps and echo/reply. Save matching flow dump. | Connectivity tested previously; PCAP pending |
| Emergency priority | R1 10.0.0.2 to H1 10.0.0.1, UDP dst 5001 | QoS probe command below; it turns emergency mode on and restores its previous mode | Verify S1 ports 2 and 1 live; filter UDP dst 5001. Collect S1 flow dump and queue-stats before/after. | API/flow behavior tested; PCAP pending |
| ECMP | H2 10.0.0.4 to Srv2 10.0.0.8, ten TCP and ten UDP five-tuples. TCP source ports 43000-43009, UDP source 44000-44009, destination 5300-5309. | Start Ryu with ecmp; Mininet CLI: py exec(open('scripts/ecmp_live_probe.py').read(), dict(globals(), net=net)) | Simultaneously capture L3/L8 and L5/L9 at verified S2/S6 interfaces. Save both probe flow samples and counters. | Live probe passed 10/10 TCP and 10/10 UDP, split 5/5 per protocol; no PCAP |
| Congestion reroute | H2 to Srv2, existing script generates UDP load on a selected branch; its port and rate are dynamic and recorded by the probe | Start Ryu with congestion; Mininet CLI: py exec(open('scripts/congestion_reroute_probe.py').read(), dict(globals(), net=net)) | Capture both candidate route branches; correlate the actual reported port/rate, route logs, flow tables, and counters. | Previously passed for tested load; no PCAP |
| Hybrid hysteresis | Background UDP H1 10.0.0.1 to H2 10.0.0.4 plus a trigger flow; the script creates temporary exact background rules | Start Ryu with hybrid; Mininet CLI: py exec(open('scripts/hybrid_hysteresis_probe.py').read(), dict(globals(), net=net)) | Capture verified S1-S2 link and the actual trigger path. Use the probe report for dynamic ports/rates and state phases. | Previously passed tested phases; no PCAP |
| Link failure/recovery | Continuous H1-to-H2 ICMP; script takes S1-S2 down temporarily and restores it in cleanup | Mininet CLI: py exec(open('scripts/failover_convergence_probe.py').read(), dict(globals(), net=net)) | Capture S1-S2 and verified alternate path at the same time; correlate ping timestamps, link state, and flow dumps. | Restored; prior result lost 7/176 packets; not lossless; no PCAP |
| QoS enabled | Concurrent UDP to H1: R1/5001, R2/5204, P1/5203; 40 Mbps offered each for 20 seconds | Mininet CLI: py exec(open('scripts/qos_enforcement_probe.py').read(), dict(globals(), net=net)) | Capture verified S1 H1-facing port and source access ports; collect flow and queue counters before/after. | Throughput/counters tested previously; no PCAP |
| QoS disabled comparison | Topology supports SDN_QOS_ENABLED=0 and applies its documented baseline cap. The QoS enforcement probe expects enabled queues and must not be reused unchanged. | No matched on/off live comparison is established in the current evidence. | Requires a separately controlled restart and matched traffic run; compare receiver rates/loss, flow actions, and queue/error counters. | Pending |

The existing QoS probe starts/stops its own iperf2 servers and clients. Do not manually launch duplicate servers. The failover and hybrid probes perform temporary network operations; run them only in the isolated test window, and inspect their saved reports and cleanup status.

## 5. What Wireshark can establish

Emergency classification verified in source: exact R1-to-H1 UDP destination port 5001, DSCP 46, queue 1, OpenFlow priority 300. Rescue classification: DSCP 34, queue 2, priority 200. Best effort: DSCP 0, queue 3, normal priority 100. Queue IDs and DSCP values are source-verified; each live capture still needs matching flow/counter evidence.

DSCP is carried in the IP header and is visible in packet capture. In Wireshark, inspect the IPv4 Differentiated Services field; display filter ip.dsfield.dscp == 46 selects emergency DSCP. Useful filters:

~~~
ip.src == 10.0.0.2 && ip.dst == 10.0.0.1 && udp.dstport == 5001
ip.dsfield.dscp == 46
tcp.port >= 5300 && tcp.port <= 5309
udp.port >= 5300 && udp.port <= 5309
icmp
~~~

A PCAP does not expose OpenFlow priority or prove which OVS queue handled a packet. Use flow dumps to verify priority and set_queue actions, and before/after OVS queue counters to support queue-use claims. For the tested emergency queue, the existing QoS probe reads S1 queue statistics on H1 access port 1.

Capture controller output and these supporting commands where applicable:

~~~
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
sudo ovs-ofctl -O OpenFlow13 dump-flows s2
sudo ovs-ofctl -O OpenFlow13 dump-flows s4
sudo ovs-ofctl -O OpenFlow13 dump-flows s5
sudo ovs-ofctl -O OpenFlow13 dump-flows s6
sudo ovs-ofctl -O OpenFlow13 queue-stats s1 1
~~~

## 6. Opening and transferring captures

No PCAP currently exists. To open a future capture from Windows, use File → Open and browse to this workspace's evidence/member1_wireshark/ directory through the WSL network location. The exact UNC path depends on the WSL distribution name and Linux account; opening it from Windows has not been verified. No Wireshark executable was found on the current Windows PATH. A separate Member 1 SDN environment is not required to inspect a real PCAP; it is required only to reproduce traffic or capture new runs. Compare size and hash after transfer; do not send credentials or virtual environments.

## 7. Prior evidence and missing deliverables

Earlier live evidence exists for ECMP, congestion, hybrid, enabled QoS, failover, flow expiry/emergency protection, and repeat lifecycle. Refer to MEMBER_2_HANDOFF.md and evidence/final_live or evidence/phase9. These are probe logs, flow dumps, REST responses, and queue statistics—not PCAPs.

This documentation audit did not start a topology or controller and did not run a packet capture. The live Mininet CLI output supplied in this conversation verifies all eight host mappings, all nine inter-switch endpoint pairs, and the reported link statuses; no local transcript was created. Immediate next steps:
1. Start the controller and topology from the documented terminals after confirming they remain idle.
2. At the Mininet prompt, save net, links, dump, and ip -br link output and verify six switches/eight hosts/18 directed links.
3. Build the final capture command from a verified interface name.
4. Capture one scenario at a time, retain the controller/flow/queue evidence, stop captures with Ctrl-C, verify each file is readable, and shut down normally.
5. Complete the QoS-off comparison only in a separate controlled cycle; no prior matched comparison is established.

## 8. Backup files and integration recommendation

These three backup snapshots are tracked at the current HEAD, unchanged, and not referenced by active Python or shell files:

| File | Size | Difference from current file | Recommendation |
|---|---:|---:|---|
| controller/hybrid.py.before_directional_fix | 1,843 bytes | 12 unified-diff lines vs controller/hybrid.py | Keep as historical; do not use as active module |
| controller/emergency_controller.py.before_directional_fix | 73,018 bytes | 325 unified-diff lines vs current controller | Keep as historical; do not use as active controller |
| scripts/hybrid_hysteresis_probe.py.before_directional_fix | 9,568 bytes | 113 unified-diff lines vs current probe | Keep as historical; do not execute as current probe |

No other backup/temporary filename patterns were found in the requested search. Do not delete or overwrite these tracked files. Identify them explicitly in Member 1 review so they are not mistaken for current implementation.

Branch: member2-final-implementation. HEAD at inspection: aca37c2, “Add Member 2 SDN implementation”. The worktree has uncommitted tracked changes and untracked scripts/tests/evidence. HEAD alone does not contain all current fixes.

Recommended integration:
1. Member 2 reviews the explicit file list and stages only intended implementation, docs, tests, and approved evidence.
2. Member 2 creates a normal commit and pushes that branch after manual review.
3. Member 1 reviews a PR/diff against the agreed target; resolve file overlaps explicitly.
4. Integrate using the team's normal reviewed merge process. Do not copy over the original repository, force-push, reset, or overwrite files.
5. Preserve the three backup files as archival until the team separately agrees otherwise.

No commit, push, merge, force-push, reset, or original-repository operation was performed.

## Final capture archive update (2026-12-03)

Member 2 refreshed a genuine Mininet capture archive at:

`/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member2_fresh_20261203T182134Z`

Start with `HANDOFF_MANIFEST.md`. Packet-bearing files include:

- `normal_traffic.pcap`
- `emergency_traffic.pcap`
- `ecmp.pcap`
- `link_failure_recovery.pcap`
- `hybrid_routing.pcap`
- `qos_enabled.pcap`
- `qos_disabled.pcap`

ECMP branch captures are in `logs/scenario_logs/s3_ecmp_s2_eth3_L3.pcap`
and `logs/scenario_logs/s3_ecmp_s2_eth4_L5.pcap`. The failover alternate-path
capture is `logs/scenario_logs/s5_failover_s1_eth5_alt.pcap`.

Congestion is explicitly limited: fresh congestion packets were not captured
because the probe stopped before load because OVS QoS was absent on `s2-eth3`.
Do not use the 24-byte shell files that were removed, or the prior 3931-packet
capture alone, as evidence of rerouting.

Topology source and image:

- `topology.dot`
- `topology.svg`

## Final repaired status (2026-12-03)

Member 1 can use these additional packet-bearing captures and evidence:

- Emergency repair capture:
  `evidence/member2_final_repair_20261203T185930Z/emergency_traffic.pcap`
- Congestion repair captures:
  `evidence/member2_final_repair_20261203T185019Z/congestion_rerouting.pcap`,
  `congestion_s2_eth3.pcap`, and `congestion_s2_eth4.pcap`

Final repaired statuses:

- **Congestion/rerouting:** PASS. Baseline `s2-s5-s6` port 4 changed to
  `s2-s4-s6` port 3 under measured 86.346 Mbps load.
- **Emergency:** PASS. R1→H1 UDP/5001, DSCP 46, priority 300, queue 1.
- **QoS enabled:** PASS. Live queue 1/2/3 counter and throughput evidence.
- **QoS disabled:** Existing packet-bearing capture and no-set-queue/DSCP
  validation remain usable.

Use
`evidence/member2_final_repair_20261203T185930Z/HANDOFF_MANIFEST.md`
for the exact repaired handoff index.

## Final closeout handover (2026-12-03)

Use:
`/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation/evidence/member1_handover_20261203T192611Z/`

Start with `handover_manifest.md`. The `pcaps/` directory contains all eight
required captures, and `supporting/` contains topology images/source,
controller/probe JSON, ping logs, flow statistics, and startup evidence.

PCAP packet counts:

| Capture | Packets |
|---|---:|
| normal_traffic.pcap | 20 |
| emergency_traffic.pcap | 4460 |
| ecmp.pcap | 86966 |
| congestion_rerouting.pcap | 372 |
| link_failure_recovery.pcap | 340 |
| hybrid_routing.pcap | 201633 |
| qos_enabled.pcap | 213637 |
| qos_disabled.pcap | 165264 |

The clean startup and final probe evidence is in
`evidence/closeout_startup_20261203T192344Z/`.

The topology high-resolution PNG is at
`evidence/member1_handover_20261203T192611Z/supporting/topology.png`,
with SVG and DOT beside it.

For Windows transfer, copy the complete handover directory first, then open the
PCAPs in Wireshark or TShark. Preserve the SHA-256 entries in
`handover_manifest.json` for integrity checks.
