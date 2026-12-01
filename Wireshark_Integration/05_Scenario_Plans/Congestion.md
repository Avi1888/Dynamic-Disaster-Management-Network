# Scenario Plan: Congestion

## Preparation now

- REQUIRED — CAN START NOW: prepare fields for offered traffic, capture point, route logs, and Member 3 measurement reference.
- WAIT FOR MEMBER 2: confirm congestion mode, fresh utilization readiness, and active route/interface.

## Repository-provided example

The handoff uses iperf2, not iperf3. A documented load example is:

    h2 iperf -s -p 5201 &
    h1 iperf -c 10.0.0.4 -p 5201 -t 30

The repository also has a focused congestion_reroute_probe.py intended for the existing Mininet CLI. Member 2 should confirm when to use it; it generates temporary traffic.

## Capture plan

1. Record starting routing mode and controller status.
2. Choose an endpoint or inter-switch interface based on the live route. One fabric capture may miss packets after rerouting.
3. Capture baseline and agreed offered load with timestamps.
4. Inspect packet timing, protocol/port, TCP retransmissions/duplicate ACKs if TCP is used, and ICMP timing if pings are part of the run.
5. Record route decisions, utilization samples, before/after per-hop OVS flows, and Member 3's throughput/latency/loss results.

## Interpretation limit

Wireshark can show packet timing and which captured interface saw a packet. It cannot prove that the controller changed its route or selected congestion-aware routing. Use controller route logs/status and matching OVS flows. Packet timing alone is not an authoritative performance result.

## Status

PREPARE NOW, EXECUTE LATER — requires Member 2's confirmed mode and active route; performance conclusions require Member 3. No congestion capture was run.
