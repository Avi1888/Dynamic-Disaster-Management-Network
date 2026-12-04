# Tcpdump Capture Guide

This procedure is a template for the confirmed project Linux/Mininet session. It has not been run here: WSL is not installed, and the local `packet-tracer` checkout has no `02_SDN_Implementation` directory. Coordinate with Member 2 and use the interface and capture point actually observed in the active session.

## Capture a scenario

From the Linux terminal that can see the selected interface, substitute the verified interface and scenario label. The command creates a UTC timestamped capture directory and writes full packets without a capture filter, allowing display filters to be applied later:

```sh
IFACE='<verified-interface>'
SCENARIO='<normal|emergency|congestion|hybrid|link-failure|qos>'
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="Wireshark_Integration/08_Captures/Project/${SCENARIO}/${STAMP}_${SCENARIO}_${IFACE}.pcap"
mkdir -p "$(dirname "$OUT")"
sudo tcpdump -ni "$IFACE" -s 0 -w "$OUT"
```

Run only after confirming the current interface, output path, permissions, and scenario window. Generate only the traffic agreed for that scenario. Press **Ctrl+C** to stop; record tcpdump's received/dropped packet summary, start and stop times, interface, and test notes. Verify the output exists and is non-empty before analysis. Do not label the supplied practice PCAP as project evidence.

If the intended Mininet host interface is inside a host namespace, a root-namespace `tcpdump` may not see it. Follow Member 2's approved namespace-specific procedure instead of guessing or moving the capture point.

## Capture safety and quality

- Keep capture to the agreed scenario and duration; stop immediately after the test window.
- Use `-n` to avoid name lookups, `-i` for the verified interface, `-s 0` for full packet capture, and `-w` for PCAP output.
- Prefer broad capture followed by offline display filters. Use a capture filter only when the scenario's protocol/host details have been verified and narrow capture is required.
- A packet trace alone does not prove controller decisions, queue behavior, throughput, or latency. Correlate it with approved controller/OVS logs and measurement records.
- Commands in this guide are untested templates in the current computer environment.
