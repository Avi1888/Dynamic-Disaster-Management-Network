# Environment Inspection and Practice Capture Status

Inspection date: 2026-12-01

## Environment

- Windows 11 26H2, build 26300, as reported by the installed TShark runtime.
- WSL is not installed. Running wsl --list --verbose returned the message that Windows Subsystem for Linux is not installed.
- The local workspace is not the project checkout. It contains .git metadata and Wireshark_Integration/ only; Git reports an empty main branch with no commits. The remote project branch remains the source for the audit, not a local Mininet environment.

## Installed tools and checks

| Tool | Result | Notes |
|---|---|---|
| Wireshark | Installed, version 4.6.9 (64-bit) | Executable exists at C:\Program Files\Wireshark\Wireshark.exe. It is not on PATH. Version reported by the bundled TShark executable. |
| TShark | Installed, version 4.6.9 | C:\Program Files\Wireshark\tshark.exe. Not on PATH. |
| Npcap | Version 1.88 reported in TShark runtime | TShark lists a loopback capture adapter, but capture was blocked; see below. |
| tcpdump | Not found on Windows PATH | WSL is not installed, so no Linux tcpdump check could be made. |
| Python | Python 3.13.6 available as python | python3 resolves to a WindowsApps alias that could not start. |
| Mininet (mn) | Not found on Windows PATH | This does not establish absence from every possible machine/environment. |
| Open vSwitch (ovs-vsctl) | Not found on Windows PATH | No WSL environment was available to check Linux OVS. |
| Ryu (ryu-manager) | Not found on Windows PATH | No WSL environment was available to check Linux Ryu. |
| ip -br link | Not available as a Windows command | Windows ipconfig displayed adapters; no Linux interface listing was possible. |

The Wireshark installation folder contained no saved PCAP/PCAPNG sample. A genuine practice PCAP was subsequently obtained from the official Wireshark SampleCaptures page; analysis is summarized in [Practice Capture Notes](../08_Captures/Practice/Practice_Capture_Notes.md). TShark -D listed the Npcap loopback adapter and an ETW reader. The Npcap version in the runtime does not prove that live capture is permitted.

## Practice capture attempt

The safe test targeted only Windows loopback and did not contact an external system:

    tshark -i 1 -f icmp -a duration:8 -w Wireshark_Integration/08_Captures/Practice/basic_icmp_practice.pcap

It failed before capturing packets. TShark reported that the NPF driver was not running and denied permission to capture on the loopback device, stating that the helper for Admin-only Mode must be allowed to make changes. No administrator prompt was accepted and no system setting or permission was changed. The command reported 0 packets; no PCAP file was created.

The live capture was blocked, but sample-file analysis was completed separately with TShark. The actual practice capture was opened and parsed by TShark, six display filters were tested, and packet fields were exported to CSV. Windows Computer Use denied permission to open Wireshark, so the GUI packet list/details panes and requested screenshots were not verified or created. No project traffic or topology was tested.

TShark's field registry was checked with -G fields. It confirms support in version 4.6.9 for frame.number, frame.time, ip.src, ip.dst, _ws.col.protocol, tcp.srcport, udp.srcport, tcp.dstport, udp.dstport, ip.dsfield.dscp, and frame.len. This confirms available field names only; it is not packet extraction or filter verification.

## Npcap and remaining manual action

Npcap is the Windows packet-capture driver used to collect live packets from network interfaces. It is not required to open a saved PCAP. Npcap 1.88 is present, but live capture is not currently working: the NPF driver was reported as not running and the helper requires Admin-only Mode approval. An administrator/device owner would need to approve the Npcap capture helper/permission and any elevation. No permission or security setting has been changed. The saved sample file was analyzed successfully with TShark, but Windows Computer Use denied launching Wireshark; if GUI screenshots are needed, open the PCAP manually and save genuine screenshots to `07_Screenshots/Basic_Practice/`.

## Next safe step

Use the existing sample PCAP and CSV for basic TShark practice. For genuine GUI screenshots, manually open the supplied PCAP and capture the packet list, packet details, and a display-filter view. Live capture remains dependent on administrator/device-owner approval for Npcap. Actual Mininet project capture still requires the project checkout/runtime and Member 2's coordination.
