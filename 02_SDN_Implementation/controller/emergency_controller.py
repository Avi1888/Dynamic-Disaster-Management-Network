"""OpenFlow 1.3 learning bridge with emergency-path flow support."""
import eventlet.wsgi

if not hasattr(eventlet.wsgi, "ALREADY_HANDLED"):
    eventlet.wsgi.ALREADY_HANDLED = object()
import json
import math
import os
import time
from collections import defaultdict

from ryu.app.wsgi import ControllerBase, Response, WSGIApplication, route
from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import (
    CONFIG_DISPATCHER,
    DEAD_DISPATCHER,
    MAIN_DISPATCHER,
    set_ev_cls,
)
from ryu.lib import hub
from ryu.lib.packet import arp, ethernet, ether_types, ipv4, packet, tcp, udp
from ryu.ofproto import ofproto_v1_3
from ryu.topology import event
from ryu.topology.api import get_link, get_switch

from controller.routing import (
    FlowPathSelector,
    build_weighted_graph,
    dijkstra_shortest_path,
    ecmp_shortest_paths,
    path_to_port_rules,
    select_ecmp_route,
)
from controller.broadcast import (
    broadcast_output_ports,
    is_bum_traffic,
    spanning_forest_edges,
)
from controller.congestion import (
    candidate_path_utilization,
    congestion_change_is_significant,
    congestion_weighted_graph,
    fresh_edge_metrics,
    sample_is_fresh,
    utilization_from_counters,
)
from controller.fabric import (
    FABRIC_LINKS,
    FABRIC_PORTS_BY_DPID,
    HOST_PORTS_BY_DPID,
    canonical_link,
    usable_fabric_links,
)
from controller.hybrid import HybridRoutingPolicy, ROUTING_ALGORITHMS
from controller.qos import (
    DSCP_VALUES,
    QUEUE_IDS,
    build_forward_actions,
    classify_traffic,
    normal_match_fields,
)
from controller.failures import (
    LinkRegistry,
    affected_flow_keys,
    cookie_delete_filter,
    invalidate_link_measurements,
    unavailable_topology_ports,
)
from controller.openflow_errors import format_openflow_error


class EmergencySDNController(app_manager.RyuApp):
    """Learn host locations and forward over verified active fabric links.

    Normal forwarding uses per-switch MAC learning. Unknown and broadcast
    frames use the controller-managed spanning forest. The emergency flow is
    installed only along a discovered path between R1 and H1.
    """

    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    _CONTEXTS = {"wsgi": WSGIApplication}

    TABLE_MISS_PRIORITY = 0
    ARP_PRIORITY = 10
    NORMAL_PRIORITY = 100
    EMERGENCY_PRIORITY = 300
    RESCUE_PRIORITY = 200
    NORMAL_COOKIE = 0xD15A5701
    EMERGENCY_COOKIE = 0xD15A57E
    EMERGENCY_SOURCE_IP = "10.0.0.2"  # R1
    EMERGENCY_DESTINATION_IP = "10.0.0.1"  # H1
    EMERGENCY_UDP_PORT = 5001
    NORMAL_IDLE_TIMEOUT = 300
    DEFAULT_LINK_WEIGHT = 1.0
    # Override by sorted DPID pair, for example (2, 4): 2.5 for S2-S4.
    LINK_WEIGHTS = {}
    DEFAULT_ROUTING_ALGORITHM = "dijkstra"
    ROUTING_ALGORITHMS = ROUTING_ALGORITHMS
    PORT_STATS_INTERVAL = float(os.environ.get("SDN_STATS_INTERVAL", "5"))
    STATS_MAX_AGE = float(os.environ.get("SDN_STATS_MAX_AGE", "15"))
    CONGESTION_WEIGHT = float(os.environ.get("SDN_CONGESTION_WEIGHT", "10"))
    CONGESTION_THRESHOLD = float(os.environ.get("SDN_CONGESTION_THRESHOLD", "0.10"))
    HYBRID_CONGESTION_THRESHOLD = float(os.environ.get("SDN_HYBRID_CONGESTION_THRESHOLD", "0.70"))
    HYBRID_HYSTERESIS = float(os.environ.get("SDN_HYBRID_HYSTERESIS", "0.10"))
    DEFAULT_LINK_BANDWIDTH_BPS = float(os.environ.get("SDN_DEFAULT_LINK_BPS", "100000000"))
    # Sorted DPID pair -> configured bandwidth in bits/s. Topology supplies no
    # per-link rates; override entries here (or the default via environment).
    LINK_BANDWIDTH_BPS = {}

    def __init__(self, *args, **kwargs):
        super(EmergencySDNController, self).__init__(*args, **kwargs)
        self.datapaths = {}
        self.mac_to_port = defaultdict(dict)  # dpid -> MAC -> local port
        self.host_locations = {}  # MAC -> (dpid, port, most recent IP)
        self.ip_to_mac = {}
        self.link_registry = LinkRegistry()
        self.switch_links = self.link_registry.links  # directed active discovered links
        self.blocked_ports = defaultdict(set)  # dpid -> STP-blocked port numbers
        self.port_status_unavailable = defaultdict(set)
        self.port_status_known = defaultdict(set)
        self.topology_unavailable_ports = defaultdict(set)
        self.routing_algorithm = os.environ.get(
            "SDN_ROUTING_ALGORITHM", self.DEFAULT_ROUTING_ALGORITHM
        ).strip().lower()
        self.qos_enabled = os.environ.get("SDN_QOS_ENABLED", "1").strip().lower() not in (
            "0", "false", "no", "off"
        )
        if self.routing_algorithm not in self.ROUTING_ALGORITHMS:
            raise ValueError(
                "SDN_ROUTING_ALGORITHM must be one of: %s"
                % ", ".join(self.ROUTING_ALGORITHMS)
            )
        self.flow_path_selector = FlowPathSelector()
        self.port_stats = {}  # (dpid, port) -> latest absolute counters + time
        self.port_queues = {}  # (dpid, port) -> queue IDs confirmed by OVS
        self._queue_request_xids = {}
        self._queue_warning_once = set()
        self.port_bandwidth_bps = {}
        self._stats_baselines = {}
        self._congestion_signature = {}
        self.congestion_paths = {}
        self.normal_flow_records = {}  # flow key -> path and exact per-hop match records
        self.hybrid_policy = HybridRoutingPolicy(
            self.HYBRID_CONGESTION_THRESHOLD, self.HYBRID_HYSTERESIS
        )
        self.hybrid_last_decision = None
        self.emergency_enabled = False
        self._pending_flow_mods = {}
        self._pending_barriers = {}
        wsgi = kwargs["wsgi"]
        wsgi.register(EmergencyRestController, {"sdn_app": self})
        self.logger.info(
            "Routing algorithm selected: %s; OVS QoS actions %s",
            self.routing_algorithm.upper(), "enabled" if self.qos_enabled else "disabled",
        )
        self._stats_thread = hub.spawn(self._port_stats_loop)

    def _port_stats_loop(self):
        while True:
            try:
                for datapath in list(self.datapaths.values()):
                    self._request_port_statistics(datapath)
                    if self.qos_enabled:
                        self._request_queue_configuration(datapath)
                if self.routing_algorithm in ("congestion", "hybrid"):
                    self._maybe_invalidate_congestion_routes()
            except Exception:
                self.logger.exception("Statistics polling iteration failed; retrying")
            hub.sleep(max(0.25, self.PORT_STATS_INTERVAL))

    def _request_port_statistics(self, datapath):
        try:
            request = datapath.ofproto_parser.OFPPortStatsRequest(
                datapath, 0, datapath.ofproto.OFPP_ANY
            )
            datapath.send_msg(request)
        except Exception as exc:
            self.logger.warning("Could not request port stats from %016x: %s", datapath.id, exc)

    def _request_queue_configuration(self, datapath, force=False):
        """Query active OVS port queues so unsupported ports can use plain output."""
        # Avoid synchronous topology-service RPCs in the OpenFlow event path.
        ports = set(self.port_status_known.get(datapath.id, ()))
        ports.update((getattr(datapath, "ports", None) or {}).keys())
        for port_no in sorted(ports):
            if port_no >= datapath.ofproto.OFPP_MAX:
                continue
            key = (datapath.id, port_no)
            pending = self._queue_request_xids.get(key)
            if pending and not force and time.monotonic() - pending[1] < self.STATS_MAX_AGE:
                continue
            self._queue_request_xids.pop(key, None)
            request = datapath.ofproto_parser.OFPQueueGetConfigRequest(datapath, port_no)
            datapath.set_xid(request)
            self._queue_request_xids[key] = (request.xid, time.monotonic())
            datapath.send_msg(request)

    @set_ev_cls(ofp_event.EventOFPQueueGetConfigReply, MAIN_DISPATCHER)
    def queue_config_reply_handler(self, ev):
        msg = ev.msg
        key = (msg.datapath.id, msg.port)
        self._queue_request_xids.pop(key, None)
        queue_ids = {queue.queue_id for queue in msg.queues}
        previous = self.port_queues.get(key)
        self.port_queues[key] = queue_ids
        self.logger.debug(
            "OVS queue configuration switch=%016x port=%s queue_ids=%s",
            key[0], key[1], sorted(queue_ids),
        )
        if previous != queue_ids and self.host_locations:
            self._invalidate_normal_routes(failed_ports={key})
            if self.emergency_enabled:
                self._refresh_emergency_rules()

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply_handler(self, ev):
        """Record direct port counters and derive TX utilization from deltas."""
        now = time.monotonic()
        datapath = ev.msg.datapath
        updated = False
        for stat in ev.msg.body:
            port = stat.port_no
            if port >= datapath.ofproto.OFPP_MAX:
                continue
            key = (datapath.id, port)
            sample = {
                "tx_bytes": stat.tx_bytes, "rx_bytes": stat.rx_bytes,
                "tx_packets": stat.tx_packets, "rx_packets": stat.rx_packets,
                "tx_dropped": getattr(stat, "tx_dropped", None),
                "rx_dropped": getattr(stat, "rx_dropped", None),
                "tx_errors": getattr(stat, "tx_errors", None),
                "rx_errors": getattr(stat, "rx_errors", None), "time": now,
            }
            old = self._stats_baselines.get(key)
            bandwidth = self._bandwidth_for_port(datapath.id, port)
            utilization = None
            if old:
                utilization = utilization_from_counters(
                    old["counters"], sample, now - old["time"], bandwidth
                )
            self._stats_baselines[key] = {"counters": sample, "time": now}
            self.port_stats[key] = dict(sample, utilization=utilization)
            if utilization is not None and self.routing_algorithm in ("congestion", "hybrid"):
                updated = True
            self.logger.debug(
                "Port stats switch=%016x port=%s tx_bytes=%s rx_bytes=%s tx_packets=%s "
                "rx_packets=%s tx_dropped=%s rx_dropped=%s tx_errors=%s rx_errors=%s "
                "tx_utilization=%s bandwidth_bps=%s",
                datapath.id, port, sample["tx_bytes"], sample["rx_bytes"],
                sample["tx_packets"], sample["rx_packets"], sample["tx_dropped"],
                sample["rx_dropped"], sample["tx_errors"], sample["rx_errors"],
                "unavailable" if utilization is None else "%.4f" % utilization,
                bandwidth,
            )
        if updated:
            self._maybe_invalidate_congestion_routes()
        now = time.monotonic()
        active_egress_ports = {
            (src, src_port) for src, src_port, _dst, _dst_port in self.switch_links
        }
        usable = sum(
            1 for key in active_egress_ports
            if key in self.port_stats
            and self.port_stats[key].get("utilization") is not None
            and sample_is_fresh(self.port_stats[key].get("time"), now, self.STATS_MAX_AGE)
        )
        self.logger.debug(
            "Port utilization readiness usable=%d/%d active_inter_switch_egress_ports",
            usable, len(active_egress_ports),
        )

    def _bandwidth_for_port(self, dpid, port):
        for src, src_port, dst, dst_port in self.switch_links:
            if (src, src_port) == (dpid, port) or (dst, dst_port) == (dpid, port):
                pair = tuple(sorted((src, dst)))
                return self.LINK_BANDWIDTH_BPS.get(pair, self.DEFAULT_LINK_BANDWIDTH_BPS)
        return self.DEFAULT_LINK_BANDWIDTH_BPS

    def _maybe_invalidate_congestion_routes(self):
        now = time.monotonic()
        active_egress_ports = {
            endpoint
            for src, src_port, dst, dst_port in self._usable_fabric_links()
            for endpoint in ((src, src_port), (dst, dst_port))
        }
        signature = {}
        for key in active_egress_ports:
            sample = self.port_stats.get(key)
            if sample is None:
                continue
            utilization = sample.get("utilization")
            if (
                isinstance(utilization, (int, float))
                and math.isfinite(utilization)
                and utilization >= 0
                and sample_is_fresh(sample.get("time"), now, self.STATS_MAX_AGE)
            ):
                signature[key] = utilization
        changed = congestion_change_is_significant(
            self._congestion_signature, signature, self.CONGESTION_THRESHOLD
        )
        if changed:
            self._congestion_signature = signature
            # Keep established paths installed: flushing a busy fabric creates a
            # Packet-In storm and can starve LLDP/port-stat replies. New flows use
            # current metrics; actual topology failures still invalidate affected
            # installed paths immediately. Clear only the decision cache.
            self.congestion_paths.clear()
            self.logger.debug("Congestion signature changed; refreshed new-flow route decisions")

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        """Register the switch, clear only legacy/app-owned rules, and set punts."""
        datapath = ev.msg.datapath
        self.datapaths[datapath.id] = datapath
        self.mac_to_port.setdefault(datapath.id, {})
        for port in (getattr(datapath, "ports", None) or {}).values():
            self._record_port_availability(datapath.id, port, datapath.ofproto)
        self._refresh_effective_blocked_ports(datapath.id)
        for key in [key for key in self.port_queues if key[0] == datapath.id]:
            self.port_queues.pop(key, None)
        for key in [key for key in self._queue_request_xids if key[0] == datapath.id]:
            self._queue_request_xids.pop(key, None)
        for key in [key for key in self._stats_baselines if key[0] == datapath.id]:
            self._stats_baselines.pop(key, None)
            self.port_stats.pop(key, None)
            self._congestion_signature.pop(key, None)
        self._queue_warning_once = {
            key for key in self._queue_warning_once if key[0] != datapath.id
        }
        self._remove_legacy_rules(datapath)
        self._delete_cookie(datapath, self.NORMAL_COOKIE)
        self._delete_cookie(datapath, self.EMERGENCY_COOKIE)
        self._install_controller_rules(datapath)
        self._flush_normal_flows()
        self.logger.info(
            "Switch %016x connected using OpenFlow 1.3; emergency mode is %s",
            datapath.id,
            "ON" if self.emergency_enabled else "OFF",
        )
        if self.emergency_enabled:
            self._refresh_emergency_rules()
        if self.qos_enabled:
            self._request_queue_configuration(datapath)

    def _remove_legacy_rules(self, datapath):
        """Remove the prior controller's exact cookie-zero rules only."""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        old_ips = ("10.0.0.1", "10.0.0.2", "10.0.0.3")
        for source_ip in old_ips:
            for destination_ip in old_ips:
                if source_ip == destination_ip:
                    continue
                flow_mod = parser.OFPFlowMod(
                    datapath=datapath,
                    command=ofproto.OFPFC_DELETE,
                    cookie=0,
                    cookie_mask=0xFFFFFFFFFFFFFFFF,
                    table_id=0,
                    out_port=ofproto.OFPP_ANY,
                    out_group=ofproto.OFPG_ANY,
                    priority=self.NORMAL_PRIORITY,
                    match=parser.OFPMatch(
                        eth_type=ether_types.ETH_TYPE_IP,
                        ipv4_src=source_ip,
                        ipv4_dst=destination_ip,
                    ),
                )
                datapath.send_msg(flow_mod)

    def _delete_cookie(self, datapath, cookie):
        """Delete only flows owned by this controller cookie."""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        cookie, cookie_mask = cookie_delete_filter(cookie)
        flow_mod = parser.OFPFlowMod(
            datapath=datapath,
            command=ofproto.OFPFC_DELETE,
            cookie=cookie,
            cookie_mask=cookie_mask,
            table_id=ofproto.OFPTT_ALL,
            out_port=ofproto.OFPP_ANY,
            out_group=ofproto.OFPG_ANY,
            match=parser.OFPMatch(),
        )
        datapath.send_msg(flow_mod)

    def _install_controller_rules(self, datapath):
        """Punt ARP and unmatched packets so MAC learning can handle them."""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        controller_action = parser.OFPActionOutput(
            ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER
        )
        for priority, match in (
            (self.ARP_PRIORITY, parser.OFPMatch(eth_type=ether_types.ETH_TYPE_ARP)),
            (self.TABLE_MISS_PRIORITY, parser.OFPMatch()),
        ):
            flow_mod = parser.OFPFlowMod(
                datapath=datapath,
                priority=priority,
                match=match,
                instructions=[
                    parser.OFPInstructionActions(
                        ofproto.OFPIT_APPLY_ACTIONS, [controller_action]
                    )
                ],
            )
            datapath.send_msg(flow_mod)

    def _add_flow(
        self,
        datapath,
        priority,
        match,
        output_port,
        cookie,
        transaction=None,
        idle_timeout=0,
        queue_id=None,
        dscp=None,
    ):
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        flow_mod = parser.OFPFlowMod(
            datapath=datapath,
            cookie=cookie,
            priority=priority,
            match=match,
            instructions=[
                parser.OFPInstructionActions(
                    ofproto.OFPIT_APPLY_ACTIONS,
                    self._forward_actions(datapath, output_port, queue_id, dscp),
                )
            ],
            idle_timeout=idle_timeout,
            flags=(
                ofproto.OFPFF_SEND_FLOW_REM
                if cookie == self.NORMAL_COOKIE and idle_timeout > 0
                else 0
            ),
        )
        self._queue_flow_mod(datapath, flow_mod, transaction)

    def _forward_actions(self, datapath, output_port, queue_id, dscp):
        parser = datapath.ofproto_parser
        confirmed_queues = self.port_queues.get((datapath.id, output_port))
        if self.qos_enabled and queue_id is not None and (
            confirmed_queues is None or queue_id not in confirmed_queues
        ):
            warning_key = (datapath.id, output_port, queue_id)
            if warning_key not in self._queue_warning_once:
                self._queue_warning_once.add(warning_key)
                self.logger.warning(
                    "OVS queue %s is not confirmed on switch %016x port %s; "
                    "forwarding without set-queue",
                    queue_id, datapath.id, output_port,
                )
            queue_id = None
        return build_forward_actions(
            parser,
            output_port,
            queue_id,
            dscp,
            mark_dscp=self.qos_enabled,
            queue_enabled=self.qos_enabled,
        )

    def _queue_flow_mod(self, datapath, flow_mod, transaction=None):
        if transaction is not None:
            datapath.set_xid(flow_mod)
            self._pending_flow_mods[(datapath.id, flow_mod.xid)] = transaction
        datapath.send_msg(flow_mod)

    @set_ev_cls(ofp_event.EventOFPErrorMsg, MAIN_DISPATCHER)
    def flow_error_handler(self, ev):
        msg = ev.msg
        for key, pending in list(self._queue_request_xids.items()):
            if key[0] == msg.datapath.id and pending[0] == msg.xid:
                self._queue_request_xids.pop(key, None)
                previous = self.port_queues.get(key)
                self.port_queues[key] = set()
                self.logger.warning(
                    "Switch %016x port %s rejected queue configuration query; "
                    "using best-effort output",
                    key[0], key[1],
                )
                if previous is not None and self.host_locations:
                    self._invalidate_normal_routes(failed_ports={key})
                    if self.emergency_enabled:
                        self._refresh_emergency_rules()
        transaction = self._pending_flow_mods.get((msg.datapath.id, msg.xid))
        error = "OpenFlow error type=%s code=%s xid=%s" % (
            msg.type,
            msg.code,
            msg.xid,
        )
        if transaction is not None:
            transaction["errors"].append(error)
        self.logger.error("%s", format_openflow_error(msg.datapath.id, msg))

    @staticmethod
    def _flow_match_fields(match):
        """Return normalized OpenFlow match fields for event correlation."""
        if isinstance(match, dict):
            return match
        items = getattr(match, "items", None)
        if items is None:
            return None
        try:
            return dict(items())
        except (TypeError, ValueError):
            return None

    @set_ev_cls(ofp_event.EventOFPFlowRemoved, MAIN_DISPATCHER)
    def flow_removed_handler(self, ev):
        """Retire one learned flow and its path state after switch removal.

        Correlation uses the exact normal-flow cookie, table, priority,
        datapath, and match. Emergency-cookie and untracked rules are ignored.
        """
        msg = ev.msg
        if getattr(msg, "cookie", None) != self.NORMAL_COOKIE:
            return
        if getattr(msg, "table_id", 0) != 0:
            return
        removed_fields = self._flow_match_fields(getattr(msg, "match", None))
        if removed_fields is None:
            self.logger.debug("Ignoring normal FlowRemoved with an unreadable match")
            return

        datapath_id = getattr(getattr(msg, "datapath", None), "id", None)
        priority = getattr(msg, "priority", None)
        matched_key = None
        matched_record = None
        matched_rule = None
        for flow_key, record in list(self.normal_flow_records.items()):
            for rule in record.get("rules", ()):
                rule_dpid, _in_port, _out_port, rule_match, rule_priority = rule
                if (
                    rule_dpid == datapath_id
                    and rule_priority == priority
                    and self._flow_match_fields(rule_match) == removed_fields
                ):
                    matched_key = flow_key
                    matched_record = record
                    matched_rule = rule
                    break
            if matched_key is not None:
                break

        if matched_key is None:
            self.logger.debug(
                "Ignoring unknown or duplicate normal FlowRemoved cookie=%s switch=%s priority=%s",
                msg.cookie, datapath_id, priority,
            )
            return

        # Pop before sending deletes so resulting FlowRemoved notifications are
        # duplicates and safely find no controller-side record.
        self.normal_flow_records.pop(matched_key, None)
        self.flow_path_selector.forget(matched_key)
        self.congestion_paths.pop(matched_key, None)

        # A path is installed on every switch. Remove its remaining exact rules
        # to prevent a new route from colliding with stale downstream entries.
        for rule in matched_record.get("rules", ()):
            if rule is matched_rule:
                continue
            rule_dpid, _in_port, _out_port, rule_match, rule_priority = rule
            datapath = self.datapaths.get(rule_dpid)
            if datapath is None:
                continue
            parser, ofproto = datapath.ofproto_parser, datapath.ofproto
            delete = parser.OFPFlowMod(
                datapath=datapath,
                cookie=self.NORMAL_COOKIE,
                cookie_mask=0xFFFFFFFFFFFFFFFF,
                table_id=0,
                command=ofproto.OFPFC_DELETE_STRICT,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                priority=rule_priority,
                match=rule_match,
            )
            try:
                datapath.send_msg(delete)
            except Exception as exc:
                self.logger.warning(
                    "Could not remove stale normal flow rule on %016x after expiry: %s",
                    rule_dpid, exc,
                )

        self.logger.debug(
            "Retired expired normal flow key=%s path=%s reason=%s",
            matched_key,
            matched_record.get("path"),
            getattr(msg, "reason", "unknown"),
        )

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def barrier_reply_handler(self, ev):
        msg = ev.msg
        transaction = self._pending_barriers.pop(
            (msg.datapath.id, msg.xid), None
        )
        if transaction is not None:
            transaction["barrier"].set()

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def datapath_state_change_handler(self, ev):
        datapath = ev.datapath
        datapath_id = getattr(datapath, "id", None)
        if datapath_id is None:
            self.logger.warning(
                "Ignoring datapath state change without an ID (state=%s)",
                ev.state,
            )
            return
        if ev.state == MAIN_DISPATCHER:
            for port in (getattr(datapath, "ports", None) or {}).values():
                self._record_port_availability(datapath.id, port, datapath.ofproto)
            self._refresh_effective_blocked_ports(datapath.id)
        elif ev.state == DEAD_DISPATCHER:
            removed_links = self.link_registry.remove_switch(datapath_id)
            self.datapaths.pop(datapath_id, None)
            self.mac_to_port.pop(datapath_id, None)
            self.blocked_ports.pop(datapath_id, None)
            self.port_status_unavailable.pop(datapath_id, None)
            self.port_status_known.pop(datapath_id, None)
            self.topology_unavailable_ports.pop(datapath_id, None)
            for key in [key for key in self.port_queues if key[0] == datapath_id]:
                self.port_queues.pop(key, None)
            for key in [key for key in self._queue_request_xids if key[0] == datapath_id]:
                self._queue_request_xids.pop(key, None)
            for key in [key for key in self._stats_baselines if key[0] == datapath_id]:
                self._stats_baselines.pop(key, None)
                self.port_stats.pop(key, None)
                self._congestion_signature.pop(key, None)
            self._queue_warning_once = {
                key for key in self._queue_warning_once if key[0] != datapath.id
            }
            stale_hosts = [
                mac
                for mac, location in self.host_locations.items()
                if location[0] == datapath_id
            ]
            for mac in stale_hosts:
                self._forget_host(mac)
            self.logger.warning(
                "Switch %016x disconnected; removed %d directed link records and learned host locations",
                datapath_id,
                len(removed_links),
            )
            self._topology_changed(
                "switch disconnect", failed_links=removed_links,
                failed_switches={datapath_id},
            )

    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def port_status_handler(self, ev):
        """Apply port liveness immediately and invalidate routes using that port."""
        msg = ev.msg
        datapath = msg.datapath
        ofproto = datapath.ofproto
        desc = msg.desc
        port_no = desc.port_no
        if port_no >= ofproto.OFPP_MAX:
            return
        port_key = (datapath.id, port_no)
        port_unavailable = self._record_port_availability(
            datapath.id, desc, ofproto
        )

        removed_links = set()
        if msg.reason == ofproto.OFPPR_DELETE:
            self.port_status_known[datapath.id].discard(port_no)
            self.port_status_unavailable[datapath.id].discard(port_no)
            self.topology_unavailable_ports[datapath.id].discard(port_no)
            self.port_queues.pop((datapath.id, port_no), None)
            removed_links = self.link_registry.remove_port(datapath.id, port_no)
            table = self.mac_to_port.get(datapath.id, {})
            for mac, learned_port in list(table.items()):
                if learned_port == port_no:
                    table.pop(mac, None)
            for mac, location in list(self.host_locations.items()):
                if location[:2] == (datapath.id, port_no):
                    self._forget_host(mac)
        # LinkAdd/LinkDelete events carry discovery; never wait synchronously
        # for the topology service from an OpenFlow event handler.
        self._refresh_effective_blocked_ports(datapath.id)
        self._topology_changed(
            "port unavailable" if port_unavailable else "port restored/changed",
            failed_links=removed_links,
            changed_ports={port_key},
            rebuild_routes=not port_unavailable,
        )
        self.logger.info(
            "Switch %016x port %s changed (reason=%s, state=%s)",
            datapath.id,
            port_no,
            msg.reason,
            desc.state,
        )

    @set_ev_cls(event.EventLinkAdd)
    def link_add_handler(self, ev):
        link = ev.link
        record = (link.src.dpid, link.src.port_no, link.dst.dpid, link.dst.port_no)
        added = self.link_registry.add(record, confirmed_event=True)
        self.port_status_known[record[0]].add(record[1])
        self.port_status_known[record[2]].add(record[3])
        if added:
            self.logger.info("Confirmed switch link restored/added: %s", record)
            self._topology_changed("link add/restoration", added_links=added)

    @set_ev_cls(event.EventLinkDelete)
    def link_delete_handler(self, ev):
        link = ev.link
        record = (link.src.dpid, link.src.port_no, link.dst.dpid, link.dst.port_no)
        removed = self.link_registry.remove(record, tombstone=True)
        self.logger.warning("Confirmed link discovery loss; excluded link immediately: %s", record)
        self._topology_changed("link delete/failure", failed_links=removed)

    def _read_observed_links(self):
        try:
            links = get_link(self, None)
        except Exception as exc:  # topology service may not be ready at startup
            self.logger.debug("Could not query topology links yet: %s", exc)
            return None
        observed = set()
        for link in links:
            observed.add((link.src.dpid, link.src.port_no, link.dst.dpid, link.dst.port_no))
        return observed

    def _refresh_switch_links(self, confirmed_port=None):
        """Add confirmed links; an empty/partial discovery snapshot never erases state."""
        observed = self._read_observed_links()
        if observed is None:
            return set()
        if confirmed_port is not None:
            added = self.link_registry.restore_port(*confirmed_port, observed)
        else:
            added = set()
        added.update(self.link_registry.reconcile(observed, set(self.datapaths)))
        return added

    def _refresh_effective_blocked_ports(self, dpid):
        self.blocked_ports[dpid] = (
            set(self.topology_unavailable_ports.get(dpid, ()))
            | set(self.port_status_unavailable.get(dpid, ()))
        )

    def _record_port_availability(self, dpid, port, ofproto):
        port_no = port.port_no
        if port_no >= ofproto.OFPP_MAX:
            return False
        self.port_status_known[dpid].add(port_no)
        config_mask = self._unavailable_port_config_mask(ofproto)
        state = getattr(port, "state", getattr(port, "_state", 0))
        config = getattr(port, "config", getattr(port, "_config", 0))
        unavailable = bool(
            state & (ofproto.OFPPS_BLOCKED | ofproto.OFPPS_LINK_DOWN)
            or config & config_mask
        )
        if unavailable:
            self.port_status_unavailable[dpid].add(port_no)
        else:
            self.port_status_unavailable[dpid].discard(port_no)
        return unavailable

    def _topology_changed(
        self, reason, failed_links=(), added_links=(), changed_ports=(), failed_switches=(),
        rebuild_routes=False,
    ):
        """Invalidate affected application flows and refresh measurements/QoS."""
        failed_ports = set(changed_ports)
        topology_ports = set(failed_ports)
        failed_edges = set()
        for src, src_port, dst, dst_port in failed_links:
            failed_edges.add((src, dst))
            failed_ports.add((src, src_port))
            failed_ports.add((dst, dst_port))
        topology_ports.update(failed_ports)
        for src, src_port, dst, dst_port in added_links:
            topology_ports.add((src, src_port))
            topology_ports.add((dst, dst_port))
        invalidate_link_measurements(
            self.port_stats,
            self._stats_baselines,
            self._congestion_signature,
            topology_ports,
        )

        if added_links or rebuild_routes:
            invalidated = len(self.normal_flow_records)
            self._flush_normal_flows()
        else:
            invalidated = self._invalidate_normal_routes(
                failed_edges=failed_edges,
                failed_ports=failed_ports,
                failed_switches=set(failed_switches),
            )
        active_directed_links = 2 * len(self._usable_fabric_links())
        self.logger.info(
            "Topology change reason=%s failed_links=%d restored_or_added_links=%d "
            "changed_ports=%d invalidated_flows=%d active_directed_links=%d",
            reason, len(failed_edges), len(added_links), len(failed_ports),
            invalidated, active_directed_links,
        )

        affected_dpids = {dpid for dpid, _ in topology_ports}
        affected_dpids.update(dpid for link in added_links for dpid in (link[0], link[2]))
        for dpid in affected_dpids:
            datapath = self.datapaths.get(dpid)
            if datapath is not None:
                self._request_port_statistics(datapath)
                if self.qos_enabled:
                    self._request_queue_configuration(datapath, force=True)
        if self.emergency_enabled:
            self._refresh_emergency_rules()

    def _invalidate_normal_routes(self, failed_edges=(), failed_ports=(), failed_switches=()):
        """Delete only learned flow paths that intersect failed topology state."""
        failed_edges = set(failed_edges)
        failed_ports = set(failed_ports)
        failed_switches = set(failed_switches)
        affected_keys = affected_flow_keys(
            self.normal_flow_records, failed_edges, failed_ports, failed_switches
        )

        for flow_key in affected_keys:
            record = self.normal_flow_records.pop(flow_key)
            self.flow_path_selector.forget(flow_key)
            self.congestion_paths.pop(flow_key, None)
            for dpid, in_port, out_port, match, priority in record["rules"]:
                datapath = self.datapaths.get(dpid)
                if datapath is None:
                    continue
                parser, ofproto = datapath.ofproto_parser, datapath.ofproto
                delete = parser.OFPFlowMod(
                    datapath=datapath,
                    command=ofproto.OFPFC_DELETE_STRICT,
                    cookie=self.NORMAL_COOKIE,
                    cookie_mask=0xFFFFFFFFFFFFFFFF,
                    table_id=0,
                    out_port=ofproto.OFPP_ANY,
                    out_group=ofproto.OFPG_ANY,
                    priority=priority,
                    match=match,
                )
                datapath.send_msg(delete)

        # Remove any normal-cookie rule that outputs directly to a changed
        # port, including legacy/local fallback rules not present in the cache.
        for dpid, port in failed_ports:
            datapath = self.datapaths.get(dpid)
            if datapath is None:
                continue
            parser, ofproto = datapath.ofproto_parser, datapath.ofproto
            datapath.send_msg(parser.OFPFlowMod(
                datapath=datapath,
                command=ofproto.OFPFC_DELETE,
                cookie=self.NORMAL_COOKIE,
                cookie_mask=0xFFFFFFFFFFFFFFFF,
                table_id=0,
                out_port=port,
                out_group=ofproto.OFPG_ANY,
                match=parser.OFPMatch(),
            ))
        return len(affected_keys)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        msg = ev.msg
        datapath = msg.datapath
        dpid = datapath.id
        in_port = msg.match.get("in_port")
        if in_port is None or msg.msg_len < 14:
            return
        if in_port in self.blocked_ports.get(dpid, ()):
            self.logger.debug(
                "Ignoring packet received on unavailable port %016x:%s",
                dpid, in_port,
            )
            return
        self.port_status_known[dpid].add(in_port)

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)
        if eth is None or eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return
        if eth.src == "00:00:00:00:00:00":
            return

        source_ip = self._source_ip(pkt)
        self._learn_host(dpid, in_port, eth.src, source_ip)
        traffic_class = self._classify_packet(pkt)
        ipv4_packet = pkt.get_protocol(ipv4.ipv4)
        if ipv4_packet is not None:
            self.logger.debug(
                "Traffic classified src=%s dst=%s class=%s queue=%d dscp=%d reason=%s",
                ipv4_packet.src, ipv4_packet.dst, traffic_class.name,
                traffic_class.queue_id, traffic_class.dscp, traffic_class.reason,
            )

        ofproto = datapath.ofproto
        if is_bum_traffic(eth.dst, eth.dst in self.host_locations):
            self._send_managed_broadcast(msg, in_port)
            return

        flow_key = self._flow_key(eth, pkt)
        record = self.normal_flow_records.get(flow_key)
        # A burst of queued table misses for the same flow need not reinstall
        # the entire path. Switches receive the first FlowMods in this window.
        if record and time.monotonic() - record.get("installed_at", -100) < .25:
            return
        source = self.host_locations.get(eth.src)
        if ipv4_packet is not None and source is not None and source[:2] != (dpid, in_port):
            # A transit miss is not a new end-to-end route. Reinstall only a
            # matching cached path; never overwrite its origin with a suffix.
            if not record:
                return
            cached_rules = [tuple(item[:3]) for item in record["rules"]]
            if not self._normal_path_is_available(cached_rules):
                return
            local = next((item for item in cached_rules if item[:2] == (dpid, in_port)), None)
            if local is None:
                return
            self._install_normal_path(eth.src, eth.dst, cached_rules, eth, pkt, traffic_class, flow_key)
            return
        # An ingress miss after idle expiry gets a fresh decision, not a stale cache.
        self.congestion_paths.pop(flow_key, None)
        route_result = self._route_from_switch(dpid, in_port, eth.dst, flow_key)
        if route_result is None:
            # A known unicast with no usable route must not be flooded.
            return

        rules, path, cost, path_count = route_result
        if rules[0][2] == in_port or not self._install_normal_path(
            eth.src, eth.dst, rules, eth, pkt, traffic_class, flow_key
        ):
            return
        out_port = rules[0][2]
        self.logger.debug(
            "%s selected route for %s -> %s: %s cost=%.3f equal_cost_paths=%d",
            self.routing_algorithm.upper(),
            eth.src,
            eth.dst,
            " -> ".join("%016x" % switch_id for switch_id in path),
            cost,
            path_count,
        )
        if ipv4_packet is not None:
            actions = self._forward_actions(
                datapath, out_port, traffic_class.queue_id, traffic_class.dscp
            )
        else:
            actions = [datapath.ofproto_parser.OFPActionOutput(out_port)]
        buffer_id = msg.buffer_id
        data = None if buffer_id != ofproto.OFP_NO_BUFFER else msg.data
        datapath.send_msg(datapath.ofproto_parser.OFPPacketOut(
            datapath=datapath,
            buffer_id=buffer_id,
            in_port=in_port,
            actions=actions,
            data=data,
        ))

    def _send_managed_broadcast(self, msg, in_port):
        """Forward BUM traffic only over a verified spanning forest."""
        datapath = msg.datapath
        graph, link_ports = self._weighted_network()
        tree_edges = spanning_forest_edges(graph)
        host_ports = self._usable_host_ports(datapath.id)
        output_ports = broadcast_output_ports(
            datapath.id, in_port, tree_edges, link_ports, host_ports
        )
        if not output_ports:
            self.logger.debug(
                "No verified broadcast egress ports on switch %016x ingress=%s",
                datapath.id, in_port,
            )
            return
        ofproto = datapath.ofproto
        buffer_id = msg.buffer_id
        data = None if buffer_id != ofproto.OFP_NO_BUFFER else msg.data
        actions = [
            datapath.ofproto_parser.OFPActionOutput(port)
            for port in output_ports
        ]
        datapath.send_msg(datapath.ofproto_parser.OFPPacketOut(
            datapath=datapath,
            buffer_id=buffer_id,
            in_port=in_port,
            actions=actions,
            data=data,
        ))

    @staticmethod
    def _source_ip(pkt):
        arp_pkt = pkt.get_protocol(arp.arp)
        if arp_pkt is not None:
            return arp_pkt.src_ip
        ipv4_pkt = pkt.get_protocol(ipv4.ipv4)
        if ipv4_pkt is not None:
            return ipv4_pkt.src
        return None

    @staticmethod
    def _classify_packet(pkt):
        ipv4_packet = pkt.get_protocol(ipv4.ipv4)
        if ipv4_packet is None:
            return classify_traffic()
        udp_packet = pkt.get_protocol(udp.udp)
        tcp_packet = pkt.get_protocol(tcp.tcp)
        transport = udp_packet or tcp_packet
        return classify_traffic(
            ipv4_packet.src,
            ipv4_packet.dst,
            ipv4_packet.proto,
            transport.src_port if transport else None,
            transport.dst_port if transport else None,
        )

    def _learn_host(self, dpid, port, mac, ip_address=None):
        old_location = self.host_locations.get(mac)
        if port in FABRIC_PORTS_BY_DPID.get(dpid, ()):
            return
        if port not in HOST_PORTS_BY_DPID.get(dpid, ()):
            self.logger.warning(
                "Ignoring host learning on unconfigured access port %016x:%s",
                dpid, port,
            )
            return
        self.mac_to_port[dpid][mac] = port

        location = (dpid, port, ip_address or (old_location[2] if old_location else None))
        moved = old_location is not None and old_location[:2] != location[:2]
        changed = old_location != location
        if moved:
            self.logger.warning(
                "Host %s moved from %016x:%s to %016x:%s",
                mac,
                old_location[0],
                old_location[1],
                dpid,
                port,
            )
            for table in self.mac_to_port.values():
                table.pop(mac, None)
            self._flush_normal_flows()

        self.mac_to_port[dpid][mac] = port
        self.host_locations[mac] = location
        if ip_address:
            previous_mac = self.ip_to_mac.get(ip_address)
            if previous_mac and previous_mac != mac:
                self.logger.warning(
                    "IP %s changed owner from %s to %s", ip_address, previous_mac, mac
                )
            self.ip_to_mac[ip_address] = mac
        if old_location is None or moved:
            self.logger.info(
                "Discovered host MAC=%s IP=%s at switch=%016x port=%s (%d total)",
                mac,
                ip_address or "unknown",
                dpid,
                port,
                len(self.host_locations),
            )
        if changed and self.emergency_enabled:
            self._refresh_emergency_rules()

    def _forget_host(self, mac):
        location = self.host_locations.pop(mac, None)
        for table in self.mac_to_port.values():
            table.pop(mac, None)
        for ip_address, owner in list(self.ip_to_mac.items()):
            if owner == mac:
                self.ip_to_mac.pop(ip_address, None)
        if location is not None:
            self.logger.info("Forgot host %s at switch %016x port %s", mac, *location[:2])

    def _flush_normal_flows(self):
        self.flow_path_selector.clear()
        self.congestion_paths.clear()
        self.normal_flow_records.clear()
        for datapath in list(self.datapaths.values()):
            self._delete_cookie(datapath, self.NORMAL_COOKIE)

    def _weighted_network(self):
        """Build a graph only from configured, discovered, live fabric links."""
        # Use asynchronous link and port observations, not synchronous Ryu
        # request/reply calls per packet (which can deadlock under event load).
        known_ports = {
            (dpid, port)
            for dpid, ports in self.port_status_known.items()
            for port in ports
        }
        unavailable_ports = {
            (dpid, port)
            for dpid, ports in self.blocked_ports.items()
            for port in ports
        }
        discovered_links = {
            canonical_link(src, src_port, dst, dst_port)
            for src, src_port, dst, dst_port in self.switch_links
        }
        excluded_links = []
        for src_dpid, src_port, dst_dpid, dst_port in FABRIC_LINKS:
            reasons = []
            if src_dpid not in self.datapaths:
                reasons.append({"condition": "datapath_not_connected", "switch": src_dpid})
            if dst_dpid not in self.datapaths:
                reasons.append({"condition": "datapath_not_connected", "switch": dst_dpid})
            if canonical_link(src_dpid, src_port, dst_dpid, dst_port) not in discovered_links:
                reasons.append({"condition": "link_not_discovered"})
            for dpid, port in ((src_dpid, src_port), (dst_dpid, dst_port)):
                if (dpid, port) not in known_ports:
                    reasons.append({
                        "condition": "port_not_known",
                        "switch": dpid,
                        "port": port,
                    })
                if (dpid, port) in unavailable_ports:
                    reasons.append({
                        "condition": "port_in_blocked_ports",
                        "switch": dpid,
                        "port": port,
                    })
            if reasons:
                excluded_links.append({
                    "link": [src_dpid, src_port, dst_dpid, dst_port],
                    "reasons": reasons,
                })

        excluded_key = repr(excluded_links)
        if excluded_links and excluded_key != getattr(self, "_last_excluded_links", None):
            self.logger.warning(
                "ROUTING_DIAGNOSTIC %s",
                json.dumps({
                    "event": "fabric_links_excluded",
                    "excluded_links": excluded_links,
                    "runtime_state": self._routing_diagnostic_state(),
                }, sort_keys=True),
            )

        self._last_excluded_links = excluded_key
        usable_links = self._usable_fabric_links()
        links = []
        for src_dpid, src_port, dst_dpid, dst_port in usable_links:
            edge_key = tuple(sorted((src_dpid, dst_dpid)))
            weight = self.LINK_WEIGHTS.get(edge_key, self.DEFAULT_LINK_WEIGHT)
            links.append((src_dpid, src_port, dst_dpid, dst_port, weight))
        return build_weighted_graph(self.datapaths, links, unavailable_ports)

    def _routing_diagnostic_state(self):
        return {
            "connected_datapaths": sorted(self.datapaths),
            "discovered_switch_links": [
                list(link) for link in sorted(self.switch_links)
            ],
            "port_status_known": {
                str(dpid): sorted(ports)
                for dpid, ports in sorted(self.port_status_known.items())
            },
            "blocked_ports": {
                str(dpid): sorted(ports)
                for dpid, ports in sorted(self.blocked_ports.items())
            },
        }

    def _log_normal_path_rejection(
        self, condition, rules, graph=None, link_ports=None, **details
    ):
        expected_mappings = []
        actual_mappings = []
        for left, right in zip(rules, rules[1:]):
            expected = [left[2], right[1]]
            actual = (
                link_ports.get((left[0], right[0]))
                if link_ports is not None
                else None
            )
            expected_mappings.append({
                "switches": [left[0], right[0]],
                "ports": expected,
            })
            actual_mappings.append({
                "switches": [left[0], right[0]],
                "ports": list(actual) if actual is not None else None,
                "edge_present": (
                    right[0] in graph.get(left[0], {})
                    if graph is not None
                    else None
                ),
            })

        self.logger.warning(
            "ROUTING_DIAGNOSTIC %s",
            json.dumps({
                "event": "normal_path_rejected",
                "validation_condition": condition,
                "details": details,
                "route_rules": [list(rule) for rule in rules],
                "expected_link_port_mappings": expected_mappings,
                "actual_link_port_mappings": actual_mappings,
                "runtime_state": self._routing_diagnostic_state(),
            }, sort_keys=True),
        )

    def _usable_fabric_links(self):
        known_ports = {
            (dpid, port)
            for dpid, ports in self.port_status_known.items()
            for port in ports
        }
        unavailable_ports = {
            (dpid, port)
            for dpid, ports in self.blocked_ports.items()
            for port in ports
        }
        return usable_fabric_links(
            self.switch_links,
            self.datapaths,
            known_ports,
            unavailable_ports,
        )

    def runtime_status(self):
        """Return a read-only snapshot for live validation and diagnostics."""
        now = time.monotonic()
        active_links = self._usable_fabric_links()
        port_keys = set()
        link_rows = []
        fresh_utilizations = []
        fresh_sample_times = []
        for src, src_port, dst, dst_port in active_links:
            port_keys.update(((src, src_port), (dst, dst_port)))
            row = {
                "src_dpid": "%016x" % src,
                "src_port": src_port,
                "dst_dpid": "%016x" % dst,
                "dst_port": dst_port,
                "src_utilization": None,
                "dst_utilization": None,
                "src_sample_age_seconds": None,
                "dst_sample_age_seconds": None,
                "src_sample_time_monotonic": None,
                "dst_sample_time_monotonic": None,
            }
            for prefix, key in (("src", (src, src_port)), ("dst", (dst, dst_port))):
                sample = self.port_stats.get(key)
                if sample is None:
                    continue
                sample_time = sample.get("time")
                age = now - sample_time if isinstance(sample_time, (int, float)) else None
                utilization = sample.get("utilization")
                row[prefix + "_sample_age_seconds"] = age
                if (
                    isinstance(utilization, (int, float))
                    and math.isfinite(utilization)
                    and utilization >= 0
                    and sample_is_fresh(sample_time, now, self.STATS_MAX_AGE)
                ):
                    row[prefix + "_sample_time_monotonic"] = sample_time
                    row[prefix + "_utilization"] = utilization
                    fresh_utilizations.append((utilization, sample_time))
                    fresh_sample_times.append(sample_time)
            link_rows.append(row)

        usable_ports = sum(
            1 for key in port_keys
            if key in self.port_stats
            and self.port_stats[key].get("utilization") is not None
            and sample_is_fresh(
                self.port_stats[key].get("time"), now, self.STATS_MAX_AGE
            )
            and isinstance(self.port_stats[key].get("utilization"), (int, float))
            and math.isfinite(self.port_stats[key]["utilization"])
            and self.port_stats[key]["utilization"] >= 0
        )
        return {
            "routing_algorithm": self.routing_algorithm,
            "qos_enabled": self.qos_enabled,
            "connected_switches": sorted("%016x" % dpid for dpid in self.datapaths),
            "connected_switch_count": len(self.datapaths),
            "active_physical_links": len(active_links),
            "active_directed_links": 2 * len(active_links),
            "active_inter_switch_egress_ports": len(port_keys),
            "usable_utilization_ports": usable_ports,
            "max_utilization": max((item[0] for item in fresh_utilizations), default=None),
            "max_utilization_sample_time_monotonic": (
                max((sample_time for utilization, sample_time in fresh_utilizations
                     if utilization == max(item[0] for item in fresh_utilizations)),
                    default=None)
                if fresh_utilizations else None
            ),
            "latest_sample_time_monotonic": max(fresh_sample_times, default=None),
            "hybrid_congestion_active": self.hybrid_policy.congestion_active,
            "hybrid_last_decision": getattr(self, "hybrid_last_decision", None),
            "hybrid_route_decisions": getattr(self, "hybrid_route_decisions", {}),
            "hybrid_congestion_threshold": self.HYBRID_CONGESTION_THRESHOLD,
            "hybrid_exit_threshold": self.HYBRID_CONGESTION_THRESHOLD - self.HYBRID_HYSTERESIS,
            "stats_max_age_seconds": self.STATS_MAX_AGE,
            "links": link_rows,
            "emergency_mode": "ON" if self.emergency_enabled else "OFF",
        }

    def _refresh_blocked_ports_from_topology(self):
        """Refresh STP/link state from Ryu's current switch port descriptions."""
        try:
            switches = get_switch(self, None)
        except Exception as exc:  # retain OpenFlow PortStatus observations
            self.logger.debug("Could not query switch port states yet: %s", exc)
            return

        for switch in switches:
            datapath = self.datapaths.get(switch.dp.id)
            if datapath is None:
                continue
            previous_unavailable = set(self.blocked_ports.get(datapath.id, ()))
            ofproto = datapath.ofproto
            for port in switch.ports:
                self._record_port_availability(datapath.id, port, ofproto)
            unavailable = unavailable_topology_ports(
                switch.ports,
                ofproto.OFPPS_BLOCKED | ofproto.OFPPS_LINK_DOWN,
                self._unavailable_port_config_mask(ofproto),
            )
            self.topology_unavailable_ports[datapath.id] = unavailable
            self._refresh_effective_blocked_ports(datapath.id)
            current_unavailable = self.blocked_ports[datapath.id]
            newly_unavailable = current_unavailable - previous_unavailable
            restored = previous_unavailable - current_unavailable
            if newly_unavailable:
                self._invalidate_normal_routes(
                    failed_ports={
                        (datapath.id, port) for port in newly_unavailable
                    }
                )
            if restored:
                self._flush_normal_flows()

    @staticmethod
    def _unavailable_port_config_mask(ofproto):
        mask = ofproto.OFPPC_PORT_DOWN
        for flag_name in ("OFPPC_NO_FWD", "OFPPC_NO_RECV", "OFPPC_NO_PACKET_IN"):
            mask |= getattr(ofproto, flag_name, 0)
        return mask

    def _route_from_switch(self, source_dpid, source_port, destination_mac, flow_key):
        """Select a shortest path and translate it to per-hop output ports."""
        destination = self.host_locations.get(destination_mac)
        if destination is None:
            return None

        destination_dpid, destination_port = destination[:2]
        if source_dpid not in self.datapaths or destination_dpid not in self.datapaths:
            return None

        graph, link_ports = self._weighted_network()
        if (source_dpid, source_port) in {
            (dpid, port) for dpid, ports in self.blocked_ports.items() for port in ports
        }:
            self.logger.warning("No route: source host port %016x:%s is unavailable", source_dpid, source_port)
            return None
        if (destination_dpid, destination_port) in {
            (dpid, port) for dpid, ports in self.blocked_ports.items() for port in ports
        }:
            self.logger.warning("No route: destination host port %016x:%s is unavailable", destination_dpid, destination_port)
            return None
        static_paths = ecmp_shortest_paths(graph, source_dpid, destination_dpid)
        if static_paths is None:
            self.logger.error(
                "No active route between switches %016x and %016x; packet will not receive a learned path",
                source_dpid, destination_dpid,
            )
            return None
        equal_paths, static_cost = static_paths
        selected_algorithm = self.routing_algorithm
        decision_reason = "independent algorithm explicitly configured"
        fallback_used = False
        route_graph = graph
        edge_metrics = {}
        utilization_values = []
        stats_valid = False
        fallback_reason = None
        fabric_max_utilization = None
        route_utilization = None
        if self.routing_algorithm in ("congestion", "hybrid"):
            now = time.monotonic()
            edge_metrics, missing = fresh_edge_metrics(
                self.switch_links,
                graph,
                self.port_stats,
                now,
                self.STATS_MAX_AGE,
                self.LINK_WEIGHTS,
                self.DEFAULT_LINK_WEIGHT,
            )
            if missing:
                fallback_reason = "missing or stale port utilization on %d directed link(s)" % len(missing)
            elif edge_metrics:
                route_graph = congestion_weighted_graph(graph, edge_metrics, self.CONGESTION_WEIGHT)
                utilization_values = [m["utilization"] for m in edge_metrics.values()]
                fabric_max_utilization = max(utilization_values)
                stats_valid = True

        if stats_valid:
            route_utilization = candidate_path_utilization(edge_metrics, equal_paths)
            if route_utilization is None:
                stats_valid = False
                fallback_reason = "candidate path lacks fresh utilization"

        # Hybrid must react to the routes it can choose, not to unrelated links.
        # Congestion mode keeps reporting the fabric maximum for diagnostics.
        current_utilization = (
            route_utilization
            if self.routing_algorithm == "hybrid"
            else fabric_max_utilization
        )
        if self.routing_algorithm == "hybrid":
            selected_algorithm, decision_reason, fallback_used = self.hybrid_policy.select_route(
                source_dpid, destination_dpid, len(equal_paths), current_utilization, stats_valid
            )
            if fallback_used:
                fallback_reason = decision_reason
            self.hybrid_last_decision = {
                "source_dpid": "%016x" % source_dpid,
                "destination_dpid": "%016x" % destination_dpid,
                "candidate_utilization": route_utilization,
                "fabric_max_utilization": fabric_max_utilization,
                "candidate_paths": [list(path) for path in equal_paths],
                "equal_path_count": len(equal_paths),
                "algorithm": selected_algorithm,
                "reason": decision_reason,
                "fallback_used": fallback_used,
                "stats_valid": stats_valid,
                "hybrid_congestion_active": self.hybrid_policy.congestion_active,
                "decision_time_monotonic": time.monotonic(),
                "flow_key": list(flow_key) if isinstance(flow_key, tuple) else str(flow_key),
            }
            if not hasattr(self, "hybrid_route_decisions"):
                self.hybrid_route_decisions = {}
            self.hybrid_route_decisions["%016x:%016x" % (source_dpid, destination_dpid)] = dict(self.hybrid_last_decision)
            self.logger.debug(
                "HYBRID decision src_switch=%016x dst_switch=%016x algorithm=%s "
                "utilization=%s fabric_max=%s reason=%s fallback=%s",
                source_dpid, destination_dpid, selected_algorithm.upper(),
                "unavailable" if current_utilization is None else "%.4f" % current_utilization,
                "unavailable" if fabric_max_utilization is None else "%.4f" % fabric_max_utilization,
                decision_reason, fallback_used,
            )

        if selected_algorithm == "congestion" and stats_valid:
            path_cost = dijkstra_shortest_path(route_graph, source_dpid, destination_dpid)
            if path_cost is None:
                fallback_reason = "no complete route with current utilization samples"
                fallback_used = True
                selected_algorithm = "ecmp" if self.routing_algorithm == "hybrid" and len(equal_paths) > 1 else "dijkstra"
            else:
                path, cost = path_cost
                cached = self.congestion_paths.get(flow_key)
                if cached and all(
                    right in route_graph.get(left, {})
                    for left, right in zip(cached, cached[1:])
                ):
                    path = cached
                    cost = sum(route_graph[left][right] for left, right in zip(path, path[1:]))
                else:
                    self.congestion_paths[flow_key] = list(path)
                path_util = [edge_metrics[(left, right)]["utilization"] for left, right in zip(path, path[1:])]
                path_util_summary = (
                    "path_utilization_mean=%.4f" % (sum(path_util) / len(path_util))
                    if path_util else "path_utilization=not_applicable"
                )
                rules = path_to_port_rules(path, link_ports, source_port, destination_port)
                if self.routing_algorithm == "hybrid":
                    self.logger.debug(
                        "HYBRID route src_switch=%016x dst_switch=%016x algorithm=CONGESTION "
                        "path=%s cost=%.3f equal_cost_paths=%d utilization_max=%.4f "
                        "reason=%s fallback=%s delay=unavailable loss=unavailable",
                        source_dpid, destination_dpid,
                        " -> ".join("%016x" % switch_id for switch_id in path), cost,
                        len(equal_paths), current_utilization, decision_reason, fallback_used,
                    )
                else:
                    self.logger.debug(
                        "CONGESTION route src_switch=%016x dst_switch=%016x path=%s "
                        "cost=%.3f %s delay=unavailable loss=unavailable",
                        source_dpid, destination_dpid,
                        " -> ".join("%016x" % switch_id for switch_id in path), cost,
                        path_util_summary,
                    )
                return rules, path, cost, 1
        elif selected_algorithm == "congestion":
            fallback_used = True
            if self.routing_algorithm == "hybrid":
                fallback_reason = fallback_reason or "valid measurements produced no active route"
                selected_algorithm = "ecmp" if len(equal_paths) > 1 else "dijkstra"

        if self.routing_algorithm == "congestion" or fallback_used:
            self.logger.debug(
                "Routing fallback algorithm=%s reason=%s utilization=%s delay=unavailable loss=unavailable",
                selected_algorithm.upper(), fallback_reason or "congestion metrics unavailable",
                "unavailable" if current_utilization is None else "%.4f" % current_utilization,
            )
        if selected_algorithm == "ecmp":
            path, cost = select_ecmp_route(
                equal_paths, static_cost, self.flow_path_selector, flow_key
            )
        else:
            path, cost = dijkstra_shortest_path(graph, source_dpid, destination_dpid)
        if self.routing_algorithm == "hybrid":
            self.logger.debug(
                "HYBRID route src_switch=%016x dst_switch=%016x algorithm=%s path=%s "
                "cost=%.3f equal_cost_paths=%d utilization=%s reason=%s fallback=%s "
                "delay=unavailable loss=unavailable",
                source_dpid, destination_dpid, selected_algorithm.upper(),
                " -> ".join("%016x" % switch_id for switch_id in path), cost,
                len(equal_paths), "unavailable" if current_utilization is None else "%.4f" % current_utilization,
                decision_reason if not fallback_used else fallback_reason, fallback_used,
            )
        rules = path_to_port_rules(path, link_ports, source_port, destination_port)
        return rules, path, cost, len(equal_paths)

    def _host_path(self, source_mac, destination_mac, flow_key):
        """Calculate a selected route between the two learned host edges."""
        source = self.host_locations.get(source_mac)
        if source is None:
            return None
        return self._route_from_switch(source[0], source[1], destination_mac, flow_key)

    @staticmethod
    def _flow_key(eth, pkt):
        ipv4_packet = pkt.get_protocol(ipv4.ipv4)
        if ipv4_packet is None:
            return ("l2", eth.src, eth.dst, eth.ethertype)
        base = (
            "ipv4",
            eth.src,
            eth.dst,
            ipv4_packet.src,
            ipv4_packet.dst,
            ipv4_packet.proto,
        )
        udp_packet = pkt.get_protocol(udp.udp)
        if udp_packet is not None:
            return base + ("udp", udp_packet.src_port, udp_packet.dst_port)
        tcp_packet = pkt.get_protocol(tcp.tcp)
        if tcp_packet is not None:
            return base + ("tcp", tcp_packet.src_port, tcp_packet.dst_port)
        return base

    @staticmethod
    def _normal_flow_match(parser, in_port, eth, pkt):
        ipv4_packet = pkt.get_protocol(ipv4.ipv4)
        udp_packet = pkt.get_protocol(udp.udp)
        tcp_packet = pkt.get_protocol(tcp.tcp) if udp_packet is None else None
        transport_packet = udp_packet or tcp_packet
        transport = "udp" if udp_packet is not None else "tcp" if tcp_packet is not None else None
        fields = normal_match_fields(
            in_port, eth.src, eth.dst, ipv4_packet,
            ipv4_packet.proto if ipv4_packet is not None else None,
            transport_packet.src_port if transport_packet is not None else None,
            transport_packet.dst_port if transport_packet is not None else None,
            transport,
        )
        if ipv4_packet is None:
            fields["eth_type"] = eth.ethertype
        return parser.OFPMatch(**fields)

    def _install_normal_path(self, source_mac, destination_mac, rules, eth, pkt, traffic_class, flow_key):
        if not self._normal_path_is_available(rules):
            self.logger.warning(
                "Skipped normal route installation because a switch or route port is unavailable"
            )
            return False

        installed = []
        for dpid, in_port, out_port in reversed(rules):
            datapath = self.datapaths.get(dpid)
            match = self._normal_flow_match(
                datapath.ofproto_parser,
                in_port,
                eth,
                pkt,
            )
            ipv4_packet = pkt.get_protocol(ipv4.ipv4)
            priority = (
                self.RESCUE_PRIORITY
                if self.qos_enabled and traffic_class.name == "rescue"
                else self.NORMAL_PRIORITY
            )
            self._add_flow(
                datapath,
                priority,
                match,
                out_port,
                self.NORMAL_COOKIE,
                idle_timeout=self.NORMAL_IDLE_TIMEOUT,
                queue_id=traffic_class.queue_id if ipv4_packet is not None else None,
                dscp=traffic_class.dscp if ipv4_packet is not None else None,
            )
            installed.append((dpid, in_port, out_port, match, priority))
        self.normal_flow_records[flow_key] = {
            "path": tuple(rule[0] for rule in rules),
            "rules": list(reversed(installed)),
            "installed_at": time.monotonic(),
        }
        return True

    def _normal_path_is_available(self, rules):
        if not rules:
            self._log_normal_path_rejection("route_rules_empty", rules)
            return False

        graph, link_ports = self._weighted_network()
        for dpid, in_port, out_port in rules:
            if dpid not in self.datapaths:
                self._log_normal_path_rejection(
                    "datapath_not_connected",
                    rules,
                    graph,
                    link_ports,
                    switch=dpid,
                    route_rule=[dpid, in_port, out_port],
                )
                return False
            for role, port in (("ingress", in_port), ("egress", out_port)):
                if not self._port_is_usable(dpid, port):
                    conditions = []
                    if port not in self.port_status_known.get(dpid, ()):
                        conditions.append("port_not_known")
                    if port in self.blocked_ports.get(dpid, ()):
                        conditions.append("port_blocked")
                    self._log_normal_path_rejection(
                        "+".join(conditions),
                        rules,
                        graph,
                        link_ports,
                        switch=dpid,
                        port=port,
                        role=role,
                        route_rule=[dpid, in_port, out_port],
                    )
                    return False

        for left, right in zip(rules, rules[1:]):
            if right[0] not in graph.get(left[0], {}):
                self._log_normal_path_rejection(
                    "route_edge_not_in_graph",
                    rules,
                    graph,
                    link_ports,
                    switches=[left[0], right[0]],
                    expected_ports=[left[2], right[1]],
                )
                return False
            if link_ports.get((left[0], right[0])) != (left[2], right[1]):
                self._log_normal_path_rejection(
                    "link_port_mapping_mismatch",
                    rules,
                    graph,
                    link_ports,
                    switches=[left[0], right[0]],
                    expected_ports=[left[2], right[1]],
                    actual_ports=link_ports.get((left[0], right[0])),
                )
                return False
        return True

    def _port_is_usable(self, dpid, port):
        return (
            port in self.port_status_known.get(dpid, ())
            and port not in self.blocked_ports.get(dpid, ())
        )

    def _usable_host_ports(self, dpid):
        return tuple(
            port
            for port in HOST_PORTS_BY_DPID.get(dpid, ())
            if self._port_is_usable(dpid, port)
        )

    def _emergency_rules(self):
        source_mac = self.ip_to_mac.get(self.EMERGENCY_SOURCE_IP)
        destination_mac = self.ip_to_mac.get(self.EMERGENCY_DESTINATION_IP)
        if source_mac is None or destination_mac is None:
            return None
        flow_key = (
            "emergency",
            self.EMERGENCY_SOURCE_IP,
            self.EMERGENCY_DESTINATION_IP,
            17,
            self.EMERGENCY_UDP_PORT,
        )
        route = self._host_path(source_mac, destination_mac, flow_key)
        if route is not None:
            rules, path, cost, path_count = route
            self.logger.info(
                "%s emergency route %s -> %s: %s cost=%.3f equal_cost_paths=%d",
                self.routing_algorithm.upper(),
                self.EMERGENCY_SOURCE_IP,
                self.EMERGENCY_DESTINATION_IP,
                " -> ".join("%016x" % switch_id for switch_id in path),
                cost,
                path_count,
            )
            return rules
        return None

    def _queue_emergency_rules(self, rules, transactions=None):
        for dpid, in_port, out_port in rules:
            datapath = self.datapaths.get(dpid)
            if datapath is None:
                continue
            parser = datapath.ofproto_parser
            match = parser.OFPMatch(
                in_port=in_port,
                eth_type=ether_types.ETH_TYPE_IP,
                ip_proto=17,
                ipv4_src=self.EMERGENCY_SOURCE_IP,
                ipv4_dst=self.EMERGENCY_DESTINATION_IP,
                udp_dst=self.EMERGENCY_UDP_PORT,
            )
            self._add_flow(
                datapath,
                self.EMERGENCY_PRIORITY,
                match,
                out_port,
                self.EMERGENCY_COOKIE,
                transaction=transactions.get(dpid) if transactions else None,
                queue_id=QUEUE_IDS["emergency"],
                dscp=DSCP_VALUES["emergency"],
            )

    def _refresh_emergency_rules(self):
        rules = self._emergency_rules()
        for datapath in list(self.datapaths.values()):
            self._delete_cookie(datapath, self.EMERGENCY_COOKIE)
        if not rules:
            self.logger.error(
                "Emergency forwarding unavailable: no active R1-to-H1 path; "
                "removed stale emergency-cookie rules and no recovery is claimed"
            )
            return
        self._queue_emergency_rules(rules)
        self.logger.info("Refreshed emergency path across %d switch(es)", len(rules))

    def set_emergency_mode(self, enabled):
        """Apply the requested mode and wait for each switch barrier reply."""
        datapaths = list(self.datapaths.values())
        if not datapaths:
            raise RuntimeError("No connected OpenFlow switch; mode was not changed.")

        rules = None
        if enabled:
            rules = self._emergency_rules()
            if not rules:
                for datapath in datapaths:
                    self._delete_cookie(datapath, self.EMERGENCY_COOKIE)
                raise RuntimeError(
                    "No active R1-to-H1 route is available; emergency rules were not installed. "
                    "Confirm host discovery and restore an active path, then retry."
                )

        transactions = {dp.id: {"barrier": hub.Event(), "errors": []} for dp in datapaths}
        for datapath in datapaths:
            transaction = transactions[datapath.id]
            # Clear only this controller's old emergency-cookie rules. This also
            # removes stale path segments before a new path is installed.
            emergency_cookie, emergency_cookie_mask = cookie_delete_filter(self.EMERGENCY_COOKIE)
            delete = datapath.ofproto_parser.OFPFlowMod(
                datapath=datapath,
                command=datapath.ofproto.OFPFC_DELETE,
                cookie=emergency_cookie,
                cookie_mask=emergency_cookie_mask,
                table_id=datapath.ofproto.OFPTT_ALL,
                out_port=datapath.ofproto.OFPP_ANY,
                out_group=datapath.ofproto.OFPG_ANY,
                match=datapath.ofproto_parser.OFPMatch(),
            )
            self._queue_flow_mod(datapath, delete, transaction)

        if enabled:
            self._queue_emergency_rules(rules, transactions)

        for datapath in datapaths:
            barrier = datapath.ofproto_parser.OFPBarrierRequest(datapath)
            datapath.set_xid(barrier)
            self._pending_barriers[(datapath.id, barrier.xid)] = transactions[datapath.id]
            datapath.send_msg(barrier)

        failures = []
        for datapath in datapaths:
            transaction = transactions[datapath.id]
            if not transaction["barrier"].wait(timeout=3):
                failures.append(
                    "switch %016x did not acknowledge the FlowMod in time" % datapath.id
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
    """Keep the existing local emergency REST API and response contract."""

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

    @route("topology_status", "/topology/status", methods=["GET"])
    def topology_status(self, req, **kwargs):
        """Expose a read-only controller snapshot for live validation probes."""
        return Response(
            content_type="application/json",
            body=json.dumps(self.sdn_app.runtime_status(), sort_keys=True) + "\n",
        )
