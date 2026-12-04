# Packet Capture Guide: Mininet in WSL2

## Before capture

The handoff starts the controller and topology in two WSL/Linux terminals from 02_SDN_Implementation.

Terminal 1, controller:

    conda activate sdn-ryu
    bash scripts/start_controller.sh

Terminal 2, topology (requires sudo):

    conda activate sdn-ryu
    bash scripts/run_topology.sh

These are repository-provided commands from Member 2's current implementation. Run them only in its Linux checkout and only if Member 2 confirms that no matching controller/topology is already running. Wait for the Mininet prompt and controller discovery/readiness. The current Windows computer has no WSL installation, so this guide is not executable here.

## Discover interfaces

At the Mininet prompt, the repository documents:

    nodes
    net
    links

In a WSL terminal, ip -br link lists interfaces visible in the WSL root namespace. Mininet host interfaces may be in separate network namespaces and may not appear there.

At the Mininet prompt, inspect a confirmed host namespace, for example:

    h1 ip -br link

Switch-side ports are explicitly assigned in the topology. Inspect root-visible names with ip -br link, then compare them to links and the documented topology. Confirm actual interface names before starting tcpdump. Do not reuse names from an earlier run without checking.

## Choose a capture point

- A host-facing switch port sees packets crossing that host link.
- An inter-switch port sees packets crossing only that fabric link.
- Endpoint captures are less route-dependent, but capturing a host NIC may require capture inside its Mininet namespace.
- Congestion, ECMP, and hybrid scenarios can change paths; use controller logs/flow tables to identify active links.

Known logical host ports: S1/1 H1, S1/2 R1, S1/3 P1; S2/1 H2; S3/1 R2; S4/1 P2; S5/1 Srv1; S6/1 Srv2. These are switch ports, not proof of a particular Linux interface name.

## Start and stop tcpdump

From the package root, create a scenario folder:

    mkdir -p Wireshark_Integration/08_Captures/Normal

Replace <verified-interface> with the name observed at runtime:

    sudo tcpdump -ni <verified-interface> -s 0 -w Wireshark_Integration/08_Captures/Normal/normal-YYYYMMDD-HHMMSS.pcap

- sudo requests elevated capture privileges; use only the approved setup.
- -n disables name resolution.
- -i selects the verified interface.
- -s 0 captures the full packet.
- -w writes a PCAP file.

Generate only the agreed scenario traffic while capture runs. Press Ctrl+C to stop tcpdump and record its packet summary. Do not create empty capture files or relabel practice data as project evidence.

If the needed host interface is only visible in its Mininet namespace, coordinate the approved host-side capture method with Member 2. Do not assume it is visible in root ip -br link.

## Open the PCAP in Windows Wireshark

In WSL, print a Windows path:

    wslpath -w <capture-file>

Copy the returned path into Wireshark File → Open. Replace <capture-file> with the actual PCAP path.

## Extract packet fields with TShark

TShark 4.6.9 is installed at C:\Program Files\Wireshark\tshark.exe in the inspected Windows environment. Its field registry confirms these names: frame.number, frame.time, ip.src, ip.dst, _ws.col.protocol, tcp.srcport, udp.srcport, tcp.dstport, udp.dstport, ip.dsfield.dscp, and frame.len.

For practice, this extraction was run successfully against `08_Captures/Practice/wireshark_sample_ipv4frags.pcap` and saved as `06_Observation_Templates/Practice_Packet_Analysis.csv`. For another capture, run this in PowerShell, replacing both placeholders with actual paths:

    & 'C:\Program Files\Wireshark\tshark.exe' -r '<capture-file>' -T fields -E header=y -E separator=, -E quote=d -e frame.number -e frame.time -e ip.src -e ip.dst -e _ws.col.protocol -e tcp.srcport -e udp.srcport -e tcp.dstport -e udp.dstport -e ip.dsfield.dscp -e frame.len | Set-Content -LiteralPath '<output.csv>' -Encoding utf8

This writes one row per dissected frame to CSV. TCP and UDP ports occupy separate columns; blank port cells are expected for other protocols. DSCP may be blank for non-IPv4 packets. The practice CSV also includes ICMP type and code fields. Its three packet rows were verified against TShark output. Sample traffic is not project evidence.

## Naming and notes

Suggested pattern: YYYYMMDD-HHMMSS_scenario_capturepoint_description.pcap

Record the command, interface, start/stop time, controller mode, emergency state, QoS setting, and related logs/flow/queue evidence. Keep practice captures under 08_Captures/Practice/.

## Limits

Captures show packets visible at the selected point. They do not independently prove which routing algorithm the controller selected, whether a queue enforced a rate, or authoritative throughput/latency/loss. Correlate with controller logs, OVS flows/queue state, pings, and Member 3's measurements.
