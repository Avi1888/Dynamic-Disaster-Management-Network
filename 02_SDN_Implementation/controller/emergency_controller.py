"""Small OpenFlow 1.3 controller for the disaster-network demonstration."""

import json

from ryu.app.wsgi import ControllerBase, Response, WSGIApplication, route
from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub
from ryu.ofproto import ofproto_v1_3


class EmergencySDNController(app_manager.RyuApp):
    """Install static forwarding rules and an optional emergency rule.

    This demo relies on the Mininet topology's documented port assignment:
    port 1 = hospital, port 2 = rescue, and port 3 = public.
    """

    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    _CONTEXTS = {"wsgi": WSGIApplication}

    HOST_PORTS = {
        "10.0.0.1": 1,  # Hospital
        "10.0.0.2": 2,  # Rescue
        "10.0.0.3": 3,  # Public
    }
    NORMAL_PRIORITY = 100
    EMERGENCY_PRIORITY = 300
    EMERGENCY_COOKIE = 0xD15A57E
    EMERGENCY_UDP_PORT = 5001

    def __init__(self, *args, **kwargs):
        super(EmergencySDNController, self).__init__(*args, **kwargs)
        self.datapaths = {}
        self.emergency_enabled = False
        # A REST call must not report success until the switch has processed
        # the corresponding FlowMod (or its OpenFlow error has been reported).
        self._pending_flow_mods = {}
        self._pending_barriers = {}
        wsgi = kwargs["wsgi"]
        wsgi.register(EmergencyRestController, {"sdn_app": self})

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        """Remember the switch and install its forwarding policy."""
        datapath = ev.msg.datapath
        self.datapaths[datapath.id] = datapath
        self._install_base_rules(datapath)
        if self.emergency_enabled:
            self._install_emergency_rule(datapath)
        self.logger.info(
            "Switch %016x connected using OpenFlow 1.3; emergency mode is %s",
            datapath.id,
            "ON" if self.emergency_enabled else "OFF",
        )

    def _send_flow(
        self, datapath, priority, match, output_port, cookie=0, transaction=None
    ):
        """Send a flow entry that outputs matching packets to one port."""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        actions = [parser.OFPActionOutput(output_port)]
        instructions = [
            parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)
        ]
        flow_mod = parser.OFPFlowMod(
            datapath=datapath,
            cookie=cookie,
            priority=priority,
            match=match,
            instructions=instructions,
        )
        self._queue_flow_mod(datapath, flow_mod, transaction)

    def _queue_flow_mod(self, datapath, flow_mod, transaction=None):
        """Queue a FlowMod, optionally recording it for an acknowledged API call."""
        if transaction is not None:
            datapath.set_xid(flow_mod)
            self._pending_flow_mods[(datapath.id, flow_mod.xid)] = transaction
        datapath.send_msg(flow_mod)

    @set_ev_cls(ofp_event.EventOFPErrorMsg, MAIN_DISPATCHER)
    def flow_error_handler(self, ev):
        """Keep FlowMod rejection from being mistaken for a successful toggle."""
        msg = ev.msg
        key = (msg.datapath.id, msg.xid)
        transaction = self._pending_flow_mods.get(key)
        error = "OpenFlow error type=%s code=%s xid=%s" % (
            msg.type,
            msg.code,
            msg.xid,
        )
        if transaction is not None:
            transaction["errors"].append(error)
        self.logger.error("Switch %016x: %s", msg.datapath.id, error)

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def barrier_reply_handler(self, ev):
        """Wake the REST request after earlier FlowMods were processed."""
        msg = ev.msg
        transaction = self._pending_barriers.pop(
            (msg.datapath.id, msg.xid), None
        )
        if transaction is not None:
            transaction["barrier"].set()

    def _install_base_rules(self, datapath):
        """Forward known IP pairs and flood ARP so hosts can resolve peers."""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto

        # Static IPv4 forwarding keeps this example deterministic and small.
        for source_ip in self.HOST_PORTS:
            for destination_ip, output_port in self.HOST_PORTS.items():
                if source_ip == destination_ip:
                    continue
                match = parser.OFPMatch(
                    eth_type=0x0800,
                    ipv4_src=source_ip,
                    ipv4_dst=destination_ip,
                )
                self._send_flow(
                    datapath,
                    self.NORMAL_PRIORITY,
                    match,
                    output_port,
                )

        arp_match = parser.OFPMatch(eth_type=0x0806)
        arp_actions = [parser.OFPActionOutput(ofproto.OFPP_FLOOD)]
        datapath.send_msg(
            parser.OFPFlowMod(
                datapath=datapath,
                priority=10,
                match=arp_match,
                instructions=[
                    parser.OFPInstructionActions(
                        ofproto.OFPIT_APPLY_ACTIONS, arp_actions
                    )
                ],
            )
        )

    def _install_emergency_rule(self, datapath, transaction=None):
        """Prioritize rescue UDP/5001 traffic addressed to the hospital."""
        parser = datapath.ofproto_parser
        match = parser.OFPMatch(
            eth_type=0x0800,
            ip_proto=17,
            ipv4_src="10.0.0.2",
            ipv4_dst="10.0.0.1",
            udp_dst=self.EMERGENCY_UDP_PORT,
        )
        self._send_flow(
            datapath,
            self.EMERGENCY_PRIORITY,
            match,
            self.HOST_PORTS["10.0.0.1"],
            cookie=self.EMERGENCY_COOKIE,
            transaction=transaction,
        )

    def set_emergency_mode(self, enabled):
        """Apply ON/OFF and wait until each connected switch processes it."""
        datapaths = list(self.datapaths.values())
        if not datapaths:
            raise RuntimeError("No connected OpenFlow switch; mode was not changed.")

        transactions = []
        for datapath in datapaths:
            transaction = {"barrier": hub.Event(), "errors": []}
            transactions.append((datapath, transaction))
            if enabled:
                self._install_emergency_rule(datapath, transaction)
            else:
                parser = datapath.ofproto_parser
                ofproto = datapath.ofproto
                flow_mod = parser.OFPFlowMod(
                    datapath=datapath,
                    command=ofproto.OFPFC_DELETE,
                    cookie=self.EMERGENCY_COOKIE,
                    cookie_mask=0xFFFFFFFFFFFFFFFF,
                    table_id=ofproto.OFPTT_ALL,
                    out_port=ofproto.OFPP_ANY,
                    out_group=ofproto.OFPG_ANY,
                    match=parser.OFPMatch(),
                )
                self._queue_flow_mod(datapath, flow_mod, transaction)

            barrier = datapath.ofproto_parser.OFPBarrierRequest(datapath)
            datapath.set_xid(barrier)
            self._pending_barriers[(datapath.id, barrier.xid)] = transaction
            datapath.send_msg(barrier)

        failures = []
        for datapath, transaction in transactions:
            if not transaction["barrier"].wait(timeout=3):
                failures.append(
                    "switch %016x did not acknowledge the FlowMod in time"
                    % datapath.id
                )
                for key, pending in list(self._pending_barriers.items()):
                    if pending is transaction:
                        self._pending_barriers.pop(key, None)
            failures.extend(transaction["errors"])
            for key, pending in list(self._pending_flow_mods.items()):
                if pending is transaction:
                    self._pending_flow_mods.pop(key, None)

        if failures:
            raise RuntimeError("; ".join(failures))

        self.emergency_enabled = enabled
        self.logger.info("Emergency mode changed to %s", "ON" if enabled else "OFF")


class EmergencyRestController(ControllerBase):
    """Tiny local REST API used by the helper command-line script."""

    def __init__(self, req, link, data, **config):
        super(EmergencyRestController, self).__init__(req, link, data, **config)
        self.sdn_app = data["sdn_app"]

    @route("emergency", "/emergency/{mode}", methods=["POST"])
    def set_mode(self, req, **kwargs):
        mode = kwargs["mode"].lower()
        if mode not in ("on", "off"):
            return Response(status=400, body='Use "on" or "off".\n')
        enabled = mode == "on"
        try:
            self.sdn_app.set_emergency_mode(enabled)
        except RuntimeError as exc:
            return Response(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": str(exc)}) + "\n",
            )
        return Response(
            content_type="application/json",
            body='{"emergency_mode":"%s"}\n' % mode.upper(),
        )

    @route("emergency_status", "/emergency/status", methods=["GET"])
    def status(self, req, **kwargs):
        mode = "ON" if self.sdn_app.emergency_enabled else "OFF"
        return Response(
            content_type="application/json",
            body='{"emergency_mode":"%s"}\n' % mode,
        )
