# Consolidated Phase 9 live validation

- Timestamp (UTC): 2026-11-20T17:31:13.257432+00:00
- Hosts / switches / links: 8 / 6 / 17
- Pingall: PASS (0.0% loss)
- Flow tables captured: 6
- Queue statistics captured: 6
- Ryu process/log inspection: [{"command": "/home/mahati/miniconda3/envs/sdn-ryu/bin/python /home/mahati/miniconda3/envs/sdn-ryu/bin/ryu-manager --observe-links --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 --wsapi-host 127.0.0.1 --wsapi-port 8080 controller/emergency_controller.py", "flow_error_count": 0, "match_inconsistent_count": 0, "pid": 7755, "snapshot": "ryu_log_snapshot.log", "stdout": "/mnt/c/Users/Mahati/OneDrive/Mahati One drive/Desktop/Dynamic-Disaster-Management-Network/02_SDN_Implementation/evidence/phase9/20261120T172432Z_fix_validation/ryu.log"}]

This is live evidence for the checks listed above only. It does not prove routing-mode comparisons, emergency UDP counters, QoS bandwidth enforcement, or link recovery. See `live_diagnostics.json` and `final_validation_summary.json` for raw command results.
