#!/usr/bin/env bash
# Mininet creates network namespaces and configures OVS, so this needs root.
set -euo pipefail
cd "$(dirname "$0")/.."
forwarded_env=()
for name in SDN_DISCOVERY_TIMEOUT SDN_DEFAULT_LINK_BPS SDN_QOS_ENABLED SDN_QOS_LINK_BPS SDN_QOS_EMERGENCY_MIN_BPS \
  SDN_QOS_EMERGENCY_MAX_BPS SDN_QOS_RESCUE_MIN_BPS SDN_QOS_RESCUE_MAX_BPS \
  SDN_QOS_BEST_EFFORT_MIN_BPS SDN_QOS_BEST_EFFORT_MAX_BPS; do
  if [[ -v "$name" ]]; then
    forwarded_env+=("$name=${!name}")
  fi
done
# Keep the historical variable name for compatibility, but the wait now covers
# controller link/port discovery and managed-broadcast readiness (OVS STP is off).
if [[ -v SDN_STP_STARTUP_WAIT && -n "${SDN_STP_STARTUP_WAIT}" ]]; then
  if [[ ! "${SDN_STP_STARTUP_WAIT}" =~ ^([0-9]+([.][0-9]*)?|[.][0-9]+)$ ]]; then
    echo "SDN_STP_STARTUP_WAIT must be a non-negative number of seconds" >&2
    exit 2
  fi
  forwarded_env+=("SDN_STP_STARTUP_WAIT=${SDN_STP_STARTUP_WAIT}")
fi
exec sudo env "${forwarded_env[@]}" python3 topology/disaster_topology.py
