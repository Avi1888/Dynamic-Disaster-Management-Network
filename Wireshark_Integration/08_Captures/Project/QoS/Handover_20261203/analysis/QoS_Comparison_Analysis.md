# QoS Enabled/Disabled Analysis

## Source integrity and capture scope

Both captures are on S1's H1-facing access link and include UDP to H1 (10.0.0.1) on ports 5001, 5204, and 5203. Both hashes and sizes match the handover manifest.

| Capture | SHA-256 | Size | Frames / CSV rows | First–last packet (UTC) | Packet timestamp span |
|---|---|---:|---:|---|---:|
| `qos_enabled.pcap` | `8b2f0f01cf3ab68697280ec29af1e8233787866c62b0024a47b526e02329fe2f` | 326,437,360 B | 213,637 | 2026-12-03 18:22:26.410140 – 18:22:46.423832 | 20.013692 s |
| `qos_disabled.pcap` | `ec17b21723b91885f685e4f22f8d13b6439e01b04514f7883e6b6260c396bfc7` | 252,523,416 B | 165,264 | 2026-12-03 18:24:56.973878 – 18:25:17.011000 | 20.037122 s |

Handover metadata gives capture-run durations of 27.152 s and 24.566 s respectively. TShark filter `udp && ip.dst == 10.0.0.1 && (udp.dstport == 5001 || udp.dstport == 5204 || udp.dstport == 5203)` matched every frame in each PCAP.

## Packet DSCP and flow counts

| Class / endpoint | Enabled packets | Enabled DSCP | Disabled packets | Disabled DSCP |
|---|---:|---:|---:|---:|
| Emergency 10.0.0.2 → 10.0.0.1:5001 | 71,333 | 46 | 52,830 | 0 |
| Public 10.0.0.3 → 10.0.0.1:5203 | 71,224 | 0 | 52,721 | 0 |
| Rescue 10.0.0.5 → 10.0.0.1:5204 | 71,080 | 34 | 59,713 | 0 |

Protocols are UDP for all 213,634 enabled frames plus three CLASSIC-STUN-labeled frames; disabled has 165,264 UDP frames. CSV exports: `qos_enabled_packets.csv` and `qos_disabled_packets.csv`. TShark DSCP display filters matched enabled DSCP 46: 71,333; DSCP 34: 71,080; DSCP 0: 71,224; and disabled DSCP 0: 165,264. The enabled/disabled capture records distinct runs and packet totals, not a byte-for-byte controlled replay. DSCP differences demonstrate packet marking only; they do not by themselves prove queue enforcement.

## Configuration and enforcement evidence

The handover [`orchestrator_results.json`](../../../Handover_20261203_shared/supporting/orchestrator_results.json) documents enabled (`qos_enabled=true`) and disabled (`false`) runs. For disabled, it records no `set_queue`/DSCP actions in S1 and receiver rates of 31.0 Mbit/s emergency, 31.0 public, and 35.1 rescue.

The separate [`qos_results.json`](../../../Handover_20261203_shared/supporting/qos_results.json) run (2026-12-03 18:59:51–19:00:16 UTC, QoS enabled, 40 Mbit/s offered per class) records switch flows with DSCP and `set_queue`: emergency DSCP 46/queue 1, rescue DSCP 34/queue 2, public DSCP 0/queue 3. Queue counters increased (60,282 / 71,263 / 33,658 packets) with zero queue errors. Its receiver measurements were 35.4 / 41.9 / 19.8 Mbit/s for emergency / rescue / public. The corresponding receiver logs report 0/60,282 emergency datagrams lost, 72/71,333 rescue datagrams lost (0.1%), and 202/33,858 public datagrams lost (0.6%). These are results from that separate validation run, not packet counts/loss inferred from the earlier enabled PCAP.

## Conclusions and limits

The captured DSCP markings agree with the documented enabled/disabled states. Separate OVS flow and queue-counter evidence demonstrates enforcement in the dedicated enabled test, while the disabled run documents no queue/DSCP actions. The PCAPs themselves are sender/access-link observations without receiver sequence numbers; they do not measure datagram loss or queue service. The runs differ in duration and total packet counts, so packet-count comparisons are not QoS performance comparisons. A strict same-load enabled/disabled throughput or loss comparison would need matched offered load, timestamps, and receiver-side results from both configurations. GUI screenshots remain manual checklist items.
