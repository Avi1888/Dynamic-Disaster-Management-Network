# Dynamic Disaster Management & Emergency Priority Network

An SDN-based emergency-priority network for disaster management, implemented with Ryu, OpenFlow 1.3, Mininet, Open vSwitch, and a Packet Tracer model.

## Project contents

- `01_Packet_Tracer/` — Packet Tracer topology, router/switch configurations, and setup screenshots.
- `02_SDN_Implementation/` — Member 2 and Member 3 controller, six-switch Mininet topology, tests, live-validation evidence, and run instructions.
- `Wireshark_Integration/` — Member 1 preparation material, project captures, 10 supplied screenshots, TShark CSV exports, manifests, scenario analysis, and screenshot guide.

The SDN implementation comes from `member3-performance` and includes Member 2's implementation and dependencies. Member 1's Packet Tracer and Wireshark contribution comes from `packet-tracer`. The older `sdn-implementation` branch was not integrated.

## Validation and known limits

- **Tests:** The full pytest command stopped during collection with two errors because `eventlet` is missing from the available Windows Python 3.13.6 environment (pytest 9.2.0); Ryu is also absent. The remaining 196 collected tests passed, including 8 unittest subtests, when the two importing modules were excluded. A historical report states 218 passed using Eventlet 0.30.2, while the repository pins 0.40.4; that historical result does not verify the current pinned environment. No current full-suite pass is claimed. See `02_SDN_Implementation/README.md` and `02_SDN_Implementation/MEMBER_2_HANDOFF.md` for details.
- **Congestion routing:** Congestion-aware alternate route selection applies when selecting paths for new flows. Established flows remain on their installed paths; they are not automatically migrated.
- **Hybrid status:** The controller's top-level `hybrid_congestion_active` status reflects the most recently updated switch-pair decision; it is not an aggregate of every directional pair's state.
- **Failover experiments:** Keep the PCAP-backed Member 1 run (177 sent, 173 received, 4 lost) separate from Member 3's live run (176 sent, 169 received, 7 lost). They are distinct experiments and their measurements must not be combined.
- **Evidence integrity:** Project PCAPs are tracked with Git LFS. DSCP markings alone do not prove queue enforcement; congestion routing evidence applies to the measured load and new flows; hybrid PCAP evidence does not independently verify the missing alternate-link phase; failover was not lossless.
- **Current checks:** Python syntax compilation and shell syntax checks passed in the available Windows environment. Git object and Git LFS integrity checks passed. `git diff --check` reports trailing whitespace in a generated topology log and a final blank line in a generated ping log; those raw evidence files were preserved unchanged.

See the [SDN implementation guide](02_SDN_Implementation/README.md) and [Member 1 Wireshark guide](Wireshark_Integration/README.md) for details and evidence paths.
