#!/usr/bin/env bash
# Run from this folder with the sdn-ryu Conda environment active.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"

# Prevent a second Ryu process from sharing the controller and REST ports.
# Ryu can use SO_REUSEPORT, which otherwise splits switch and HTTP connections
# across independent controller states.
if ! command -v ss >/dev/null 2>&1; then
  echo "Cannot verify controller ports: install iproute2 (ss) before starting Ryu." >&2
  exit 2
fi
if ! command -v flock >/dev/null 2>&1; then
  echo "Cannot guard against concurrent controller starts: install util-linux (flock)." >&2
  exit 2
fi
# Override the lock location for isolated launcher tests; keep this Linux default.
lock_file="${SDN_CONTROLLER_LOCK_FILE:-/tmp/member2-sdn-controller.lock}"
exec 9>"$lock_file"
if ! flock -n 9; then
  echo "A controller launched by this project already holds the startup lock." >&2
  exit 1
fi
if ! listeners="$(ss -H -ltn '( sport = :6653 or sport = :8080 )' 2>&1)"; then
  echo "Cannot inspect controller ports 6653/8080: $listeners" >&2
  exit 2
fi
if [[ -n "$listeners" ]]; then
  echo "Controller port 6653 or REST port 8080 is already listening; refusing a duplicate Ryu instance." >&2
  echo "$listeners" >&2
  exit 1
fi

capacity="$(python3 -c 'from scripts.member2_preflight import capacity_bps; print(capacity_bps())')"
export SDN_DEFAULT_LINK_BPS="$capacity" SDN_QOS_LINK_BPS="$capacity"

ryu_args=()
if [[ "${SDN_RYU_VERBOSE:-0}" == "1" ]]; then
  ryu_args+=(--verbose)
fi

exec ryu-manager "${ryu_args[@]}" --observe-links --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 \
  --wsapi-host 127.0.0.1 --wsapi-port 8080 \
  controller/emergency_controller.py
