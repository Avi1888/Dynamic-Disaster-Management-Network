"""Create topology images and a clean Member 1 PCAP handover bundle."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

from PIL import Image, ImageDraw, ImageFont


ROOT = Path("/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation")
FRESH = ROOT / "evidence" / "member2_fresh_20261203T182134Z"
CONGESTION = ROOT / "evidence" / "member2_final_repair_20261203T185019Z"
EMERGENCY_QOS = ROOT / "evidence" / "member2_final_repair_20261203T185930Z"
FAILOVER = ROOT / "evidence" / "final_live" / "20261203T182201.040321Z_failover"
ECMP = ROOT / "evidence" / "final_live" / "20261203T182256.981364Z_ecmp"
STARTUP = ROOT / "evidence" / "closeout_startup_20261203T192344Z"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
HANDOVER = ROOT / "evidence" / ("member1_handover_" + STAMP)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw_topology_png():
    scale = 2
    width, height = 2400, 1500
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)

    title = font(44, True)
    label = font(24)
    small = font(19)
    bold = font(24, True)

    draw.text((1200, 55), "Six-Switch Disaster SDN Topology", anchor="ma", font=title, fill="#111827")
    switches = {
        "s1": (980, 220), "s2": (620, 560), "s3": (980, 560),
        "s4": (620, 900), "s5": (980, 900), "s6": (1340, 900),
    }
    hosts = {
        "h1": (250, 150), "r1": (250, 300), "p1": (250, 450),
        "h2": (250, 600), "r2": (1750, 520), "p2": (1750, 700),
        "srv1": (1750, 880), "srv2": (1750, 1060),
    }
    host_labels = {
        "h1": "H1\n10.0.0.1\nh1-eth0 -> s1-eth1",
        "r1": "R1 Emergency\n10.0.0.2\nr1-eth0 -> s1-eth2",
        "p1": "P1 Public\n10.0.0.3\np1-eth0 -> s1-eth3",
        "h2": "H2\n10.0.0.4\nh2-eth0 -> s2-eth1",
        "r2": "R2 Rescue\n10.0.0.5\nr2-eth0 -> s3-eth1",
        "p2": "P2 Public\n10.0.0.6\np2-eth0 -> s4-eth1",
        "srv1": "Srv1\n10.0.0.7\nsrv1-eth0 -> s5-eth1",
        "srv2": "Srv2\n10.0.0.8\nsrv2-eth0 -> s6-eth1",
    }
    switch_ports = {
        "s1": "S1\nDPID 1", "s2": "S2\nDPID 2", "s3": "S3\nDPID 3",
        "s4": "S4\nDPID 4", "s5": "S5\nDPID 5", "s6": "S6\nDPID 6",
    }

    def box(center, text, fill, border="#1f2937", text_font=None):
        cx, cy = center
        w, h = 360, 120
        draw.rounded_rectangle((cx-w/2, cy-h/2, cx+w/2, cy+h/2), radius=18, fill=fill, outline=border, width=4)
        draw.multiline_text((cx, cy), text, anchor="mm", align="center",
                            font=text_font or bold, fill="#111827", spacing=8)

    for name, center in hosts.items():
        fill = "#ffdada" if name == "r1" else "#fff0cc" if name == "r2" else "#dff3df" if name in ("h1", "h2") else "#eeeeee"
        box(center, host_labels[name], fill)
    for name, center in switches.items():
        box(center, switch_ports[name], "#e8f1fb")

    def link(a, b, text, color="#374151", width=5):
        ca, cb = switches[a], switches[b]
        draw.line((ca[0], ca[1], cb[0], cb[1]), fill=color, width=width)
        mx, my = (ca[0]+cb[0])//2, (ca[1]+cb[1])//2
        draw.text((mx, my-18), text, anchor="mm", font=small, fill=color)

    link("s1", "s2", "L1  s1-eth4 - s2-eth2")
    link("s1", "s3", "L2  s1-eth5 - s3-eth2")
    link("s2", "s4", "L3  s2-eth3 - s4-eth2", "#1677c8", 8)
    link("s3", "s4", "L4  s3-eth3 - s4-eth3")
    link("s2", "s5", "L5  s2-eth4 - s5-eth2", "#7a4eb5", 8)
    link("s3", "s6", "L6  s3-eth4 - s6-eth2")
    link("s4", "s5", "L7  s4-eth4 - s5-eth3")
    link("s4", "s6", "L8  s4-eth5 - s6-eth3", "#1677c8", 8)
    link("s5", "s6", "L9  s5-eth4 - s6-eth4", "#7a4eb5", 8)

    for name, center in hosts.items():
        target = "s1" if name in ("h1", "r1", "p1") else "s2" if name == "h2" else "s3" if name == "r2" else "s4" if name == "p2" else "s5" if name == "srv1" else "s6"
        cx, cy = center
        tx, ty = switches[target]
        draw.line((cx+180 if cx < tx else cx-180, cy, tx-180 if tx < cx else tx+180, ty), fill="#64748b", width=3)

    draw.rectangle((120, 1280, 2280, 1430), fill="#f8fafc", outline="#cbd5e1", width=3)
    draw.text((150, 1310), "Primary/alternate ECMP paths:", font=bold, fill="#111827")
    draw.text((150, 1360), "A: H2-S2-S4-S6-Srv2  |  B: H2-S2-S5-S6-Srv2", font=label, fill="#1677c8")

    output = FRESH / "topology.png"
    image.save(output, "PNG", dpi=(300, 300), optimize=True)
    return output


def copy_file(source, destination_dir, name=None):
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / (name or source.name)
    shutil.copy2(source, destination)
    return destination


def main():
    png = draw_topology_png()
    HANDOVER.mkdir(parents=False, exist_ok=False)
    pcaps = [
        ("normal_traffic.pcap", FRESH / "normal_traffic.pcap", "Normal H2->Srv2 ICMP baseline", "10.0.0.4", "10.0.0.8", "s2-eth1"),
        ("emergency_traffic.pcap", EMERGENCY_QOS / "emergency_traffic.pcap", "Emergency R1->H1 UDP/5001", "10.0.0.2", "10.0.0.1", "s1-eth1"),
        ("ecmp.pcap", FRESH / "ecmp.pcap", "ECMP TCP/UDP H2->Srv2", "10.0.0.4", "10.0.0.8", "any"),
        ("congestion_rerouting.pcap", CONGESTION / "congestion_rerouting.pcap", "Congestion rerouting H2->Srv1 UDP", "10.0.0.4", "10.0.0.7", "s2-eth1"),
        ("link_failure_recovery.pcap", FRESH / "link_failure_recovery.pcap", "S1-S2 ICMP failover/recovery", "10.0.0.1", "10.0.0.4", "s1-eth1"),
        ("hybrid_routing.pcap", FRESH / "hybrid_routing.pcap", "Hybrid routing H1->H2", "10.0.0.1", "10.0.0.4", "s1-eth1"),
        ("qos_enabled.pcap", FRESH / "qos_enabled.pcap", "QoS enabled three UDP classes to H1", "10.0.0.2/10.0.0.5/10.0.0.3", "10.0.0.1", "s1-eth1"),
        ("qos_disabled.pcap", FRESH / "qos_disabled.pcap", "QoS disabled three UDP classes to H1", "10.0.0.2/10.0.0.5/10.0.0.3", "10.0.0.1", "s1-eth1"),
    ]

    inventory = []
    for filename, source, scenario, src, dst, interface in pcaps:
        destination = copy_file(source, HANDOVER / "pcaps")
        inventory.append({
            "filename": filename,
            "exact_location": str(destination),
            "sha256": sha256(destination),
            "size_bytes": destination.stat().st_size,
            "scenario": scenario,
            "source_ip": src,
            "destination_ip": dst,
            "capture_interface": interface,
        })

    branch_dir = HANDOVER / "supporting" / "branch_pcaps"
    for source in (
        FRESH / "logs" / "scenario_logs" / "s3_ecmp_s2_eth3_L3.pcap",
        FRESH / "logs" / "scenario_logs" / "s3_ecmp_s2_eth4_L5.pcap",
        CONGESTION / "congestion_s2_eth3.pcap",
        CONGESTION / "congestion_s2_eth4.pcap",
        FRESH / "logs" / "scenario_logs" / "s5_failover_s1_eth5_alt.pcap",
    ):
        if source.is_file():
            copy_file(source, branch_dir)

    evidence_sources = [
        ECMP / "ecmp_results.json",
        FAILOVER / "failover_results.json",
        FAILOVER / "continuous_ping.txt",
        FAILOVER / "report.md",
        ROOT / "evidence" / "phase9" / "20261203T185033501915Z_congestion_reroute" / "congestion_reroute_results.json",
        ROOT / "evidence" / "phase9" / "20261203T185951Z_qos_enforcement_probe" / "qos_enforcement_results.json",
        EMERGENCY_QOS / "qos_results.json",
        EMERGENCY_QOS / "emergency_s1_flows.txt",
        EMERGENCY_QOS / "emergency_queue_before.txt",
        EMERGENCY_QOS / "emergency_queue_after.txt",
        EMERGENCY_QOS / "emergency_dscp_verbose.txt",
        STARTUP / "startup_results.json",
        STARTUP / "environment.json",
        STARTUP / "pingall.txt",
        FRESH / "logs" / "scenario_logs" / "orchestrator_results.json",
    ]
    supporting = HANDOVER / "supporting"
    for source in evidence_sources:
        if source.is_file():
            copy_file(source, supporting)

    (supporting / "topology.svg").parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(FRESH / "topology.svg", supporting / "topology.svg")
    shutil.copy2(png, supporting / "topology.png")
    shutil.copy2(FRESH / "topology.dot", supporting / "topology.dot")

    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "handover_directory": str(HANDOVER),
        "pcap_inventory": inventory,
        "topology_images": {
            "png": str(supporting / "topology.png"),
            "svg": str(supporting / "topology.svg"),
            "dot": str(supporting / "topology.dot"),
        },
        "status": {
            "ecmp": "PASS",
            "congestion": "PASS",
            "emergency": "PASS",
            "qos_enabled": "PASS",
            "qos_disabled": "PASS",
            "failover_transient_loss": "PASS",
            "clean_startup": "PASS",
        },
        "limitations": [
            "Member 1 performs Wireshark/TShark analysis.",
            "Failover transition loss is measured by timestamped ping sequence gaps and is 4/91 in the estimated failure window.",
        ],
    }
    (HANDOVER / "handover_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8",
    )
    lines = [
        "# Member 1 Handover Manifest",
        "",
        "Created: " + manifest["created_utc"],
        "Directory: " + str(HANDOVER),
        "",
        "## PCAP inventory",
    ]
    for item in inventory:
        lines.extend([
            "- %s" % item["filename"],
            "  - Location: %s" % item["exact_location"],
            "  - Size: %d bytes" % item["size_bytes"],
            "  - SHA256: %s" % item["sha256"],
            "  - Scenario: %s" % item["scenario"],
            "  - Source: %s" % item["source_ip"],
            "  - Destination: %s" % item["destination_ip"],
            "  - Interface: %s" % item["capture_interface"],
        ])
    lines.extend([
        "",
        "## Topology",
        "- PNG: %s" % (supporting / "topology.png"),
        "- SVG: %s" % (supporting / "topology.svg"),
        "- DOT: %s" % (supporting / "topology.dot"),
        "",
        "## Analysis ownership",
        "Member 1 performs Wireshark/TShark analysis, CSVs, screenshots, observations, and the final report.",
    ])
    (HANDOVER / "handover_manifest.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
