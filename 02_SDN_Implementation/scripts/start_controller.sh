#!/usr/bin/env bash
# Run from this folder with the sdn-ryu Conda environment active.
set -euo pipefail
cd "$(dirname "$0")/.."
exec ryu-manager --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 \
  --wsapi-host 127.0.0.1 --wsapi-port 8080 \
  controller/emergency_controller.py
