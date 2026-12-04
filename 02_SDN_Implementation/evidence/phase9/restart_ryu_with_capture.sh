#!/usr/bin/env bash
# Approved Phase 9 helper: restart only the verified Ryu PID and capture logs.
set -euo pipefail
OLD_RYU_PID=${1:-2150}
MININET_PID=5187
RYU_BIN=/home/mahati/miniconda3/envs/sdn-ryu/bin/ryu-manager
RYU_PATH=/home/mahati/miniconda3/envs/sdn-ryu/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
[[ -d "/proc/$MININET_PID" ]] || { echo "Mininet PID $MININET_PID is not alive; refusing."; exit 21; }
old_cmd=absent
if [[ -d "/proc/$OLD_RYU_PID" ]]; then
  old_cmd=$(tr '\000' ' ' < "/proc/$OLD_RYU_PID/cmdline")
  case "$old_cmd" in
    *"ryu-manager --observe-links --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653"*) ;;
    *) echo "PID $OLD_RYU_PID is not the expected Ryu process; refusing."; exit 23 ;;
  esac
  kill -TERM "$OLD_RYU_PID"
  for _ in $(seq 1 100); do
    [[ ! -d "/proc/$OLD_RYU_PID" ]] && break
    sleep 0.1
  done
  if [[ -d "/proc/$OLD_RYU_PID" ]]; then
    echo "Old Ryu did not exit after SIGTERM; replacement was not started."
    exit 25
  fi
fi
mininet_cmd=$(tr '\000' ' ' < "/proc/$MININET_PID/cmdline")
case "$mininet_cmd" in
  *"topology/disaster_topology.py"*) ;;
  *) echo "PID $MININET_PID is not the expected Mininet topology; refusing."; exit 24 ;;
esac
stamp=$(date -u +%Y%m%dT%H%M%SZ)
evidence="evidence/phase9/${stamp}_ryu_restart"
mkdir -p "$evidence"
printf 'timestamp_utc=%s\nold_ryu_pid=%s\nmininet_pid=%s\nold_command=%s\nmininet_command=%s\n' "$stamp" "$OLD_RYU_PID" "$MININET_PID" "$old_cmd" "$mininet_cmd" > "$evidence/restart_state.txt"
if ss -ltn | grep -q '127.0.0.1:6653'; then
  echo "OpenFlow port 6653 remains occupied; replacement was not started." | tee -a "$evidence/restart_state.txt"
  exit 26
fi
nohup env PATH="$RYU_PATH" PYTHONPATH="$PWD" PYTHONUNBUFFERED=1 "$RYU_BIN" --observe-links --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 --wsapi-host 127.0.0.1 --wsapi-port 8080 controller/emergency_controller.py > "$evidence/ryu.log" 2>&1 < /dev/null &
new_pid=$!
printf 'new_ryu_pid=%s\nlog_file=%s/ryu.log\n' "$new_pid" "$evidence" >> "$evidence/restart_state.txt"
sleep 1
kill -0 "$new_pid" 2>/dev/null || { echo "Replacement Ryu exited; see $evidence/ryu.log"; exit 27; }
printf 'evidence_directory=%s\nnew_ryu_pid=%s\nmininet_pid=%s\n' "$evidence" "$new_pid" "$MININET_PID"
