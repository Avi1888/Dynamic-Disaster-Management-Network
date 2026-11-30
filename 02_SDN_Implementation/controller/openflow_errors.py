"""Formatting helpers for actionable OpenFlow error diagnostics."""


def format_openflow_error(datapath_id, message):
    """Format an error with the switch-reported offending request bytes.

    OpenFlow ErrorMsg data commonly embeds the request that the switch rejected.
    Preserve the complete payload as hexadecimal so FlowMods can be decoded
    after the event without relying on transient controller state.
    """
    payload = getattr(message, "data", b"")
    if payload is None:
        payload = b""
    payload_hex = bytes(payload).hex() if payload else "unavailable"
    return (
        "Switch %016x: OpenFlow error type=%s code=%s xid=%s data_hex=%s"
        % (
            datapath_id,
            getattr(message, "type", "unknown"),
            getattr(message, "code", "unknown"),
            getattr(message, "xid", "unknown"),
            payload_hex,
        )
    )
