"""Lightweight verification of handover PCAP copies and topology images."""

import pathlib
import subprocess
import hashlib
import json

from PIL import Image


ROOT = pathlib.Path("/home/mahati/Member2-Independent-Workspace/02_SDN_Implementation")
HANDOVER = ROOT / "evidence" / "member1_handover_20261203T192611Z"


def main():
    png = HANDOVER / "supporting" / "topology.png"
    svg = HANDOVER / "supporting" / "topology.svg"
    with Image.open(png) as image:
        image.verify()
        print("PNG", png, image.size, image.format)
    print("SVG_EXISTS", svg.is_file(), svg.stat().st_size)
    manifest = json.loads((HANDOVER / "handover_manifest.json").read_text(encoding="utf-8"))
    manifest_by_name = {item["filename"]: item for item in manifest["pcap_inventory"]}
    for pcap in sorted((HANDOVER / "pcaps").glob("*.pcap")):
        read = subprocess.run(
            ["tcpdump", "-nn", "-r", str(pcap)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        count = read.stdout.count(b"\n")
        actual_sha = hashlib.sha256(pcap.read_bytes()).hexdigest()
        item = manifest_by_name[pcap.name]
        print(
            "PCAP",
            pcap.name,
            pcap.stat().st_size,
            count,
            read.returncode,
            actual_sha,
        )
        if item["sha256"] != actual_sha:
            raise RuntimeError("SHA-256 mismatch for %s" % pcap.name)
        if item["packet_count"] != count:
            raise RuntimeError(
                "packet-count mismatch for %s: manifest=%d actual=%d"
                % (pcap.name, item["packet_count"], count)
            )


if __name__ == "__main__":
    main()
