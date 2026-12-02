# Duplicate Ryu listener observation

Date: 2026-12-02 (read-only runtime checks, WSL2 Ubuntu)

## Observation

The existing Mininet session remained running. Two Ryu processes from the
authoritative project directory were listening with SO_REUSEPORT on both
127.0.0.1:6653 (OpenFlow) and 127.0.0.1:8080 (REST):

- PID 6411, started 13:36 UTC
- PID 7707, started 13:58 UTC

ss showed the six established switch connections owned by PID 6411.
PID 7707 had no established OpenFlow sessions. Repeated GET requests to
/topology/status returned either:

- PID 6411 state: 6 connected switches, 9 active physical links, 18 directed
  links, 18/18 usable utilization ports; or
- PID 7707 state: 0 switches, 0 links, 0 usable ports.

The two independent REST states share the same listening port, so a request
can reach either process. This reproduces the reported discrepancy where OVS
is connected but REST reports zero. Topology registration works in PID 6411;
the zero state is the unused duplicate controller's separate memory.

A read-only invocation of bash scripts/start_controller.sh returned exit 1
and reported that ports 6653/8080 were already listening. It did not start a
controller, stop either process, alter a bridge/link, or generate traffic.

## Correction

The launcher now takes a nonblocking flock lock and checks both TCP listener
ports with ss before starting Ryu. It fails closed when these checks are
unavailable and refuses an existing listener. Three regression tests cover
free ports, an existing listener, and a concurrent project launch.

Direct ryu-manager invocations bypass this project launcher guard. Use
scripts/start_controller.sh for future starts. The existing processes were
left untouched; reconcile the duplicate only when the Mininet session owner
can safely stop the stale instance.

## Existing live baseline evidence

evidence/phase9/20261202T134336Z/ records the same day's six-switch,
17-link Mininet baseline, 0% pingall loss, targeted pings, forwarding flow
tables, and queue counters. Those are earlier observations and are not a new
ping or throughput run from this read-only duplicate-listener check.
