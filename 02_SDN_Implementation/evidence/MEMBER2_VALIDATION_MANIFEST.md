# Member 2 validation evidence manifest

This manifest indexes only validation artifacts proposed for commit. The original evidence files are preserved unchanged. No PCAP/PCAPNG files are included; no Wireshark analysis is claimed.

## Current validation summary

- **Automated regression:** 218 tests passed; 8 dependency deprecation warnings. The raw test log is not in the proposed evidence set because it contains a local account path.
- **ECMP:** PASS for the tested flows. Ten TCP and ten UDP flows used both equal-cost paths; each protocol split 5/5 across S2-S4-S6 and S2-S5-S6. The included report and switch flow samples show per-hop consistency and counter increases.
- **Failover:** Convergence and restoration passed, but the run was not lossless: 176 sent, 169 received, 7 lost (3.97727% total). Included ping and flow/state snapshots retain the raw observations; the generated summary report/result JSON is excluded because it contains a local account path.
- **Flow expiry and emergency protection:** Live switch dumps and controller expiry event output show the normal H2-to-Srv2 flow expired, the matching normal rule disappeared, the priority-300 emergency flow remained, and the emergency rule disappeared after emergency mode was turned off.
- **Selector cleanup:** The live API did not expose the internal selector assignment or congestion-path dictionaries. Their retirement is verified by regression tests, not direct live introspection.
- **Repeat lifecycle:** Two controlled startup/shutdown cycles completed; included logs and topology status are from the successful repeat run.
- **Topology provenance:** The six-switch/eight-host mappings and link statuses in MEMBER1_WIRESHARK_HANDOFF.md were verified from live Mininet CLI output supplied in the conversation; all nine inter-switch links and both server links reported OK OK. No local transcript of those commands exists.

## Proposed committed evidence files

### ECMP run

- `evidence/final_live/20261203T112027.955830Z_ecmp/report.md`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample1_s1.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample1_s2.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample1_s3.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample1_s4.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample1_s5.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample1_s6.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample2_s1.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample2_s2.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample2_s3.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample2_s4.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample2_s5.txt`
- `evidence/final_live/20261203T112027.955830Z_ecmp/sample2_s6.txt`

### Failover run

- `evidence/final_live/20261203T112127.686625Z_failover/before.json`
- `evidence/final_live/20261203T112127.686625Z_failover/before_s1_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/before_s2_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/before_s3_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/before_s4_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/before_s5_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/before_s6_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/continuous_ping.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/down.json`
- `evidence/final_live/20261203T112127.686625Z_failover/down_s1_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/down_s2_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/down_s3_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/down_s4_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/down_s5_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/down_s6_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/restored.json`
- `evidence/final_live/20261203T112127.686625Z_failover/restored_s1_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/restored_s2_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/restored_s3_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/restored_s4_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/restored_s5_flows.txt`
- `evidence/final_live/20261203T112127.686625Z_failover/restored_s6_flows.txt`

### Flow expiry and emergency protection

- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_s1.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_s2.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_s3.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_s4.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_s5.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_s6.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/after_expiry_topology.json`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_s1.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_s2.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_s3.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_s4.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_s5.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_s6.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/before_expiry_topology.json`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/emergency_after_expiry_observed.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/emergency_off.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/emergency_on.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/emergency_on_after_discovery.txt`
- `evidence/final_live/20261203T112423Z_flow_expiry_emergency/flow_expiry_events.log`

### Repeat lifecycle and static checks

- `evidence/final_live/20261203T113744Z_repeat_lifecycle/ryu.log`
- `evidence/final_live/20261203T113744Z_repeat_lifecycle/topology.log`
- `evidence/final_live/20261203T113744Z_repeat_lifecycle/topology_status.json`
- `evidence/final_live/20261203T114119Z_final_quality/compile.log`
- `evidence/final_live/20261203T114119Z_final_quality/diff-check.log`

Failed attempts and artifacts containing a local account path remain preserved in the workspace but are not proposed for commit. No capture or Wireshark evidence is claimed.
