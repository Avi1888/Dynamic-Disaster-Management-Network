# Phase 9 automated checks

Run time: 2026-11-20 UTC. Branch observed: `sdn-implementation`.

| Check | Result | Evidence |
|---|---|---|
| Python unit suite | PASS — 78 tests, 0 failures, 0 skipped | `unit_tests_windows.txt` |
| Python syntax | PASS — AST parse of all 21 Python files | Command output: `AST parse PASS: 21 Python files` |
| Bash launcher syntax | PASS — `bash -n scripts/start_controller.sh scripts/run_topology.sh` in Ubuntu WSL | Exit 0, no diagnostics |
| QoS configuration rules | PASS at helper/unit scope; defaults, invalid limits and allocation bounds covered by `test_qos.py` | Unit suite |
| `git diff --check -- 02_SDN_Implementation` | PASS — exit 0, whitespace clean | Console output had only Git LF-to-CRLF working-copy warnings |

The unit suite ran with the Windows Python installation. Python AST parsing is
syntax-only and does not import Ryu. Live controller/OVS acceptance is separate.

## Current runtime after diagnostic logger restart

Ryu PID 7265 started with the updated formatter and all six switches logged a
successful OpenFlow 1.3 features event. Mininet PID 5187 was preserved. The
fresh log is under
`../20261120T170637Z_ryu_restart/ryu.log`. No post-restart host traffic or
FlowMod error has yet been captured in that log; the Mininet probe is still
needed to reproduce the error.
