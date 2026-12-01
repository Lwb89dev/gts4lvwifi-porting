#!/usr/bin/env python3
"""Check the tablet's Bluetooth audio graph while pairing or playing audio."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROLE = {
    "headset": ("a2dp-sink", ("Audio/Sink",), "input-node-id"),
    "phone": ("a2dp-source", ("Audio/Source", "Stream/Output/Audio"), "output-node-id"),
}
SPEAKER_NODE = "alsa_output.platform-sound.pro-output-0"
TABLET_DUMP = r"""
set -euo pipefail
grep -aq 'GTS4LVWIFI' /proc/device-tree/model
grep -Exq 'androidboot.em.model=SM-T720N?' < <(tr ' ' '\n' </proc/cmdline)
user=$(id -un 1000)
exec runuser -u "$user" -- env XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus pw-dump
"""


def get_graph(source):
    if source:
        return json.loads(source.read_text())
    keys = Path(__file__).resolve().parents[1] / "out" / "keys"
    host = os.environ.get("TABLET_IP", "172.16.42.1")
    known_hosts = os.environ.get("TABLET_KNOWN_HOSTS", keys / "known_hosts")
    command = [
        "ssh", "-F", "/dev/null", "-i", keys / "gts4lv_ed25519", "-o", "IdentitiesOnly=yes",
        "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", f"UserKnownHostsFile={known_hosts}",
        "-o", "StrictHostKeyChecking=yes", f"root@{host}", "bash", "-s",
    ]
    return json.loads(subprocess.check_output(command, input=TABLET_DUMP, text=True, timeout=15))


def describe_path(graph, role):
    if not isinstance(graph, list) or any(not isinstance(entry, dict) for entry in graph):
        raise ValueError("expected a PipeWire graph as a JSON array")
    profile, classes, endpoint = ROLE[role]
    nodes = {entry["id"]: entry.get("info") or {} for entry in graph
             if entry.get("type") == "PipeWire:Interface:Node" and "id" in entry}
    links = [entry.get("info") or {} for entry in graph if entry.get("type") == "PipeWire:Interface:Link"]
    active = [link for link in links if link.get("state") == "active"]
    speakers = {node_id for node_id, info in nodes.items()
                if info.get("props", {}).get("node.name") == SPEAKER_NODE}
    results = []
    for node_id, info in nodes.items():
        props = info.get("props", {})
        if props.get("api.bluez5.profile") != profile or props.get("media.class") not in classes:
            continue
        codec = props.get("api.bluez5.codec", "unknown")
        if not isinstance(codec, str) or not re.fullmatch(r"[A-Za-z0-9._+\-]{1,24}", codec):
            codec = "unknown"
        connected = [link for link in active if link.get(endpoint) == node_id]
        direct_speaker = role == "phone" and any(link.get("input-node-id") in speakers for link in connected)
        results.append((codec, info.get("state") == "running", len(connected), direct_speaker))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=ROLE)
    parser.add_argument("--playing", action="store_true", help="require a running node with an active link")
    parser.add_argument("--direct-speakers", action="store_true", help="require a direct phone-to-speaker link")
    parser.add_argument("--from-json", type=Path, help="check a saved PipeWire graph offline")
    args = parser.parse_args()
    if args.direct_speakers and args.role != "phone":
        parser.error("--direct-speakers requires phone")
    try:
        results = describe_path(get_graph(args.from_json), args.role)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Bluetooth audio smoke: {error}")
    if not results:
        sys.exit(f"No active device with profile {ROLE[args.role][0]}")
    for codec, running, links, direct_speaker in results:
        print(f"{args.role} A2DP {codec}, running={running}, active links={links}, "
              f"direct speaker link={direct_speaker}")
    if args.direct_speakers and not any(running and direct for _, running, _, direct in results):
        sys.exit("No running Bluetooth node linked directly to the tablet speakers")
    if args.playing and not any(running and links for _, running, links, _ in results):
        sys.exit("Bluetooth profile detected, but its stream has no active playback")


if __name__ == "__main__":
    main()
