# Scenario Plan: Hybrid Routing

## Preparation now

- REQUIRED — CAN START NOW: prepare fields for controller utilization, selected mode, capture point, and flow path.
- WAIT FOR MEMBER 2: confirm hybrid mode, fresh utilization samples, and probe readiness.

## Capture plan

1. Record controller status before generating traffic.
2. Capture a known flow at an endpoint and, if its path is known, on the relevant fabric link.
3. During controlled load phases, record capture times and traffic commands.
4. Save controller /topology/status snapshots and route-selection logs for each phase.
5. Compare packets on verified interfaces with OVS per-hop flow entries.

The repository includes hybrid_hysteresis_probe.py, which creates temporary traffic and reads controller status. Its existence is not live-pass evidence; the handoff says live threshold transitions remain untested.

## Interpretation limit

A capture can show where packets traveled. It cannot identify whether Dijkstra, ECMP, or congestion routing selected the path. Attribute a transition only when controller status/logs and OVS flows support it.

## Status

PREPARE NOW, EXECUTE LATER — requires Member 2's hybrid session and coordination. No hybrid capture or threshold result was created.
