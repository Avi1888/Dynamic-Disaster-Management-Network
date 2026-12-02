# Phase 9 Ryu restart inspection

- Started: 2026-11-20T16:37:18Z
- Controller PID: 6675
- Mininet topology PID: 5187 (root process remained present before and after restart)
- Ryu log: `ryu.log` (complete stdout/stderr capture from process start)
- Prior attempt: `../20261120T163512Z_ryu_restart/ryu.log`

## Findings

The first restart attempt failed during app import with
`ModuleNotFoundError: No module named 'controller'`. The captured traceback
shows that the restart omitted the project `PYTHONPATH` setup performed by
`scripts/start_controller.sh`. This was a launch-environment error, not a
controller code change. The corrected launch set `PYTHONPATH` to the Member 2
directory.

The corrected process initialized `EmergencySDNController`, Ryu topology link
discovery, and the OpenFlow handler. The log contains six
`connected using OpenFlow 1.3` switch-feature events (DPIDs 1 through 6) and
queue configuration replies. The complete captured log contains no
`EventOFPErrorMsg` log entry, traceback, or controller exception at inspection
time. This establishes that switch-features handling ran for all six switches
and the controller did not report rejected OpenFlow messages.

The historical empty flow tables cannot yet be attributed to a specific
controller or OVS cause. Successful FlowMods are not acknowledged as a
separate success event in this application log. Post-restart `ovs-ofctl
dump-flows` and fresh Mininet ping results were not obtained: `sudo -n` in the
Codex WSL process returned `sudo: interactive authentication is required`,
and non-root OVSDB access is denied. No attempt was made to bypass that
authentication boundary.

Connectivity therefore remains **FAIL** based on the latest measured result
(pingall 0/56). No new ping was run during this inspection. No controller or
topology source code was changed.

## Next verification

From an Ubuntu shell with interactive sudo available, run this one command
from the repository root to collect all six current flow tables into a new
file without replacing prior evidence:

```bash
cd "02_SDN_Implementation" && sudo sh -c 'for s in s1 s2 s3 s4 s5 s6; do echo "===== $s ====="; ovs-ofctl -O OpenFlow13 dump-flows "$s"; done' > "evidence/phase9/20261120T163718Z_ryu_restart/flows_after_restart.txt"
```

This evidence will determine whether the corrected controller installed its
baseline ARP and table-miss rules. Connectivity must still be retested from
the existing Mininet CLI before it can be marked passed.
