# Official Wireshark Sample Practice

**Practice using a trusted sample capture – not actual SDN project evidence.**

## File and source

- Local file: `wireshark_sample_ipv4frags.pcap`
- Original sample name: `ipv4frags.pcap` (libpcap)
- Source page: [Wireshark SampleCaptures](https://wiki.wireshark.org/SampleCaptures)
- Direct attachment URL: [ipv4frags.pcap](https://wiki.wireshark.org/uploads/__moin_import__/attachments/SampleCaptures/ipv4frags.pcap)
- File size: 2,990 bytes
- SHA-256: `D0B1965AA0C7F9792EE1922F18B1C4E67A45F014FBD324C18DDA0DD280605EC4`
- Verification: TShark 4.6.9 opened and dissected all three frames.

The official page describes this as an ICMP Echo request (1400 bytes) and response with fragmentation, with MTU 1000 on one side. TShark showed three Ethernet/IPv4 frames: two fragments forming the request and one reply. The request is from `2.1.1.2` to `2.1.1.1`; the reply reverses those addresses. Frame 2 completes reassembly with frame 1 and decodes as ICMP Echo request (type 8, code 0). Frame 3 is ICMP Echo reply (type 0, code 0). Frame lengths are 1,010, 466, and 1,442 bytes. Timestamps are from 2017-10-02.

## Display filters tested against this file

| Filter | Matching frames | Result |
|---|---:|---|
| `icmp` | 2, 3 | Matched the decoded echo request and reply. The first fragment is not independently decoded as ICMP until reassembly. |
| `ip` | 1, 2, 3 | Matched all three IPv4 frames. |
| `ip.src == 127.0.0.1` | none | Valid filter, but this sample uses `2.1.1.2` and `2.1.1.1`, not loopback. |
| `ip.dst == 127.0.0.1` | none | Valid filter, but there is no loopback destination in this file. |
| `tcp` | none | No TCP packets are present. |
| `udp` | none | No UDP packets are present. |

The filter counts were obtained by running TShark display filters against the file. “No matches” means the expression was applied but no packet in this capture met it.

## CSV extraction

The actual fields for all three frames were exported to [`Practice_Packet_Analysis.csv`](../../06_Observation_Templates/Practice_Packet_Analysis.csv): frame number and time, source/destination IP, protocol, TCP/UDP port columns, frame length, and ICMP type/code. Port fields are blank because the sample contains only IPv4 and ICMP. ICMP type/code are blank on the first fragment because the ICMP header is in the next fragment.

## Screenshots and limits

No screenshots were created. The Windows Computer Use tool denied permission to launch Wireshark, so its GUI packet list, expanded details, and applied filter could not be captured. TShark did decode the packet details and verified the filters. To obtain the requested genuine GUI evidence, manually open this PCAP in Wireshark and save the packet list, expanded packet details, `icmp` filter, and CSV view under `07_Screenshots/Basic_Practice/`.

This file is sample traffic from Wireshark's collection, not traffic from the Dynamic Disaster Management Network. It does not establish anything about the project's routes, emergency policy, DSCP marking, queues, congestion, or failure recovery. Live Windows capture remains blocked by the Npcap permission/helper state described in `01_Setup/Environment_Inspection.md`; opening this saved file does not require Npcap.
