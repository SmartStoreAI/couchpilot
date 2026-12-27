# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Who gets in: pairing codes, and the devices let in with them.

A pairing link works once, for ten minutes, and gives that device a token of its own; only the token's hash is kept, and
removing the device ends it."""

import hashlib
import secrets
import threading
import time
from collections.abc import Callable

from .. import store
from ..refusals import Refusal

FILE = "devices.json"
GOOD_FOR = 600  # seconds a code can be used
FORGOTTEN = 90 * 86400  # a device not seen for this long is let in no more
WRONG, SHUT = 10, 300  # so many wrong codes shut the door for so many seconds
KINDS = ("iPhone", "iPad", "Android", "Macintosh", "Windows")
# The first that is in a browser's name for itself is the one: they all claim to be Safari.
BROWSERS = {
    "CriOS": "Chrome",
    "Edg": "Edge",
    "Chrome": "Chrome",
    "Firefox": "Firefox",
    "Safari": "Safari",
}


class Doors:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.codes: dict[str, float] = {}  # and when each runs out; only in memory
        self.wrong: list[float] = []
        self.news: dict | None = None  # who came in last: the other devices are told

    def code(self) -> str:
        with self.lock:
            now = time.time()
            self.codes = {code: end for code, end in self.codes.items() if end > now}
            new = secrets.token_urlsafe(12)
            self.codes[new] = now + GOOD_FOR
            return new

    def let_in(self, code: str | None, name: str) -> str | None:
        """A token for the device that gives a good code. The code is used up by that."""
        with self.lock:
            now = time.time()
            self.wrong = [t for t in self.wrong if now - t < SHUT]
            if len(self.wrong) >= WRONG:
                raise Refusal("busy", "Too many incorrect codes. Try again in 5 minutes.")
            if self.codes.pop(code or "", 0) <= now:
                self.wrong.append(now)
                return None
        token = secrets.token_urlsafe(24)
        device = {
            "id": secrets.token_hex(4),
            "name": name,
            "added": time.strftime("%Y-%m-%d"),
            "seen": time.time(),
        }
        store.update(FILE, {}, lambda every: {**every, digest(token): device})
        self.news = {"name": name, "at": time.time()}
        return token

    def known(self, token: str | None) -> dict | None:
        """The device this token belongs to, or None."""
        if not token:
            return None
        mark = digest(token)
        device = store.read(FILE, {}).get(mark)
        if not device:
            return None
        away = time.time() - device["seen"]
        if away > FORGOTTEN:
            self.remove(lambda d: d["id"] == device["id"])
            return None
        if away > 3600:
            now = {"seen": time.time()}
            store.update(
                FILE, {}, lambda every: {k: d | now if k == mark else d for k, d in every.items()}
            )
        return device

    def remove(self, which: Callable[[dict], bool]) -> None:
        store.update(FILE, {}, lambda every: {k: d for k, d in every.items() if not which(d)})

    def listed(self, me: dict | None = None) -> list[dict]:
        """The devices as the page shows them. `me`: the one that asks."""
        mine = me["id"] if me else None
        return [
            {"id": d["id"], "name": d["name"], "added": d["added"], "me": d["id"] == mine}
            for d in store.read(FILE, {}).values()
        ]


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def device_name(browser: str) -> str:
    """ "iPhone, Safari", out of what a browser calls itself."""
    if "CouchPilotMac" in browser:
        return "Mac, CouchPilot"
    kind = next((k for k in KINDS if k in browser), "Device").replace("Macintosh", "Mac")
    name = next((name for mark, name in BROWSERS.items() if mark in browser), None)
    return f"{kind}, {name}" if name else kind
