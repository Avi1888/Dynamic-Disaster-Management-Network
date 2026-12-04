# Failover PCAP Analysis

Analysis date: 2026-12-04. This is command-line TShark analysis of the genuine handover PCAP. No GUI screenshots were created.

## Source and integrity

- Source archive: `member1_handover_20261203T192611Z-20261204T014333Z-1-001.zip`.
- PCAP: `pcaps/link_failure_recovery.pcap`.
- Scenario: ICMP from H1 (`10.0.0.1`) to H2 (`10.0.0.4`) while link `s1 s2` was taken down and restored.
- Capture point/filter from handover metadata: `s1-eth1`, `icmp and host 10.0.0.1 and host 10.0.0.4`.
- Size: 38,784 bytes. SHA-256: `d806133e3434dd237fe73658568d751bd79fe5559dfe336aa37589d41f8a8502`; this matches the handover manifest.
- TShark 4.6.9 decoded all 340 frames as ICMP over IPv4. Captured Ethernet frame length is 98 bytes.

## Packet findings

| Measure | Result |
|---|---:|
| Echo requests in PCAP | 172 (sequence 1–172) |
| Echo replies in PCAP | 168 |
| Requests without a corresponding reply in this PCAP | 4: sequences 109–112 |
| Frame numbers for those requests | 217–220 |
| Ping command summary for the full run | 177 sent, 173 received, 4 lost (2.26%) |

The last paired reply before the gap is sequence 108 at `2026-12-03T18:22:12.297948Z`. The four unanswered Echo Requests are:

| Frame | Sequence | Request timestamp (UTC) |
|---:|---:|---|
| 217 | 109 | `2026-12-03T18:22:12.401856Z` |
| 218 | 110 | `2026-12-03T18:22:12.505810Z` |
| 219 | 111 | `2026-12-03T18:22:12.609828Z` |
| 220 | 112 | `2026-12-03T18:22:12.713963Z` |

The first subsequent request/reply pair is sequence 113; the reply is frame 222 at `2026-12-03T18:22:12.817847Z`. The gap between the sequence 108 and 113 replies is about 519.9 ms. The four missing requests span about 312.1 ms.

## Correlation with the failover timeline

Member 2's JSON records the S1–S2 down request at `2026-12-03T18:22:03.149223Z` and restore request at `2026-12-03T18:22:12.301788Z` (9.153 seconds between requests). The first request after the down request, sequence 21, still received a reply at `18:22:03.239634Z`; the PCAP then shows paired replies through sequence 108, just before the restore request. The four unanswered requests (109–112) begin about 100 ms after the restore request. Thus the packet evidence places the loss in the **restoration/reconvergence transition**, not at the initial link-down event. Successful replies resume about 516 ms after the restore request.

The failover JSON reports topology stability after 4.046 seconds for the down phase and 4.061 seconds for restoration. The first packet reply after restoration occurs before the restoration stability timer completes. Treat these as separate observations: forwarding replies resumed quickly, while the topology monitor declared stable later.

The [Member 2 closeout commit](https://github.com/Avi1888/Dynamic-Disaster-Management-Network/commit/5c7f066b8e7c04f89e90ff43c5da80585f21e665) labels the 9.692-second interval from the last reply before the down request (sequence 20) to the first reply after the restore request (sequence 113) as “silence.” That label is not supported by the packet data: the PCAP contains paired replies for sequences 21–108 during that interval. The measured no-reply burst is the shorter gap between the sequence-108 and sequence-113 replies (about 519.9 ms), with four unanswered requests (109–112). Thus the 9.692 seconds is elapsed time across the down/restore test phases, not continuous packet silence.

The full ping log reports 177 sent / 173 received / 4 lost, which agrees with four missing reply sequences. The JSON's failure-window fields are explicitly estimates (91 sent, 87 received). A strict sequence interval from 21 through 112 contains 92 requests, 88 replies, and the same four missing replies, so the estimated window count is one lower in both sent and received. Use the exact full-run ping summary and packet sequence evidence; do not present the estimated 91/87 as an exact interval count without clarifying its boundaries.

## Capture limits and data-quality note

- The capture is at H1's access link (`s1-eth1`). It shows Echo Requests leaving H1 and whether Echo Replies return to H1, but cannot locate the loss inside the fabric or prove which alternate path carried a packet.
- The PCAP contains requests only through sequence 172. The ping log continues through sequence 177, with the final reply at `18:22:19.478053Z`; the PCAP ends at `18:22:18.957943Z`, about 520 ms earlier. Therefore the pcap does not contain the last five successful request/reply pairs. This does not alter the four observed missing replies, but the PCAP is shorter than the full ping run.
- TShark reports a PCAP duration of about 17.8 seconds, while `pcap_metadata.md` says approximately 20.6 seconds. The actual packet timestamp span is about 17.807 seconds; the metadata duration should be corrected if it is meant to describe this exact file.
- A supporting branch capture also contains unanswered requests 109–110. Its filename suggests an alternate-link capture, but the handover does not specify its interface/filter/time scope clearly enough to use it for path attribution.
- Four unanswered echo requests establish packet loss for this ICMP probe at this capture point. They do not prove that all application traffic was lost, nor identify the exact switch or link where loss occurred.

## TShark exports

- Full packet table: [`Failover_Packet_Analysis.csv`](Failover_Packet_Analysis.csv) (340 rows, 10 fields).
- Loss-window request rows: [`Failover_Loss_Window.csv`](Failover_Loss_Window.csv) (4 rows).

## Manual screenshot steps

No screenshot is included. For genuine GUI evidence, follow [Project Screenshot Guide](../../../../../07_Screenshots/Project_Screenshot_Guide.md): open this PCAP, apply `icmp && ip.addr == 10.0.0.1 && ip.addr == 10.0.0.4`, select frame 217 (request sequence 109) and frame 222 (first returning reply, sequence 113), and save the screenshots to the specified Link_Failure_Recovery folder.
