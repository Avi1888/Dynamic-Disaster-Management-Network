"""Tests for fail-closed OVS STP configuration with managed BUM forwarding."""

import unittest

from topology.stp import disable_ovs_stp


class OvsStpTests(unittest.TestCase):
    def test_disables_stp_for_each_bridge(self):
        commands = []

        def record(command, check=False):
            commands.append((command, check))

        result = disable_ovs_stp(["s1", "s2", "s6"], record)

        self.assertEqual(result, ["s1", "s2", "s6"])
        self.assertEqual(
            commands,
            [
                (["ovs-vsctl", "set", "Bridge", name, "stp_enable=false"], True)
                for name in ("s1", "s2", "s6")
            ],
        )

    def test_stops_on_first_ovs_configuration_error(self):
        commands = []

        def fail_second(command, check=False):
            commands.append(command)
            if command[3] == "s2":
                raise RuntimeError("ovsdb error")

        with self.assertRaisesRegex(RuntimeError, "ovsdb error"):
            disable_ovs_stp(["s1", "s2", "s3"], fail_second)

        self.assertEqual([command[3] for command in commands], ["s1", "s2"])


if __name__ == "__main__":
    unittest.main()
