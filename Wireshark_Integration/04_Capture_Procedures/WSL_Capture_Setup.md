# WSL Capture Setup Readiness

## Current computer status (checked 2026-12-03)

WSL is not installed on this computer, and no Linux distribution is available to inspect. Windows Wireshark and TShark 4.6.9 are installed, but this does not provide the Linux Mininet/OVS/Ryu environment expected by the project. No installation or Windows configuration changes were made. These instructions are a preparation checklist, not a claim that project capture was tested.

## When the project Linux environment is made available

Use the project team's authorized setup procedure and coordinate with Member 2 before starting or changing a running topology. In a Linux terminal, record the environment:

```sh
uname -a
cat /etc/os-release
ip -br link
command -v tcpdump && tcpdump --version
command -v tshark && tshark --version
command -v mn && mn --version
command -v ovs-vsctl && ovs-vsctl --version
command -v ryu-manager && ryu-manager --version
```

If a command is absent, record it as unavailable. Do not install software or alter services as part of this checklist. `ip -br link` shows interfaces visible in that Linux network namespace; it may not list Mininet namespace interfaces. Inspect a Mininet host using its `hX ip -br link` command at the Mininet prompt, and confirm the chosen capture point with Member 2.

## Readiness record

Before a project capture, record the distro/kernel, tool versions, topology run, interface as observed at runtime, capture point, scenario, and coordinating teammate. Never infer an interface name from an old run or from a logical switch port label.

For capture steps, see [Tcpdump Capture Guide](Tcpdump_Capture_Guide.md), [PCAP Transfer and Analysis](PCAP_Transfer_and_Analysis.md), and [Capture Command Reference](Capture_Command_Reference.md).
