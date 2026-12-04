#!/usr/bin/env bash
# Controlled Ryu-only restart; Mininet is deliberately left running.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
EVIDENCE="$ROOT/evidence/phase9/20261120T172432Z_fix_validation"
OLD_PID=7265
MININET_PID=5187
RYU_BIN=/home/mahati/miniconda3/envs/sdn-ryu/bin/ryu-manager
PYTHON_BIN=/home/mahati/miniconda3/envs/sdn-ryu/bin/python

test -r "/proc/$MININET_PID/cmdline"
tr '\0' ' ' < "/proc/$OLD_PID/cmdline" | grep -q 'ryu-manager'
tr '\0' ' ' < "/proc/$MININET_PID/cmdline" | grep -q 'topology/disaster_topology.py'
printf 'mininet_pid=%s\nold_ryu_pid=%s\n' "$MININET_PID" "$OLD_PID" > "$EVIDENCE/restart_state.txt"
kill -TERM "$OLD_PID"
for _ in $(seq 1 50); do
  if ! kill -0 "$OLD_PID" 2>/dev/null; then break; fi
  sleep 0.1
done
if kill -0 "$OLD_PID" 2>/dev/null; then
  echo "Old Ryu PID $OLD_PID did not exit after SIGTERM; refusing to start another." >&2
  exit 1
fi
cd "$ROOT"
nohup env PYTHONPATH="$ROOT" "$PYTHON_BIN" "$RYU_BIN" \
  --observe-links --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 \
  --wsapi-host 127.0.0.1 --wsapi-port 8080 controller/emergency_controller.py \
  > "$EVIDENCE/ryu.log" 2>&1 < /dev/null &
NEW_PID=$!
printf 'new_ryu_pid=%s\nlog_file=%s\n' "$NEW_PID" "$EVIDENCE/ryu.log" >> "$EVIDENCE/restart_state.txt"
for _ in $(seq 1 100); do
  if grep -q 'connected using OpenFlow 1.3' "$EVIDENCE/ryu.log"; then break; fi
  if ! kill -0 "$NEW_PID" 2>/dev/null; then
    echo "New Ryu exited; see $EVIDENCE/ryu.log" >&2
    exit 1
  fi
  sleep 0.2
done
printf 'mininet_pid_after=%s\n' "$MININET_PID" >> "$EVIDENCE/restart_state.txt"
ps -p "$MININET_PID" -o pid=,args= >> "$EVIDENCE/restart_state.txt"
printf 'ryu_pid_after=%s\n' "$NEW_PID" >> "$EVIDENCE/restart_state.txt"
ps -p "$NEW_PID" -o pid=,args= >> "$EVIDENCE/restart_state.txt"
