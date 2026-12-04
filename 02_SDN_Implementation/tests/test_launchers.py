"""Environment-forwarding and validation tests for the privileged launchers."""

import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts" / "run_topology.sh"


def _bash_command():
    """Use native Git Bash on Windows instead of the WSL app alias."""
    if os.name == "nt":
        candidates = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Git" / "bin" / "bash.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Git" / "usr" / "bin" / "bash.exe",
        )
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    return shutil.which("bash") or "bash"
FORWARDED_QOS = {
    "SDN_QOS_ENABLED": "1",
    "SDN_QOS_LINK_BPS": "200000000",
    "SDN_QOS_EMERGENCY_MIN_BPS": "40000000",
    "SDN_QOS_EMERGENCY_MAX_BPS": "200000000",
    "SDN_QOS_RESCUE_MIN_BPS": "50000000",
    "SDN_QOS_RESCUE_MAX_BPS": "200000000",
    "SDN_QOS_BEST_EFFORT_MIN_BPS": "20000000",
    "SDN_QOS_BEST_EFFORT_MAX_BPS": "200000000",
}


def _executable(path, text):
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class LauncherEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bin = Path(self.temp.name) / "bin"
        self.bin.mkdir()
        # sudo must pass its arguments to env without trying to change users.
        _executable(self.bin / "sudo", "#!/bin/sh\nexec \"$@\"\n")
        # python3 is the stubbed topology child: report only the environment.
        _executable(
            self.bin / "python3",
            "#!/bin/sh\n"
            "for name in SDN_STP_STARTUP_WAIT %s; do\n"
            "  eval \"value=\\${$name-__UNSET__}\"\n"
            "  printf 'CHILD %%s=%%s\\n' \"$name\" \"$value\"\n"
            "done\n" % " ".join(FORWARDED_QOS),
        )

    def _run(self, extra_env):
        env = {
            "PATH": "%s:/usr/bin:/bin" % self.bin,
            "HOME": os.environ.get("HOME", ""),
        }
        env.update(FORWARDED_QOS)
        env.update(extra_env)
        return subprocess.run(
            [_bash_command(), str(LAUNCHER)],
            cwd=str(ROOT),
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_forwards_startup_wait_and_all_qos_variables_through_sudo(self):
        result = self._run({"SDN_STP_STARTUP_WAIT": "5"})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("CHILD SDN_STP_STARTUP_WAIT=5", result.stdout)
        for name, value in FORWARDED_QOS.items():
            self.assertIn("CHILD %s=%s" % (name, value), result.stdout)

    def test_unset_startup_wait_uses_topology_default(self):
        result = self._run({})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("CHILD SDN_STP_STARTUP_WAIT=__UNSET__", result.stdout)

    def test_invalid_startup_wait_is_rejected_before_sudo(self):
        for value in ("fast", "-1", "nan", "inf"):
            with self.subTest(value=value):
                result = self._run({"SDN_STP_STARTUP_WAIT": value})

                self.assertEqual(result.returncode, 2)
                self.assertIn(
                    "SDN_STP_STARTUP_WAIT must be a non-negative number",
                    result.stderr,
                )
                self.assertNotIn("CHILD ", result.stdout)


if __name__ == "__main__":
    unittest.main()
