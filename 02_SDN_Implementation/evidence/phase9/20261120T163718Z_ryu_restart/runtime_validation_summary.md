# Phase 9 runtime validation summary

## Basic connectivity — PASS (user-reported live result)

The user reports that the existing Mininet session's latest `pingall` returned
`0% packet loss (56/56 received)`, with all eight hosts reaching the other
seven. The raw Mininet terminal transcript and exact test timestamp were not
provided. See `live_pingall_reported.txt`.

## Dijkstra baseline — PARTIAL PASS

The captured Ryu log records 84 Dijkstra route decisions after live traffic
and records the selected switch path and cost. The all-host connectivity result
above passed. The same log has 13 OpenFlow errors (type 2, code 10), so this is
not a pass for complete flow installation. The OpenFlow 1.3 specification
defines this as `OFPET_BAD_ACTION` / `OFPBAC_MATCH_INCONSISTENT`: an action is
inconsistent with its match. The controller log does not include the offending
FlowMod data, so the exact action/match pair is not known yet. No controller
code was changed.

## Emergency REST ON/OFF — PASS for API behavior only

The captured Ryu access log records `GET /emergency/status` HTTP 200,
`POST /emergency/on` HTTP 200, and `POST /emergency/off` HTTP 200. Controller
messages record the R1-to-H1 route decision and transitions to ON and OFF.
There was no live UDP/5001 generator or ON-state flow-table capture in this
check. Priority-300 installation and counter increase remain unverified.

## QoS — CONFIGURATION RESPONSES ONLY

Ryu logs queue-configuration replies listing queue IDs 0 through 3 on the
queried ports. This confirms queue discovery responses, not that the selected
normal or emergency forwarding FlowMods were accepted, that set-queue actions
were applied, or that queue counters/bandwidth changed. The BAD_ACTION errors
make a post-traffic flow and queue-counter capture the next priority.

## Not tested live

ECMP flow distribution, congestion-aware route choice, hybrid decisions,
priority-300 emergency flow/counters, QoS action/counter behavior, and link
failure/recovery have not been live-tested. The active controller started with
the default Dijkstra algorithm. Changing `SDN_ROUTING_ALGORITHM` requires a
controller restart; the current Mininet topology need not be restarted for
that comparison.
