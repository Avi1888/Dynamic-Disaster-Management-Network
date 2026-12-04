# Phase 9 root-cause analysis

## Observations

- The user-run probe in `20261120T154901Z` measured 100% pingall loss and H1-to-host pings also timed out.
- All eight host IP/MAC pairs matched the topology's configured hosts; the Mininet object contained six switches and 17 links and every link endpoint reported up.
- OVS showed all six bridges attached to `tcp:127.0.0.1:6653` with `is_connected: true` and `fail_mode: secure`.
- Host neighbor tables showed FAILED entries for peer IPs.
- The captured flow tables had only a small number of normal rules while ARP and table-miss counters grew substantially.

## Confirmed configuration cause

The topology requests `stp=True` and `failMode='secure'`. Inspection of the installed Mininet 2.3.0 `OVSSwitch.bridgeOpts()` shows that Mininet adds `stp_enable=true` only when both STP is requested and fail mode is `standalone`. With the project's secure fail mode, its generated bridge options omit `stp_enable=true`. The 9 inter-switch links form cycles, and the controller floods ARP with OFPP_FLOOD; without OVS STP this causes the observed Layer-2 flooding/ARP failure.

## Targeted change

The topology startup now explicitly applies `ovs-vsctl set Bridge <switch> stp_enable=true` to each created bridge, preserving `fail_mode=secure`. It waits 30 seconds by default before opening the CLI so OVS STP can converge. The existing running topology was not modified. This fix is not yet live-validated.

The previous probe's combined Bridge query failed because OVS 3.7.1 has no `stp_status` column. The probe now reads Bridge `status` and Port `status` instead. Earlier evidence was preserved.
