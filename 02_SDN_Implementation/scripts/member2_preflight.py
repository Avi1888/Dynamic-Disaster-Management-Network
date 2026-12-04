"""Fail-closed live readiness and capacity helpers for the existing SDN project."""
import json
import math
import os
import subprocess
import time
from urllib.request import urlopen

STATUS = 'http://127.0.0.1:8080/topology/status'


def capacity_bps(env=None):
    env = os.environ if env is None else env
    values = [int(env[k]) for k in ('SDN_DEFAULT_LINK_BPS', 'SDN_QOS_LINK_BPS') if k in env]
    if any(v <= 0 for v in values) or len(set(values)) > 1:
        raise ValueError('Set SDN_DEFAULT_LINK_BPS and SDN_QOS_LINK_BPS to the same positive integer')
    return values[0] if values else 100_000_000


def ready(snapshot):
    return snapshot.get('connected_switch_count') == 6 and snapshot.get('active_directed_links') == 18


def read_status():
    with urlopen(STATUS, timeout=3) as response:
        return json.load(response)


def wait_ready(timeout=60, read=read_status, clock=time.monotonic, sleep=time.sleep):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Readiness timeout must be positive')
    deadline = clock() + timeout
    consecutive = 0
    last = None
    while clock() < deadline:
        try:
            last = read()
            consecutive = consecutive + 1 if ready(last) else 0
            if consecutive >= 3:
                return last
        except (OSError, ValueError, TypeError) as exc:
            last = str(exc)
            consecutive = 0
        sleep(1)
    raise RuntimeError('Controller discovery not stable (expected 6 switches/18 directed links): %r' % last)


def apply_baseline_cap(ports, bps, run=subprocess.run):
    """Cap best-effort switch egress when OVS class queues are disabled.

    Only call on interfaces created by this Mininet session, after managed
    OVS QoS cleanup. OVS class-enabled mode owns its own HTB qdiscs.
    """
    if not isinstance(bps, int) or bps <= 0:
        raise ValueError('capacity must be a positive integer')
    for port in ports:
        run(['tc', 'qdisc', 'replace', 'dev', port, 'root', 'tbf',
             'rate', str(bps) + 'bit', 'burst', str(max(1600, bps // 800)) + 'b',
             'latency', '50ms'], check=True)
