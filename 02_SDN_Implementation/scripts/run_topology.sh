#!/usr/bin/env bash
# Mininet creates network namespaces and configures OVS, so this needs root.
set -euo pipefail
cd "$(dirname "$0")/.."
exec sudo python3 topology/disaster_topology.py
