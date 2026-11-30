#!/usr/bin/env bash
# Run from this folder with the sdn-ryu Conda environment active.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"

ryu_args=()
if [[ "${SDN_RYU_VERBOSE:-0}" == "1" ]]; then
  ryu_args+=(--verbose)
fi

exec ryu-manager "${ryu_args[@]}" --observe-links --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 \
  --wsapi-host 127.0.0.1 --wsapi-port 8080 \
  controller/emergency_controller.py
