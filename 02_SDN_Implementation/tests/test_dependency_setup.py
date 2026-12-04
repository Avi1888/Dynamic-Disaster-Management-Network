"""Focused tests for Ryu/Eventlet installation compatibility."""
from pathlib import Path
import tempfile
import unittest

from scripts.patch_ryu_eventlet_compat import (
    EVENTLET_VERSION,
    MARKER,
    NEW_BLOCK,
    OLD_BLOCK,
    RYU_VERSION,
    apply_compatibility,
)


class RyuEventletCompatibilityTests(unittest.TestCase):
    def test_applies_exact_adapter_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "wsgi.py"
            source_path.write_text("before\\n" + OLD_BLOCK + "after\\n", encoding="utf-8")

            self.assertTrue(
                apply_compatibility(source_path, RYU_VERSION, EVENTLET_VERSION)
            )
            patched = source_path.read_text(encoding="utf-8")
            self.assertIn(MARKER, patched)
            self.assertIn("WSGI_LOCAL", patched)
            self.assertNotIn("from eventlet.wsgi import ALREADY_HANDLED", patched)
            self.assertFalse(
                apply_compatibility(source_path, RYU_VERSION, EVENTLET_VERSION)
            )
            self.assertEqual(source_path.read_text(encoding="utf-8"), patched)

    def test_refuses_unknown_dependency_versions_without_editing(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "wsgi.py"
            original = "before\\n" + OLD_BLOCK
            source_path.write_text(original, encoding="utf-8")
            for ryu_version, eventlet_version in (
                ("4.35", EVENTLET_VERSION),
                (RYU_VERSION, "0.30.2"),
            ):
                with self.subTest(ryu=ryu_version, eventlet=eventlet_version):
                    with self.assertRaisesRegex(RuntimeError, "expected"):
                        apply_compatibility(
                            source_path, ryu_version, eventlet_version
                        )
                    self.assertEqual(
                        source_path.read_text(encoding="utf-8"), original
                    )

    def test_refuses_unrecognized_ryu_source_without_editing(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "wsgi.py"
            original = "different Ryu source\\n"
            source_path.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                apply_compatibility(
                    source_path, RYU_VERSION, EVENTLET_VERSION
                )
            self.assertEqual(source_path.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
