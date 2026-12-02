"""Mocked OVSDB lifecycle tests for managed QoS/queue configuration."""

from contextlib import redirect_stderr, redirect_stdout
import io
import os
import subprocess
import unittest
from unittest.mock import patch

from scripts import configure_ovs_qos as qos_setup


OWNER = qos_setup.OWNER
QOS = "11111111-1111-1111-1111-111111111111"
Q1 = "22222222-2222-2222-2222-222222222222"
Q2 = "33333333-3333-3333-3333-333333333333"
Q3 = "44444444-4444-4444-4444-444444444444"
OTHER_QOS = "55555555-5555-5555-5555-555555555555"
OTHER_QUEUE = "66666666-6666-6666-6666-666666666666"


def _external_ids(port, owner=OWNER):
    return "{managed-by=%s, port=%s}" % (owner, port)


class FakeOvs:
    def __init__(self):
        self.ports = {}
        self.qos = {}
        self.queues = {}
        self.commands = []
        self.fail_destroy = False

    def add_managed_port(self, port, qos_uuid=QOS, queue_uuids=(Q1, Q2, Q3)):
        self.ports[port] = qos_uuid
        self.qos[qos_uuid] = {"port": port, "queues": list(queue_uuids)}
        for queue_uuid in queue_uuids:
            self.queues[queue_uuid] = port

    def vsctl(self, *args):
        self.commands.append(("vsctl", list(args)))
        if args[:2] == ("get", "Port"):
            port = args[2]
            if port not in self.ports:
                raise subprocess.CalledProcessError(1, ["ovs-vsctl", *args])
            return self.ports[port] or "[]"
        if args[:2] == ("get", "QoS"):
            qos_uuid = args[2]
            row = self.qos[qos_uuid]
            if args[3] == "external_ids":
                return _external_ids(row["port"], row.get("owner", OWNER))
            if args[3] == "queues":
                return "{" + ", ".join(
                    "%d=%s" % (index + 1, uuid)
                    for index, uuid in enumerate(row["queues"])
                ) + "}"
        if args[:2] == ("get", "Queue"):
            queue_uuid = args[2]
            if args[3] == "external_ids":
                return _external_ids(self.queues[queue_uuid])
        if "find" in args:
            table = args[args.index("find") + 1]
            if table == "QoS":
                return "\n".join(
                    uuid for uuid, row in self.qos.items()
                    if row.get("owner", OWNER) == OWNER
                )
            if table == "Queue":
                return "\n".join(self.queues)
        raise AssertionError("unexpected vsctl call: %r" % (args,))

    def run(self, args, **kwargs):
        self.commands.append(("run", list(args)))
        if self.fail_destroy and "destroy" in args:
            raise subprocess.CalledProcessError(
                1, args, stderr="simulated teardown failure"
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")


class ConfigureOvsQosTests(unittest.TestCase):
    def setUp(self):
        self.ovs = FakeOvs()
        self.ovs.ports["p1"] = None
        self.vsctl_patch = patch.object(qos_setup, "vsctl", side_effect=self.ovs.vsctl)
        self.run_patch = patch.object(qos_setup.subprocess, "run", side_effect=self.ovs.run)
        self.vsctl_patch.start()
        self.run_patch.start()
        self.addCleanup(self.vsctl_patch.stop)
        self.addCleanup(self.run_patch.stop)

    def test_first_configuration_creates_three_queues_and_one_owned_qos(self):
        qos_setup.configure_port("p1", 100_000_000, qos_setup.default_queue_settings())

        run_commands = [
            command for kind, command in self.ovs.commands if kind == "run"
        ]
        self.assertEqual(len(run_commands), 1)
        command = run_commands[0]
        self.assertEqual(command.count("create"), 4)
        self.assertEqual(command.count("Queue"), 3)
        self.assertEqual(command.count("QoS"), 1)
        self.assertIn("external_ids:managed-by=" + OWNER, command)
        self.assertIn("external_ids:port=p1", command)
        self.assertNotIn("destroy", command)

    def test_second_configuration_removes_only_previous_owned_rows(self):
        self.ovs.add_managed_port("p1")
        self.ovs.add_managed_port("p2", qos_uuid=OTHER_QOS, queue_uuids=(OTHER_QUEUE,))
        self.ovs.qos[OTHER_QOS]["owner"] = "someone-else"
        self.ovs.queues[OTHER_QUEUE] = "p2"

        qos_setup.configure_port("p1", 100_000_000, qos_setup.default_queue_settings())

        run_commands = [
            command for kind, command in self.ovs.commands if kind == "run"
        ]
        self.assertEqual(len(run_commands), 2)
        cleanup = run_commands[1]
        self.assertIn("destroy", cleanup)
        self.assertIn(QOS, cleanup)
        self.assertIn(Q1, cleanup)
        self.assertIn(Q2, cleanup)
        self.assertIn(Q3, cleanup)
        self.assertNotIn(OTHER_QOS, cleanup)
        self.assertNotIn(OTHER_QUEUE, cleanup)

    def test_unrelated_qos_is_refused_without_modification(self):
        self.ovs.add_managed_port("p1", qos_uuid=OTHER_QOS, queue_uuids=(OTHER_QUEUE,))
        self.ovs.qos[OTHER_QOS]["owner"] = "someone-else"

        with self.assertRaisesRegex(RuntimeError, "refusing to replace"):
            qos_setup.configure_port("p1", 100_000_000, qos_setup.default_queue_settings())

        self.assertFalse(any(kind == "run" for kind, _command in self.ovs.commands))

    def test_failed_teardown_is_reported_and_points_to_sweep(self):
        self.ovs.add_managed_port("p1")
        self.ovs.fail_destroy = True

        with self.assertRaisesRegex(RuntimeError, "previous managed rows.*--cleanup --sweep"):
            qos_setup.configure_port("p1", 100_000_000, qos_setup.default_queue_settings())

        self.assertEqual(len([1 for kind, _command in self.ovs.commands if kind == "run"]), 2)

    def test_cleanup_port_detaches_and_removes_only_owned_rows(self):
        self.ovs.add_managed_port("p1")
        self.ovs.add_managed_port("p2", qos_uuid=OTHER_QOS, queue_uuids=(OTHER_QUEUE,))
        self.ovs.qos[OTHER_QOS]["owner"] = "someone-else"

        removed = qos_setup.cleanup_port("p1")

        self.assertEqual(removed[0], QOS)
        self.assertEqual(set(removed[1:]), {Q1, Q2, Q3})
        _kind, command = [
            item for item in self.ovs.commands if item[0] == "run"
        ][0]
        self.assertEqual(command[:6], ["ovs-vsctl", "--", "--if-exists", "clear", "Port", "p1"])
        self.assertIn("destroy", command)
        self.assertIn(QOS, command)
        self.assertNotIn(OTHER_QOS, command)
        self.assertNotIn(OTHER_QUEUE, command)

    def test_explicit_sweep_removes_stale_owned_rows_only(self):
        self.ovs.add_managed_port("old-port")
        self.ovs.ports["old-port"] = None  # Port disappeared; owned rows remain stale.

        swept = qos_setup.sweep_managed_rows()

        self.assertEqual(swept["qos"], [QOS])
        self.assertEqual(set(swept["queues"]), {Q1, Q2, Q3})
        self.assertEqual(swept["cleared_ports"], [])
        _kind, command = self.ovs.commands[-1]
        self.assertIn(QOS, command)
        for queue_uuid in (Q1, Q2, Q3):
            self.assertIn(queue_uuid, command)

    def test_cleanup_sweep_main_removes_stale_owned_rows(self):
        self.ovs.add_managed_port("old-port")
        self.ovs.ports["old-port"] = None
        stdout = io.StringIO()

        with patch.dict(os.environ, {"SDN_QOS_ENABLED": "0"}):
            with redirect_stdout(stdout):
                result = qos_setup.main(
                    ["--cleanup", "--sweep", "--ports", "p1"]
                )

        self.assertEqual(result, 0)
        self.assertIn("Swept 1 QoS and 3 Queue rows", stdout.getvalue())
        _kind, command = [
            item for item in self.ovs.commands if item[0] == "run"
        ][-1]
        self.assertIn(QOS, command)
        for queue_uuid in (Q1, Q2, Q3):
            self.assertIn(queue_uuid, command)

    def test_cleanup_main_returns_failure_when_target_cleanup_fails(self):
        self.ovs.add_managed_port("p1", qos_uuid=OTHER_QOS, queue_uuids=(OTHER_QUEUE,))
        self.ovs.qos[OTHER_QOS]["owner"] = "someone-else"
        stdout, stderr = io.StringIO(), io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = qos_setup.main(["--cleanup", "--ports", "p1"])

        self.assertEqual(result, 1)
        self.assertIn("QoS cleanup incomplete", stderr.getvalue())
        self.assertIn("no unrelated QoS rows were changed", stderr.getvalue())

    def test_qos_disabled_main_performs_no_ovsdb_changes(self):
        with patch.dict(os.environ, {"SDN_QOS_ENABLED": "0"}):
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = qos_setup.main(["--ports", "p1"])

        self.assertEqual(result, 0)
        self.assertIn("disabled", stdout.getvalue())
        self.assertFalse(self.ovs.commands)

    def test_incomplete_configuration_is_not_reported_as_success(self):
        with patch.object(
            qos_setup, "configure_port", side_effect=RuntimeError("unsupported port")
        ):
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = qos_setup.main(["--ports", "p1", "p2"])

        self.assertEqual(result, 1)
        self.assertIn("QoS setup incomplete on 2/2", stderr.getvalue())
        self.assertNotIn("Configured HTB queues", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
