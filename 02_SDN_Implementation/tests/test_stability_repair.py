"""Regression tests for controlled load and newer OVS output."""
import subprocess
import pytest
from scripts.hybrid_controlled_load import pinned_load, rule_specs, COOKIE
from scripts.validation_metrics import parse_ovs_queue_stats, parse_iperf_udp_receiver
from scripts.congestion_reroute_probe import selected_egress_utilization


def test_probe_load_rules_are_scoped_and_cleaned():
    calls = []
    def run(args, **kw):
        calls.append(args)
        assert kw['check'] is True
    with pinned_load(55000, run=run) as rules:
        assert rules == rule_specs(55000)
        assert all('tp_dst=55000' in rule and 'hard_timeout=180' in rule for _, rule in rules)
        assert all('tp_dst=55100' not in rule for _, rule in rules)
    assert len(calls) == 4
    assert all(COOKIE + '/0xffffffffffffffff' in cmd[-1] for cmd in calls[2:])


def test_probe_cleanup_after_exception():
    calls = []
    def run(args, **kw):
        calls.append(args)
    with pytest.raises(ValueError):
        with pinned_load(55000, run=run):
            raise ValueError('probe failed')
    assert [cmd[3] for cmd in calls] == ['add-flow', 'add-flow', 'del-flows', 'del-flows']


def test_ovs_37_queue_parser():
    raw = 'port "s1-eth1" queue 2: bytes=68992560, pkts=45630, errors=0, duration=7s'
    assert parse_ovs_queue_stats(raw) == {2: {'bytes': 68992560, 'packets': 45630, 'errors': 0}}


def test_iperf_retry_reports_are_not_primary_summary():
    raw = ('[1] 0.0-20.0 sec 81.8 MBytes 34.3 Mbits/sec 0.641 ms 5786/64149 (9%)\n'
           '[2] 0.0-0.01 sec 4.31 KBytes 4.11 Mbits/sec 817.115 ms 64150/64153 (1e+02%)')
    assert parse_iperf_udp_receiver(raw)['received_mbps'] == 34.3


def test_selected_egress_utilization_is_directional():
    status = {'max_utilization': .95, 'links': [{'src_dpid':'0000000000000004','src_port':2,'src_utilization':.9,
          'dst_dpid':'0000000000000002','dst_port':3,'dst_utilization':.2}]}
    assert selected_egress_utilization(status,2,3) == .2
    assert selected_egress_utilization(status,2,4) is None
