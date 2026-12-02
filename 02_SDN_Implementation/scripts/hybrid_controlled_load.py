"""Exact, temporary laboratory load rules; never used for the measured probe flow."""
from contextlib import contextmanager
import subprocess

COOKIE = '0xd15a58f1'


def rule_specs(port):
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError('invalid UDP load port')
    match = ('cookie=%s,priority=250,hard_timeout=180,udp,nw_src=10.0.0.1,'
             'nw_dst=10.0.0.4,tp_dst=%d,' % (COOKIE, port))
    return [('s2', match + 'in_port=2,actions=set_queue:3,output:1'),
            ('s1', match + 'in_port=1,actions=set_queue:3,output:4')]


@contextmanager
def pinned_load(port, run=subprocess.run):
    """Keep only the background H1->H2 UDP load on S1->S2 during measurement.

    The trigger has a different destination port and is entirely Ryu-routed.
    The dedicated cookie, exact tuple and hard timeout limit cleanup scope.
    """
    rules = rule_specs(port)
    try:
        for switch, rule in rules:
            run(['ovs-ofctl', '-O', 'OpenFlow13', 'add-flow', switch, rule], check=True)
        yield rules
    finally:
        errors = []
        for switch, _ in reversed(rules):
            try:
                run(['ovs-ofctl', '-O', 'OpenFlow13', 'del-flows', switch,
                     'cookie=%s/0xffffffffffffffff,udp,nw_src=10.0.0.1,nw_dst=10.0.0.4,tp_dst=%d' % (COOKIE, port)], check=True)
            except (OSError, subprocess.CalledProcessError) as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError('Controlled load cleanup failed: ' + '; '.join(errors))
