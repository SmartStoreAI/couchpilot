# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Turning the TV on. While it is in light sleep it hears its remote; in deep sleep it hears at most a wake-up call to
its network address, which is therefore noted whenever the TV is there. Some sets hear neither until a setting is
changed on them."""

import re
import socket
import subprocess
import time

from .. import journal, store
from ..refusals import Refusal

ANYWHERE = "255.255.255.255"
PORTS = (9, 7)  # the two that wake-up calls go to


def said_by(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def remember(host: str) -> None:
    """Notes the TV's lasting hardware address. Its number on the network changes, this does not."""
    m = re.search(
        r" at ((?:[0-9a-f]{1,2}:){5}[0-9a-f]{1,2}) ", said_by("/usr/sbin/arp", "-n", host)
    )
    if not m:
        return
    known = {"mac": ":".join(part.zfill(2) for part in m[1].split(":")), "host": host}
    if load() != known:
        store.write("tvaddress.json", known)


def load() -> dict | None:
    return store.read("tvaddress.json", None)


def nets() -> list[str]:
    """The broadcast addresses of this Mac's networks."""
    found = re.findall(r"\bbroadcast ([\d.]+)", said_by("/sbin/ifconfig"))
    return list(dict.fromkeys([ANYWHERE, *found]))


def call(mac: str, to: list[str] | None = None) -> None:
    """The wake-up call: six bytes of ones, then the address sixteen times."""
    packet = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for net in to or nets():
            for port in PORTS:
                try:
                    s.sendto(packet, (net, port))
                except OSError:
                    pass  # one network that is down does not stop the others


def wake(clicker, seconds: float = 25) -> bool:
    """Tries for a while, both ways. True once the TV is on."""
    known, end, pressed = load(), time.time() + seconds, 0.0
    while time.time() < end:
        tv = clicker.status()
        if tv["connected"]:
            if tv["on"]:
                return True
            if time.time() - pressed > 4:
                try:
                    clicker.keys(["wake"])
                    pressed = time.time()
                except Refusal:
                    pass
        elif known:
            call(known["mac"])
        time.sleep(0.7)
    if clicker.status()["connected"]:
        why = "it hears its remote but stays off"
    elif known:
        why = "it is off the network, and did not answer a wake-up call"
    else:
        why = "it is off the network, and its address is not known yet"
    journal.event("power", "the TV did not wake: " + why)
    return False
