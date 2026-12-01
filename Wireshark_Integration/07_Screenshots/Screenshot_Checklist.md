# Screenshot Checklist

Save genuine screenshots under the matching folder in 07_Screenshots/. Keep practice screenshots separate from project scenarios. Add a note with date, scenario, filter, and capture filename. Never create/edit a screenshot to imply an unobserved result.

For the official practice PCAP, TShark analysis and CSV extraction succeeded. Genuine GUI screenshots were not created: Windows Computer Use denied permission to open Wireshark. A person can manually open `08_Captures/Practice/wireshark_sample_ipv4frags.pcap` and save screenshots under `07_Screenshots/Basic_Practice/`.

| Screenshot | Status | What to show |
|---|---|---|
| Wireshark installed/version | CAN START NOW | About dialog with version and application identity. |
| Open a sample PCAP | MANUAL GUI STEP | TShark parsed the file; GUI screenshot not captured. |
| ICMP filter | TSHARK VERIFIED; SCREENSHOT MANUAL | `icmp` matched frames 2–3. |
| TCP filter | TSHARK VERIFIED; SCREENSHOT MANUAL | `tcp` matched 0 frames. |
| UDP filter | TSHARK VERIFIED; SCREENSHOT MANUAL | `udp` matched 0 frames. |
| Inspect packet details | TSHARK VERIFIED; SCREENSHOT MANUAL | TShark decoded IPv4 fragmentation and ICMP request/reply details. |
| Project source/destination IPs | WAIT FOR MEMBER 2 | Actual project packet and capture filename. |
| UDP destination port 5001 | WAIT FOR MEMBER 2 | Actual R1→H1 UDP/5001 packet, not arbitrary UDP. |
| DSCP values | WAIT FOR MEMBER 2 | Actual packet, IP DSCP field, and scenario. |
| VLAN tag | WAIT FOR MEMBER 2 | Only if tagging is confirmed and a tag is captured. |
| Normal traffic | WAIT FOR MEMBER 2 | Project PCAP, scenario filter, packet details. |
| Emergency traffic | WAIT FOR MEMBER 2 | R1→H1 UDP/5001 capture and mode/flow evidence. |
| Congestion | WAIT FOR MEMBER 2 | Capture at verified route point and related evidence. |
| Hybrid transition | WAIT FOR MEMBER 2 | Packet plus controller status/log evidence. |
| Link failure | WAIT FOR MEMBER 2 | Capture/timestamp from approved disruptive test. |
| Recovery | WAIT FOR MEMBER 2 | Post-restoration capture and correlated ping/controller evidence. |
