"""Tests for lossless OpenFlow error payload diagnostics."""

import unittest

from controller.openflow_errors import format_openflow_error


class OpenFlowErrorFormattingTests(unittest.TestCase):
    def test_error_includes_complete_request_payload(self):
        class Message:
            type = 2
            code = 10
            xid = 0x1234
            data = b"\x04\x0e\x00\x04"

        formatted = format_openflow_error(3, Message())
        self.assertIn("Switch 0000000000000003", formatted)
        self.assertIn("type=2 code=10 xid=4660", formatted)
        self.assertIn("data_hex=040e0004", formatted)

    def test_missing_error_payload_is_explicit(self):
        class Message:
            type = 1
            code = 0
            xid = 7

        formatted = format_openflow_error(1, Message())
        self.assertTrue(formatted.endswith("data_hex=unavailable"))


if __name__ == "__main__":
    unittest.main()
