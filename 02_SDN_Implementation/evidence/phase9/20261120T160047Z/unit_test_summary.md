# Phase 9 regression results

Command: `PYTHONPATH=. /home/mahati/miniconda3/envs/sdn-ryu/bin/python -m unittest discover -s tests -v`

Result: 76 tests passed, 0 failed, 0.022 seconds (Ubuntu WSL, Python 3.9.25). This includes the existing 74 tests and two new STP-configuration regression tests.

Python 3.9 compilation passed for `topology/disaster_topology.py`, `topology/stp.py`, and `scripts/phase9_live_probe.py`.

`bash -n scripts/start_controller.sh` passed.
`bash -n scripts/run_topology.sh` passed.
`git diff --check` passed (Git printed autocrlf normalization warnings only).

No live test of the STP code change has been run yet.
