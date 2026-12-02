"""Regression tests for single-instance Ryu startup."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts" / "start_controller.sh"


def executable(path, text):
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class StartControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bin = Path(self.temp.name) / "bin"
        self.bin.mkdir()
        executable(self.bin / "flock", '#!/bin/sh\n[ "$TEST_LOCKED" = 0 ]\n')
        executable(self.bin / "ss", '#!/bin/sh\nprintf "%s\\n" "$TEST_LISTENERS"\n')
        executable(self.bin / "ryu-manager", '#!/bin/sh\necho RYU_STARTED\n')

    def run_launcher(self, **overrides):
        env = {
            "PATH": "%s:/usr/bin:/bin" % self.bin,
            "HOME": os.environ.get("HOME", ""),
            "TEST_LOCKED": "0",
            "TEST_LISTENERS": "",
        }
        env.update(overrides)
        return subprocess.run(
            ["bash", str(LAUNCHER)],
            cwd=str(ROOT),
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_starts_when_controller_ports_are_free(self):
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("RYU_STARTED", result.stdout)

    def test_refuses_when_controller_port_is_already_listening(self):
        result = self.run_launcher(
            TEST_LISTENERS="LISTEN 0 50 127.0.0.1:6653 0.0.0.0:*"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("refusing a duplicate Ryu instance", result.stderr)
        self.assertNotIn("RYU_STARTED", result.stdout)

    def test_refuses_concurrent_project_controller_start(self):
        result = self.run_launcher(TEST_LOCKED="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("already holds the startup lock", result.stderr)
        self.assertNotIn("RYU_STARTED", result.stdout)


if __name__ == "__main__":
    unittest.main()
