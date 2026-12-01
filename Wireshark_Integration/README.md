# Member 1 Wireshark Preparation Package

This package contains independent Wireshark preparation material for the Dynamic Disaster Management & Emergency Priority Network.

## Repository context

The initial audit used the remote GitHub branch `sdn-implementation` at commit `938acdebbe3a2778e22d7f6428edf0370da8df85`. The package was prepared in a separate local workspace without a project checkout. It has since been integrated into the project repository under `Wireshark_Integration/` on the Member 1 `packet-tracer` branch. It includes one official Wireshark practice PCAP and a TShark-derived CSV. It contains no project PCAPs, project screenshots, logs, or experimental measurements.

## Contents

- 01_Setup: beginner setup and WSL/Windows workflow.
- 01_Setup/Environment_Inspection.md: live Windows diagnostics, sample-capture analysis, and the blocked loopback-capture attempt.
- 02_Filter_Reference: project-specific Wireshark display filters.
- 03_Traffic_Identification: current endpoint and class rules with verification limits.
- 04_Capture_Procedures: interface discovery, tcpdump, file opening, and naming.
- 05_Scenario_Plans: preparation for normal, emergency, congestion, hybrid, failure/recovery, and QoS comparisons.
- 06_Observation_Templates: blank scenario templates and the actual practice packet CSV.
- 07_Screenshots: screenshot folders and a checklist. Practice screenshots were not created because Windows Computer Use denied opening Wireshark.
- 08_Captures: one genuine official practice capture; scenario folders remain empty.
- 09_Report: report outline with placeholders for future evidence.

## Status labels

- CAN START NOW: independent setup or preparation.
- PREPARE NOW, EXECUTE LATER: procedure is ready but depends on the actual Mininet session.
- WAIT FOR MEMBER 2: requires implementation details, live state, or coordinated execution.

## Known items to resolve with Member 2

1. The controller code appears to keep DSCP marking enabled when SDN_QOS_ENABLED=0, although the handoff says queue and DSCP actions are both disabled.
2. scripts/run_topology.sh does not forward SDN_STP_STARTUP_WAIT through sudo.
3. Confirm whether VLAN tagging is used. It was not found in the inspected SDN topology.

**Practice using a trusted sample capture – not actual SDN project evidence.** The capture is `08_Captures/Practice/wireshark_sample_ipv4frags.pcap`; its source, packet summary, filter results, and limitations are recorded in `08_Captures/Practice/Practice_Capture_Notes.md`. The exported packet rows are in `06_Observation_Templates/Practice_Packet_Analysis.csv`.

No project experiments were run while preparing this package. No screenshots were fabricated; actual project evidence remains pending Member 2's Mininet/Ryu environment and coordination.
