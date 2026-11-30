#!/usr/bin/env bash
# Mininet creates network namespaces and configures OVS, so this needs root.
set -euo pipefail
cd "$(dirname "$0")/.."
qos_env=()
for name in SDN_QOS_ENABLED SDN_QOS_LINK_BPS SDN_QOS_EMERGENCY_MIN_BPS \
  SDN_QOS_EMERGENCY_MAX_BPS SDN_QOS_RESCUE_MIN_BPS SDN_QOS_RESCUE_MAX_BPS \
  SDN_QOS_BEST_EFFORT_MIN_BPS SDN_QOS_BEST_EFFORT_MAX_BPS; do
  if [[ -v "$name" ]]; then
    qos_env+=("$name=${!name}")
  fi
done
exec sudo env "${qos_env[@]}" python3 topology/disaster_topology.py
