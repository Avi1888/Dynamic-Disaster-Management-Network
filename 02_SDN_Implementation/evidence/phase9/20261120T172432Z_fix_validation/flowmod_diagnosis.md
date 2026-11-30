# Phase 9 FlowMod rejection diagnosis

## Captured evidence

Source: `../20261120T170637Z_ryu_restart/ryu.log`, captured while Mininet PID
5187 and Ryu PID 7265 were running. The log contains 23 decoded
`OFPET_BAD_ACTION` / `OFPBAC_MATCH_INCONSISTENT` (type 2, code 10) responses.
The saved `decode_flow_errors.py` decodes each embedded OpenFlow 1.3 request
with the installed Ryu parser.

All 23 requests are priority-100 learned-flow additions. Each has only
`in_port`, `eth_src`, and `eth_dst` in its match, while its action list contains
`set_field(ip_dscp=0 or 34)`, `set_queue(2 or 3)`, then output. The OpenFlow
error is caused by setting the IPv4 DSCP field on a match that is not
constrained by `eth_type=0x0800`. These are normal classified IPv4 packets
that reached the local MAC-learning fallback, which had an L2-only match,
although the packet-out action correctly applied DSCP and queue actions.

## Targeted correction

The fallback now calls the same protocol-aware match builder used by routed
flows. Parsed IPv4 packets include IPv4 ethertype, source/destination IP and
protocol; parsed TCP/UDP packets also include their transport ports. Non-IP
fallbacks remain L2-only and do not receive IPv4 DSCP actions. Traffic
classification and queue selection are unchanged.

Regression tests cover IPv4 and non-IP match fields. Windows Python ran the
full test suite after the change: **80 passed**.

## Live status

A guarded Ryu-only restart loaded the correction. Ryu PID 7755 started with
persistent output at `ryu.log`; all six switches logged an OpenFlow 1.3
connection. Mininet PID 5187 remained running. The subsequent actual-traffic
probe in `../20261120T173113Z/` measured 56/56 pingall and captured all six
switch tables. Its Ryu log snapshot contains zero OpenFlow errors, including
zero type-2/code-10 errors. The table audit shows every DSCP-marking learned
IPv4 rule has IPv4 source/destination match fields; L2-only learned flows do
not have DSCP actions. The targeted correction is therefore **PASS under the
captured ICMP traffic**. Emergency UDP/5001 and unrelated transport traffic
remain outside this fix's live test.
