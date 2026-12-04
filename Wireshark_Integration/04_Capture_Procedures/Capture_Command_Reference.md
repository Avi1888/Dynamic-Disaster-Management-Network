# Capture Command Reference

## Common capture template

This template applies to each scenario only after Member 2 confirms the live topology, capture point, interface name, and test procedure. No project capture has been performed here; WSL and the checkout's `02_SDN_Implementation` directory are unavailable.

```sh
IFACE='<verified-interface>'
SCENARIO='<scenario-label>'
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="Wireshark_Integration/08_Captures/Project/${SCENARIO}/${STAMP}_${SCENARIO}_${IFACE}.pcap"
mkdir -p "$(dirname "$OUT")"
sudo tcpdump -ni "$IFACE" -s 0 -w "$OUT"
```

Start the scenario only when the capture is running; stop with Ctrl+C and record the packet summary. Capture broad traffic unless Member 2 confirms a safe and appropriate capture filter. Do not start a duplicate topology or initiate a disruptive link test without the team's approved scenario procedure.

## Scenario matrix

| Scenario | What to coordinate and record | Suggested first offline display filters |
|---|---|---|
| Normal traffic | Baseline endpoints, traffic duration, controller mode, selected capture point. | `ip`, `icmp`, `tcp`, `udp` |
| Emergency traffic | Confirm the actual emergency generator and expected R1→H1 UDP/5001 flow with Member 2. | `udp.port == 5001`; then check observed IP addresses and ports. |
| Congestion | Confirm offered load, bottleneck/capture link, and Member 3's measurement interval. | `tcp`, `udp`, and verified endpoint filters. |
| Hybrid routing | Record the controller mode transition and the packets before/after it. | `ip` plus verified source/destination filters. |
| Link failure and recovery | Use only the team's approved test; record exact failure/restoration timestamps and controller/ping evidence. | `ip`, `icmp`, plus verified endpoints. |
| QoS comparison | Record QoS setting and compare captures made at the same confirmed point; inspect DSCP only when present. | `ip.dsfield.dscp == <observed-value>` after validating values; also use `udp` or `tcp` as appropriate. |

These are starting filters, not claims that matching traffic has already been captured. Confirm filter syntax against the team's Wireshark version and observed packet fields. `udp.port == 5001` does not by itself prove an emergency classification. A DSCP value alone does not prove queue enforcement. Do not claim VLAN tagging unless a VLAN header is observed and the design confirms it.

## Evidence naming and record

Use `YYYYMMDDTHHMMSSZ_<scenario>_<capturepoint>.pcap`. Keep each scenario in its corresponding `08_Captures/Project/` subdirectory. Log the capture interface, exact command, start/stop time, scenario settings, pcap name, packet count, and related controller/flow/queue/measurement evidence. Extract fields and analyze offline using [PCAP Transfer and Analysis](PCAP_Transfer_and_Analysis.md).
