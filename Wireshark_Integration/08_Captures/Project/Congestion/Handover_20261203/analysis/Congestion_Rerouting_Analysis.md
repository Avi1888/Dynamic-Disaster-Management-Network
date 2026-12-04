# Congestion and Rerouting Analysis

## Source and integrity

- Main source: `../pcaps/congestion_rerouting.pcap` (S2 host-access capture per metadata).
- SHA-256: `35b92d1ba1984481be8fa79080e6d647863728d7db69f6ce3b4bb9e2079e77f6`
- Size: 553,996 bytes; TShark frames / main CSV rows: 372.
- First/last packet: 2026-12-03 18:50:33.193725 UTC – 18:51:15.429487 UTC; packet timestamp span 42.235762 s. Size/hash match the handover manifest.

## Packet analysis and filters

- Main capture: UDP 364 frames and ARP 8. UDP is 10.0.0.4 ↔ 10.0.0.8: two forward route-probe streams (181 packets each) with two replies total. The forward flows are 10.0.0.4:49044 → 10.0.0.8:57843 and 10.0.0.4:40238 → 10.0.0.8:57845.
- TShark filter `udp && ip.src == 10.0.0.4 && ip.dst == 10.0.0.8` matched 362 frames. CSV: `congestion_rerouting_packets.csv`.
- The main PCAP contains the route probes, not the high-rate load stream to 10.0.0.7. Its packet count cannot establish the offered load or loss.

## Load, congestion, and route evidence

[`congestion_reroute_results.json`](../../../Handover_20261203_shared/supporting/congestion_reroute_results.json) records a 40 s UDP load from H2 (10.0.0.4) to Srv1 (10.0.0.7), 285,329 datagrams sent and 285,328 received, with 186 datagrams reported lost (0.065% of received; the iperf text rounds this to 0%). The measured S2 port-4 rate was 86,346,675 bit/s (86.35% of the recorded 100 Mbit/s capacity), above the 70% validation target. This is measured load/utilization, rather than a conclusion based only on configured shaping.

Two S2 branch PCAPs ([eth4 capture](../supporting/branch_pcaps/congestion_s2_eth4.pcap), [eth3 capture](../supporting/branch_pcaps/congestion_s2_eth3.pcap)) corroborate the different route-probe outputs and have matching CSV exports:

- `congestion_s2_eth4_packets.csv`: UDP probe 49044→57843, 181 forward packets on S2 port 4 (S2→S5). The baseline flow table in the JSON also uses output port 4.
- `congestion_s2_eth3_packets.csv`: UDP probe 40238→57845, 181 forward packets on S2 port 3 (S2→S4). The after-load route table uses output port 3.

The before/after probes use different UDP five-tuples, so evidence shows the controller selected a different path for a new probe after the load sample; it does not prove that an already-established flow was moved mid-flow. The JSON records `rerouted=true` and a post-route maximum utilization of 86.30%. No link settings or traffic shaping were changed during the run.

## Evidence limits

Although load and route change are supported by measured throughput, OVS counters, flow outputs, and branch PCAPs, the main PCAP omits the load flow and cannot be used to time the 186 datagram losses. The handover's older [`orchestrator_results.json`](../../../Handover_20261203_shared/supporting/orchestrator_results.json) snapshot says `PARTIAL` with zero-packet captures; the dedicated later `congestion_reroute_results.json` and the included 372-frame/branch PCAPs are the evidence used here. GUI screenshots remain manual checklist items.
