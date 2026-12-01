# Wireshark Setup Guide

## Purpose

See [Environment Inspection](Environment_Inspection.md) for the actual Windows/WSL and tool checks performed in this workspace.

Wireshark records and inspects packets so Member 1 can document what crosses a selected interface during the Dynamic Disaster Management & Emergency Priority Network experiments. It can display endpoints, protocols, transport ports, IP DSCP, and VLAN tags when present.

Mininet creates the emulated hosts and links. OVS forwards packets. Ryu installs rules and makes routing decisions. Wireshark observes packet traffic; it does not select routes, activate emergency mode, or enforce queues.

## Capture and analysis

- Capture copies packets visible at an interface into a file, using tcpdump or Wireshark.
- Analysis opens the file in Wireshark, inspects packet details, applies display filters, and records observations.

A capture only contains packets visible at its selected interface. A flow may use another link or path.

## Wireshark and tcpdump

Wireshark provides a graphical packet list, protocol tree, byte view, filters, and analysis features. tcpdump is a command-line capture tool convenient in Linux and Mininet environments. Recommended project workflow: capture in WSL2 with tcpdump, save a PCAP file, and inspect it using Wireshark for Windows.

## Windows plus WSL2

The inspected project handoff targets WSL2 Ubuntu with Mininet, OVS, Ryu 4.34, Python 3.9, and iperf v2. It does not establish that Wireshark is installed. Do not install software or change capture permissions without approval.

If Wireshark is not installed and installation is approved, use the official [Wireshark download page](https://www.wireshark.org/download.html), select the Windows installer shown for this machine, run it, and follow its default interactive setup. The official Windows installer includes Npcap for live packet capture. For this project's recommended saved-file workflow, Npcap is not needed just to open PCAP files. Do not install Npcap or change its configuration without approval.

1. Open Wireshark on Windows if already available.
2. Run tcpdump in WSL on a verified Mininet switch-side interface.
3. Save the capture under Wireshark_Integration/08_Captures/<Scenario>/.
4. In WSL, obtain a Windows-readable path:

       wslpath -w Wireshark_Integration/08_Captures/Practice/practice.pcap

5. In Windows Wireshark, select File → Open and use the printed path. Substitute the actual WSL workspace path if the package is not in the WSL filesystem.

Windows Wireshark may not list Linux Mininet veth interfaces as live-capture devices. File capture from WSL is the recommended arrangement. Opening a saved PCAP does not require live-capture permissions.

## Check the Wireshark version

- In Windows, open Help → About Wireshark and record the version.
- In a terminal, wireshark --version prints the version if the executable is on PATH.
- In WSL, tcpdump --version reports the capture tool version.

Record only the version shown on the machine being used.

## Verify a sample capture

The package includes the official Wireshark `ipv4frags.pcap` sample at `08_Captures/Practice/wireshark_sample_ipv4frags.pcap`. It is practice-only and does not test the SDN project. The actual TShark packet summary, tested filters, and CSV are recorded in `08_Captures/Practice/Practice_Capture_Notes.md` and `06_Observation_Templates/Practice_Packet_Analysis.csv`.

To open it manually, start Wireshark, choose File → Open, and select the PCAP. Try the display filter `icmp`, then select a matching packet to expand its Internet Protocol and ICMP details. Use `tcp` or `udp` to see that valid filters can have no matches when the capture contains no such traffic. No live capture permission is needed to open this saved file.

An earlier Windows loopback capture attempt was blocked by Npcap permissions and produced no file. The official saved sample above is enough for beginner analysis; no terminal or administrator action is needed to open it.

## Common problems

| Problem | What to check |
|---|---|
| Wireshark opens but live interfaces are missing | Use tcpdump in WSL and open the saved file on Windows. |
| Cannot open the WSL file from Windows | Run wslpath -w <capture-file> and use the returned path in File → Open. |
| Permission denied starting tcpdump | Confirm the approved capture method. Do not change system permissions as part of preparation. |
| No packets in the file | Confirm traffic ran during capture and the chosen interface carried that flow. |
| A field is absent | The packet may not contain it, or the capture point may be before/after the relevant forwarding action. Ask Member 2. |
| tcpdump or ping is unavailable | Record the missing tool and seek approval before installing anything. |
| Windows asks about Npcap | Npcap is relevant to Windows live capture, not to opening a PCAP created in WSL. Do not alter its installation/configuration without approval. |

## Status

- CAN START NOW: record the local Wireshark version; practice filters on the included sample using TShark. Wireshark GUI screenshots require opening the file manually because automated UI access was denied.
- PREPARE NOW, EXECUTE LATER: choose a WSL capture interface after Mininet is running.
- WAIT FOR MEMBER 2: project conclusions about routes, DSCP, queues, congestion, or recovery.

Repository reference: [Member 2 handoff](https://github.com/Avi1888/Dynamic-Disaster-Management-Network/blob/sdn-implementation/02_SDN_Implementation/MEMBER_2_HANDOFF.md).
