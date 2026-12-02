"""Disable OVS STP because the controller manages loop-safe BUM forwarding."""


def disable_ovs_stp(bridge_names, runner):
    """Disable switch STP; BUM traffic is limited by the controller spanning forest.

    Known-unicast routing uses verified live links and is independent of the
    broadcast spanning forest.
    """
    configured = []
    for bridge_name in bridge_names:
        runner(
            ["ovs-vsctl", "set", "Bridge", str(bridge_name), "stp_enable=false"],
            check=True,
        )
        configured.append(str(bridge_name))
    return configured
