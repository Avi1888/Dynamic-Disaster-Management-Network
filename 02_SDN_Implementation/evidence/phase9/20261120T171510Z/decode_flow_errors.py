"""Decode the captured OpenFlow error request payloads using installed Ryu."""

from pathlib import Path
import re
import struct

from ryu.ofproto import ofproto_parser, ofproto_v1_3, ofproto_v1_3_parser


class Datapath:
    id = 0
    ofproto = ofproto_v1_3
    ofproto_parser = ofproto_v1_3_parser

    def set_xid(self, message):
        return None


log_path = Path(
    "../20261120T170637Z_ryu_restart/ryu.log"
)
pattern = re.compile(
    r"Switch ([0-9a-f]+): OpenFlow error type=(\d+) code=(\d+) xid=(\d+) data_hex=([0-9a-f]+)"
)
datapath = Datapath()
records = []
for line_number, line in enumerate(log_path.read_text(errors="replace").splitlines(), 1):
    match = pattern.search(line)
    if not match:
        continue
    dpid, error_type, error_code, error_xid, payload_hex = match.groups()
    payload = bytes.fromhex(payload_hex)
    if len(payload) < 8:
        records.append((line_number, dpid, "short payload", payload_hex))
        continue
    version, message_type, message_length, message_xid = struct.unpack_from("!BBHI", payload)
    request = ofproto_parser.msg(
        datapath, version, message_type, message_length, message_xid, payload
    )
    instructions = []
    for instruction in getattr(request, "instructions", ()):
        actions = getattr(instruction, "actions", ())
        instructions.append(
            "%s:%s" % (
                type(instruction).__name__,
                ",".join("%s(%s)" % (type(action).__name__, action) for action in actions),
            )
        )
    records.append((
        line_number,
        dpid,
        "error=%s/%s error_xid=%s request=%s request_xid=%s priority=%s match=%s instructions=%s"
        % (
            error_type, error_code, error_xid, type(request).__name__, message_xid,
            getattr(request, "priority", None), getattr(request, "match", None),
            instructions,
        ),
        payload_hex,
    ))

for line_number, dpid, description, payload_hex in records:
    print("line=%d switch=%s %s" % (line_number, dpid, description))
print("decoded_error_payloads=%d" % len(records))
