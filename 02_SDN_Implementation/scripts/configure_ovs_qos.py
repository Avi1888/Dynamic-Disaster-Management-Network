#!/usr/bin/env python3
"""Idempotently attach managed HTB queues to explicitly supplied OVS ports."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from controller.qos import DEFAULT_LINK_CAPACITY_BPS, default_queue_settings, validate_queue_bandwidth

OWNER = "ddmn-phase7"
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,}")


def vsctl(*args):
    return subprocess.run(
        ["ovs-vsctl", *args], check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()


def _external_id_matches(output, key, value):
    fields = {}
    for item in output.strip().strip("{}").split(","):
        if "=" not in item:
            continue
        field, field_value = item.split("=", 1)
        fields[field.strip().strip('"')] = field_value.strip().strip('"')
    return fields.get(key) == value


def managed_rows(port):
    current = vsctl("get", "Port", port, "qos")
    match = UUID_RE.search(current)
    if not match:
        return None, []
    qos_uuid = match.group(0)
    external_ids = vsctl("get", "QoS", qos_uuid, "external_ids")
    if not _external_id_matches(external_ids, "managed-by", OWNER) or not _external_id_matches(external_ids, "port", port):
        raise RuntimeError("refusing to replace an OVS QoS row not owned by %s on %s" % (OWNER, port))
    queue_text = vsctl("get", "QoS", qos_uuid, "queues")
    queue_ids = []
    for queue_uuid in set(UUID_RE.findall(queue_text)):
        queue_external_ids = vsctl("get", "Queue", queue_uuid, "external_ids")
        if _external_id_matches(queue_external_ids, "managed-by", OWNER) and _external_id_matches(queue_external_ids, "port", port):
            queue_ids.append(queue_uuid)
    return qos_uuid, queue_ids


def configure_port(port, capacity_bps, queue_settings):
    old_qos, old_queues = managed_rows(port)
    queue_names = (("emergency", 1), ("rescue", 2), ("best_effort", 3))
    args = ["ovs-vsctl"]
    aliases = {}
    for name, queue_id in queue_names:
        alias = "@q%s" % name
        aliases[name] = alias
        _, minimum, maximum = queue_settings[name]
        args.extend(("--", "--id=" + alias, "create", "Queue",
                     "other-config:min-rate=%d" % minimum,
                     "other-config:max-rate=%d" % maximum,
                     "external_ids:managed-by=" + OWNER,
                     "external_ids:port=" + port))
    args.extend(("--", "--id=@qos", "create", "QoS", "type=linux-htb",
                 "other-config:max-rate=%d" % capacity_bps,
                 "queues:1=" + aliases["emergency"],
                 "queues:2=" + aliases["rescue"],
                 "queues:3=" + aliases["best_effort"],
                 "external_ids:managed-by=" + OWNER,
                 "external_ids:port=" + port,
                 "--", "set", "Port", port, "qos=@qos"))
    subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if old_qos:
        cleanup = ["ovs-vsctl", "--", "destroy", "QoS", old_qos]
        for queue_uuid in old_queues:
            cleanup.extend(("--", "destroy", "Queue", queue_uuid))
        subprocess.run(cleanup, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ports", nargs="+", required=True, help="OVS switch data-port names, e.g. s1-eth4")
    args = parser.parse_args(argv)
    if os.environ.get("SDN_QOS_ENABLED", "1").strip().lower() in ("0", "false", "no", "off"):
        print("OVS QoS setup disabled by SDN_QOS_ENABLED")
        return 0

    try:
        capacity = int(os.environ.get("SDN_QOS_LINK_BPS", str(DEFAULT_LINK_CAPACITY_BPS)))
        defaults = default_queue_settings(capacity)
        settings = {
            "emergency": (1, int(os.environ.get("SDN_QOS_EMERGENCY_MIN_BPS", str(defaults["emergency"][1]))), int(os.environ.get("SDN_QOS_EMERGENCY_MAX_BPS", str(capacity)))),
            "rescue": (2, int(os.environ.get("SDN_QOS_RESCUE_MIN_BPS", str(defaults["rescue"][1]))), int(os.environ.get("SDN_QOS_RESCUE_MAX_BPS", str(capacity)))),
            "best_effort": (3, int(os.environ.get("SDN_QOS_BEST_EFFORT_MIN_BPS", str(defaults["best_effort"][1]))), int(os.environ.get("SDN_QOS_BEST_EFFORT_MAX_BPS", str(capacity)))),
        }
        validate_queue_bandwidth(capacity, settings)
    except (TypeError, ValueError) as exc:
        print("Invalid QoS bandwidth configuration: %s" % exc, file=sys.stderr)
        return 2

    failures = []
    for port in args.ports:
        try:
            configure_port(port, capacity, settings)
            print("Configured HTB queues on %s (capacity=%d bps)" % (port, capacity))
        except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
            detail = getattr(exc, "stderr", None) or str(exc)
            failures.append((port, detail.strip()))
            print("QoS unavailable on %s: %s" % (port, detail.strip()), file=sys.stderr)
    if failures:
        print("QoS setup incomplete on %d/%d switch data ports" % (len(failures), len(args.ports)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
