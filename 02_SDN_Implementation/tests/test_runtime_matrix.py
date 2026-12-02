"""Offline tests for Phase 9 topology-convergence checks."""

import ast
import json
from pathlib import Path
import re
import time
import unittest
from types import SimpleNamespace

from controller.failures import managed_fabric_status, topology_observation_ready


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "phase9_runtime_matrix.py"
)
SWITCHES = ("s1", "s2", "s3", "s4", "s5", "s6")
INTER_SWITCH_LINKS = (
    ("s1", "s1-eth4", "s2", "s2-eth2"),
    ("s1", "s1-eth5", "s3", "s3-eth2"),
    ("s2", "s2-eth3", "s4", "s4-eth2"),
    ("s3", "s3-eth3", "s4", "s4-eth3"),
    ("s2", "s2-eth4", "s5", "s5-eth2"),
    ("s3", "s3-eth4", "s6", "s6-eth2"),
    ("s4", "s4-eth4", "s5", "s5-eth3"),
    ("s4", "s4-eth5", "s6", "s6-eth3"),
    ("s5", "s5-eth4", "s6", "s6-eth4"),
)


def load_convergence_functions():
    """Load only the tested definitions; the script itself runs live matrix work."""
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    names = {
        "capture_link_state",
        "forwarding_topology_status",
        "qos_comparison_traffic_specs",
        "run_qos_comparison_load",
        "run_qos_disabled_comparison",
        "set_emergency_mode",
        "summarize_link_failure",
        "wait_for_topology_convergence",
        "controller_environment",
    }
    constants = {
        "EXPECTED_INTER_SWITCH_LINKS",
        "QOS_COMPARISON_OFFERED_RATE",
        "QOS_COMPARISON_DURATION_SECONDS",
        "CONTROLLER_SETTING_ENV",
    }
    definitions = [
        node for node in tree.body
        if (
            isinstance(node, ast.FunctionDef) and node.name in names
        ) or (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id in constants
                for target in node.targets
            )
        )
    ]
    namespace = {
        "json": json,
        "re": re,
        "time": time,
        "RYU_RE": re.compile(r"Switch ([0-9a-f]+) connected using OpenFlow 1\.3"),
        "EXPECTED_INTER_SWITCH_LINKS": 9,
        "EXPECTED_DIRECTED_LINKS": 18,
        "EXPECTED_PAIRWISE_PAIRS": 8 * 7,
        "managed_fabric_status": managed_fabric_status,
        "topology_observation_ready": topology_observation_ready,
    }
    exec(
        compile(ast.Module(body=definitions, type_ignores=[]), str(SCRIPT_PATH), "exec"),
        namespace,
    )
    return namespace


def make_topology():
    links = []
    stp_ports = {}
    for node1, intf1, node2, intf2 in INTER_SWITCH_LINKS:
        links.append({
            "node1": node1,
            "intf1": intf1,
            "intf1_up": True,
            "node2": node2,
            "intf2": intf2,
            "intf2_up": True,
        })
        stp_ports[intf1] = {"stp_state": "disabled"}
        stp_ports[intf2] = {"stp_state": "disabled"}

    # A host-facing edge has no STP state and must not enter the switch graph.
    links.append({
        "node1": "h1",
        "intf1": "h1-eth0",
        "intf1_up": True,
        "node2": "s1",
        "intf2": "s1-eth1",
        "intf2_up": True,
    })
    return links, stp_ports, {switch: False for switch in SWITCHES}


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeLog:
    def __init__(self, text):
        self.text = text

    def read_text(self, errors="replace"):
        return self.text


class RuntimeMatrixConvergenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.functions = load_convergence_functions()

    def _status(self, links=None, stp_ports=None, stp_enabled=None,
                expected_down_links=()):
        default_links, default_ports, default_stp = make_topology()
        return self.functions["forwarding_topology_status"](
            SWITCHES,
            default_links if links is None else links,
            default_ports if stp_ports is None else stp_ports,
            default_stp if stp_enabled is None else stp_enabled,
            expected_down_links,
        )

    def _wait(self, links=None, stp_ports=None, stp_enabled=None,
              log_text=None, stable_samples=6, expected_down_links=()):
        default_links, default_ports, default_stp = make_topology()
        snapshot = {
            "switches": list(SWITCHES),
            "mininet_links": default_links if links is None else links,
            "stp_ports": default_ports if stp_ports is None else stp_ports,
            "stp_enabled": default_stp if stp_enabled is None else stp_enabled,
        }
        namespace = load_convergence_functions()
        namespace["time"] = FakeClock()
        namespace["capture_link_state"] = lambda details=False: snapshot
        if log_text is None:
            directed_links = 18 - 2 * len(expected_down_links)
            log_text = "".join(
                "Switch %016x connected using OpenFlow 1.3\n" % number
                for number in range(1, 7)
            ) + "active_directed_links=%d\n" % directed_links
        return namespace["wait_for_topology_convergence"](
            FakeLog(log_text),
            timeout=20,
            stable_samples=stable_samples,
            expected_down_links=expected_down_links,
        )

    def test_all_physical_links_are_ready_with_controller_managed_broadcast(self):
        status = self._status()
        self.assertTrue(status["ready"], status["reasons"])
        self.assertEqual(status["forwarding_switches"], list(SWITCHES))
        self.assertEqual(status["inter_switch_links"], 9)

    def test_mocked_links_match_all_nine_physical_inter_switch_links(self):
        links, ports, _stp_enabled = make_topology()
        observed = {
            (link["node1"], link["intf1"], link["node2"], link["intf2"])
            for link in links
            if link["node1"] in SWITCHES and link["node2"] in SWITCHES
        }
        self.assertEqual(observed, set(INTER_SWITCH_LINKS))
        self.assertEqual(len(INTER_SWITCH_LINKS), 9)
        self.assertTrue(all(
            ports[link["intf1"]]["stp_state"] == "disabled"
            and ports[link["intf2"]]["stp_state"] == "disabled"
            for link in links
            if link["node1"] in SWITCHES and link["node2"] in SWITCHES
        ))

    def test_missing_physical_inter_switch_link_is_not_ready(self):
        links, ports, _stp_enabled = make_topology()
        links.pop(0)
        status = self._status(links, ports)
        self.assertFalse(status["ready"])
        self.assertTrue(any("8/9 physical inter-switch links" in reason
                            for reason in status["reasons"]))

    def test_unexpected_link_cannot_substitute_for_configured_physical_link(self):
        links, ports, stp_enabled = make_topology()
        links[0] = dict(links[0], intf1="s1-eth6")
        status = self._status(links, ports, stp_enabled)
        self.assertFalse(status["ready"])
        self.assertTrue(any("physical inter-switch link is missing" in reason
                            for reason in status["reasons"]))

    def test_restored_inter_switch_port_still_listening_is_not_ready(self):
        links, ports, _stp_enabled = make_topology()
        ports["s2-eth2"]["stp_state"] = "listening"
        status = self._status(links, ports)
        self.assertFalse(status["ready"])
        self.assertTrue(any("incompatible STP state listening" in reason
                            for reason in status["reasons"]))

    def test_inter_switch_port_still_learning_is_not_ready(self):
        links, ports, _stp_enabled = make_topology()
        ports["s3-eth3"]["stp_state"] = "learning"
        status = self._status(links, ports)
        self.assertFalse(status["ready"])
        self.assertTrue(any("incompatible STP state learning" in reason
                            for reason in status["reasons"]))

    def test_disabled_stp_does_not_require_per_port_stp_state(self):
        links, ports, _stp_enabled = make_topology()
        del ports["s4-eth3"]
        status = self._status(links, ports)
        self.assertTrue(status["ready"], status["reasons"])

    def test_missing_bridge_stp_configuration_is_not_ready(self):
        links, ports, stp_enabled = make_topology()
        del stp_enabled["s6"]
        status = self._status(links, ports, stp_enabled)
        self.assertFalse(status["ready"])
        self.assertTrue(any("missing or enabled on s6" in reason
                            for reason in status["reasons"]))

    def test_disconnected_usable_fabric_is_not_ready(self):
        links, ports, _stp_enabled = make_topology()
        for endpoint in ("s1-eth5", "s3-eth3", "s3-eth4"):
            link = next(row for row in links if endpoint in (row["intf1"], row["intf2"]))
            link["intf1_up"] = False
            link["intf2_up"] = False
        status = self._status(links, ports)
        self.assertFalse(status["ready"])
        self.assertTrue(
            any("usable inter-switch graph connects" in reason
                for reason in status["reasons"])
        )

    def test_down_inter_switch_interface_is_not_ready(self):
        links, _, _ = make_topology()
        links[0]["intf2_up"] = False
        status = self._status(links)
        self.assertFalse(status["ready"])
        self.assertTrue(
            any("down or unavailable interface" in reason
                for reason in status["reasons"])
        )

    def test_expected_down_link_allows_connected_failover_topology(self):
        links, ports, _stp_enabled = make_topology()
        links[0]["intf1_up"] = False
        links[0]["intf2_up"] = False
        status = self._status(
            links, ports, expected_down_links=(("s1-eth4", "s2-eth2"),)
        )
        self.assertTrue(status["ready"], status["reasons"])

    def test_controller_discovery_must_include_expected_down_link_state(self):
        links, ports, _stp_enabled = make_topology()
        links[0]["intf1_up"] = False
        links[0]["intf2_up"] = False
        expected_down = (("s1-eth4", "s2-eth2"),)
        result = self._wait(
            links=links,
            stp_ports=ports,
            expected_down_links=expected_down,
        )
        self.assertTrue(result["stable"], result["convergence_reasons"])
        self.assertEqual(result["active_directed_links"], 16)

    def test_recovery_requires_link_and_controller_managed_ports_to_be_ready(self):
        links, ports, _stp_enabled = make_topology()
        links[0]["intf1_up"] = False
        links[0]["intf2_up"] = False
        result = self._wait(links, ports)
        self.assertFalse(result["stable"])

        links[0]["intf1_up"] = True
        links[0]["intf2_up"] = True
        ports["s1-eth4"]["stp_state"] = "forwarding"
        ports["s2-eth2"]["stp_state"] = "listening"
        result = self._wait(links, ports)
        self.assertFalse(result["stable"])
        self.assertTrue(any(
            "incompatible STP state listening" in reason
            for reason in result["convergence_reasons"]
        ))
        ports["s2-eth2"]["stp_state"] = "disabled"
        result = self._wait(links, ports)
        self.assertTrue(result["stable"], result["convergence_reasons"])

    def test_valid_topology_must_remain_stable_for_required_samples(self):
        result = self._wait(stable_samples=6)
        self.assertTrue(result["stable"])
        self.assertEqual(result["stable_samples"], 6)

    def test_stale_complete_controller_log_cannot_override_disconnected_graph(self):
        links, ports, _stp_enabled = make_topology()
        for endpoint in ("s1-eth5", "s3-eth3", "s3-eth4"):
            link = next(row for row in links if endpoint in (row["intf1"], row["intf2"]))
            link["intf1_up"] = False
            link["intf2_up"] = False
        result = self._wait(links, ports)
        self.assertFalse(result["stable"])
        self.assertTrue(any(
            "usable inter-switch graph connects" in reason
            for reason in result["convergence_reasons"]
        ))

    def test_live_topology_can_converge_when_ryu_link_count_is_zero(self):
        connected_lines = "".join(
            "Switch %016x connected using OpenFlow 1.3\n" % number
            for number in range(1, 7)
        ) + "active_directed_links=0\n"
        result = self._wait(log_text=connected_lines)
        self.assertFalse(result["stable"])
        self.assertEqual(result["active_directed_links"], 0)
        self.assertFalse(result["controller_discovery_ready"])
        self.assertIn("0/18 directed links", result["controller_discovery_diagnostic"])

    def test_controller_restarts_preserve_original_routing_parameters(self):
        namespace = load_convergence_functions()
        configured = namespace["controller_environment"](
            {
                "PATH": "mininet-path",
                "SDN_STATS_INTERVAL": "99",
                "SDN_DEFAULT_LINK_BPS": "123",
            },
            {
                "SDN_STATS_INTERVAL": "2",
                "SDN_HYBRID_CONGESTION_THRESHOLD": "0.72",
                "SDN_HYBRID_HYSTERESIS": "0.12",
            },
            "hybrid",
            False,
        )
        self.assertEqual(configured["PATH"], "mininet-path")
        self.assertEqual(configured["SDN_STATS_INTERVAL"], "2")
        self.assertEqual(configured["SDN_HYBRID_CONGESTION_THRESHOLD"], "0.72")
        self.assertEqual(configured["SDN_HYBRID_HYSTERESIS"], "0.12")
        self.assertNotIn("SDN_DEFAULT_LINK_BPS", configured)
        self.assertEqual(configured["SDN_ROUTING_ALGORITHM"], "hybrid")
        self.assertEqual(configured["SDN_QOS_ENABLED"], "0")

    def test_capture_link_state_records_interface_states_without_live_ovs(self):
        class FakeInterface:
            def __init__(self, name, node, up):
                self.name = name
                self.node = SimpleNamespace(name=node)
                self.up = up

            def isUp(self):
                return self.up

        link = SimpleNamespace(
            intf1=FakeInterface("s1-eth4", "s1", True),
            intf2=FakeInterface("s2-eth2", "s2", False),
        )
        namespace = load_convergence_functions()
        namespace["net"] = SimpleNamespace(
            links=[link],
            switches=[SimpleNamespace(name=name) for name in SWITCHES],
        )
        def fake_command(args):
            if "Bridge" in args:
                return {"stdout": "".join(
                    'name : "%s"\nstp_enable : false\n' % switch
                    for switch in SWITCHES
                )}
            return {"stdout": (
                'name : "s1-eth4"\nstatus : {stp_state=forwarding}\n'
                'name : "s2-eth2"\nstatus : {stp_state=listening}\n'
            )}

        namespace["command"] = fake_command
        state = namespace["capture_link_state"](details=False)
        self.assertEqual(state["switches"], list(SWITCHES))
        self.assertEqual(state["mininet_links"][0]["intf1_up"], True)
        self.assertEqual(state["mininet_links"][0]["intf2_up"], False)
        self.assertEqual(state["stp_ports"]["s2-eth2"]["stp_state"], "listening")
        self.assertEqual(state["stp_enabled"]["s1"], False)

    def test_lossless_outage_and_restoration_pass(self):
        phase = self._clean_phase()
        result = self.functions["summarize_link_failure"](phase, phase, phase)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["failover_status"], "PASS")
        self.assertEqual(result["recovery_status"], "PASS")

    def test_outage_loss_is_reported_separately_from_successful_recovery(self):
        before = self._clean_phase()
        down = self._clean_phase(pingall_loss=5.357142857142857)
        restored = self._clean_phase()
        result = self.functions["summarize_link_failure"](before, down, restored)
        self.assertEqual(result["failover_status"], "DEGRADED")
        self.assertEqual(result["recovery_status"], "PASS")
        self.assertIn("FAIL:", result["status"])
        self.assertIn("outage pingall loss was 5.357%", result["status"])
        self.assertEqual(
            result["phase_summary"]["down"]["pairwise_failed_pairs"], 0
        )

    def test_post_restoration_packet_loss_is_a_recovery_failure(self):
        before = self._clean_phase()
        down = self._clean_phase()
        restored = self._clean_phase(
            pingall_loss=1.0,
            pairwise_losses=(0.0,) * 55 + (1.0,),
        )
        result = self.functions["summarize_link_failure"](before, down, restored)
        self.assertEqual(result["failover_status"], "PASS")
        self.assertEqual(result["recovery_status"], "FAIL")
        self.assertIn("post-restoration recovery did not meet", result["status"])

    def test_incomplete_pairwise_matrix_cannot_report_lossless_failover(self):
        before = self._clean_phase()
        down = self._clean_phase(pairwise_losses=(0.0,) * 55)
        restored = self._clean_phase()
        result = self.functions["summarize_link_failure"](before, down, restored)
        self.assertEqual(result["failover_status"], "FAIL")
        self.assertNotEqual(result["status"], "PASS")
        self.assertFalse(result["phase_summary"]["down"]["metrics_complete"])

    def test_qos_enabled_and_disabled_phases_share_one_traffic_profile(self):
        namespace = load_convergence_functions()
        calls = []
        namespace["run_parallel_iperf"] = (
            lambda specs, offered, duration: calls.append(
                (specs, offered, duration)
            ) or {"status": "COMPLETED"}
        )
        namespace["run_qos_comparison_load"]()
        expected_specs = (
            ("r1", "h1", 5001, "hospital_emergency"),
            ("r2", "h1", 5204, "rescue"),
            ("p1", "h1", 5203, "public_best_effort"),
        )
        self.assertEqual(
            calls,
            [(
                expected_specs,
                namespace["QOS_COMPARISON_OFFERED_RATE"],
                namespace["QOS_COMPARISON_DURATION_SECONDS"],
            )],
        )

    def test_qos_disabled_phase_preserves_emergency_state_during_load(self):
        namespace = load_convergence_functions()
        events = []
        namespace["state"] = {"emergency_qos": {}}
        namespace["run_pingall"] = lambda: {"loss_percent": 0.0}
        namespace["rest"] = lambda method, mode: (
            events.append(("rest", method, mode))
            or {
                "status": 200,
                "body": json.dumps({"emergency_mode": mode.upper()}),
            }
        )
        namespace["snapshot_switches"] = lambda label: (
            events.append(("snapshot", label)) or {"label": label}
        )
        namespace["run_qos_comparison_load"] = lambda: (
            events.append(("load", "emergency-on")) or {"status": "COMPLETED"}
        )

        namespace["run_qos_disabled_comparison"]()

        self.assertEqual(
            events,
            [
                ("rest", "POST", "on"),
                ("snapshot", "qos_disabled_before"),
                ("load", "emergency-on"),
                ("snapshot", "qos_disabled"),
                ("rest", "POST", "off"),
            ],
        )
        self.assertIn(
            "emergency mode ON",
            namespace["state"]["emergency_qos"]["qos_disabled_status"],
        )

    def test_qos_disabled_phase_skips_traffic_without_clean_baseline(self):
        namespace = load_convergence_functions()
        events = []
        namespace["state"] = {"emergency_qos": {}}
        namespace["run_pingall"] = lambda: {"loss_percent": 1.0}
        namespace["rest"] = lambda *_args: events.append("REST")
        namespace["snapshot_switches"] = lambda *_args: events.append("snapshot")
        namespace["run_qos_comparison_load"] = lambda: events.append("load")

        namespace["run_qos_disabled_comparison"]()

        self.assertEqual(events, [])
        self.assertEqual(
            namespace["state"]["emergency_qos"]["qos_disabled_load"]["status"],
            "NOT TESTED",
        )

    def test_qos_disabled_phase_attempts_to_turn_emergency_off_after_api_mismatch(self):
        namespace = load_convergence_functions()
        events = []
        namespace["state"] = {"emergency_qos": {}}
        namespace["run_pingall"] = lambda: {"loss_percent": 0.0}

        def fake_rest(_method, mode):
            events.append(mode)
            reported = "OFF" if mode == "on" else "OFF"
            return {
                "status": 200,
                "body": json.dumps({"emergency_mode": reported}),
            }

        namespace["rest"] = fake_rest
        namespace["snapshot_switches"] = lambda _label: events.append("snapshot")
        namespace["run_qos_comparison_load"] = lambda: events.append("load")

        with self.assertRaises(RuntimeError):
            namespace["run_qos_disabled_comparison"]()

        self.assertEqual(events, ["on", "off"])

    @staticmethod
    def _clean_phase(pingall_loss=0.0, pairwise_losses=None):
        if pairwise_losses is None:
            pairwise_losses = (0.0,) * 56
        return {
            "convergence": {"stable": True},
            "pingall": {"loss_percent": pingall_loss},
            "pairwise_pings": [
                {"loss_percent": loss} for loss in pairwise_losses
            ],
        }


if __name__ == "__main__":
    unittest.main()
