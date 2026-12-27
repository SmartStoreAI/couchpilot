# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's picture: read it, change it, put it back. TCL sets with Google TV, through the display service they all
carry.

That service is called by number, and a number may mean something else on another model. So the numbers are read from
the set's own library, once for each version of its software; nothing is ever sent to a set that does not name them
itself.
"""

import re
import struct
import zipfile
from collections.abc import Callable
from typing import Any

from .. import store
from ..refusals import Refusal
from .dex import constants

LIBRARY = "/system_ext/framework/com.tcl.tv.display.jar"
SERVICE = "Lcom/tcl/tv/display/ITvDisplayManagerService$Stub;"
# The same six modes have one set of numbers for ordinary video and another for HDR. Any other number (Dolby Vision,
# games) is left alone.
MODES = {
    "standard": (0, 16),
    "vivid": (1, 17),
    "movie": (3, 19),
    "sports": (4, 20),
    "filmmaker": (60, 29),
    "intelligent": (10, 26),
}
LEVELS = {
    "smoothing": {"off": 0, "low": 1, "medium": 2, "high": 3},
    "warmth": {"cool": 0, "standard": 1, "warm": 2},
}
CALLS = {
    "mode": "PictureMode",
    "brightness": "Backlight",
    "smoothing": "MotionClarity",
    "warmth": "ColorTemperature",
}
NAMES = {
    "mode": "picture mode",
    "brightness": "brightness",
    "smoothing": "motion smoothing",
    "warmth": "color warmth",
}
UNDOS = 10


def numbers(jar: bytes) -> dict[str, int]:
    """{name: number} of the service's calls, from the constants in the library's own code."""
    prefix = "TRANSACTION_"
    found = constants(jar, SERVICE)
    return {name.removeprefix(prefix): n for name, n in found.items() if name.startswith(prefix)}


class Picture:
    def __init__(self, shell: Callable[[str], str], fetch: Callable[[str], bytes]):
        """`shell(line)` runs a line on the TV and gives its words; `fetch(path)` gives a file of the TV's."""
        self.shell, self.fetch = shell, fetch
        self.calls: dict[str, int] = {}

    # --- the service ---
    def ready(self) -> None:
        if self.calls:
            return
        version = self.shell("getprop ro.build.fingerprint").strip()
        known = store.read("picture-calls.json", {})
        if known.get("version") != version:
            try:
                known = {"version": version, "calls": numbers(self.fetch(LIBRARY))}
            except (zipfile.BadZipFile, struct.error, IndexError, ValueError):
                known = {}
        calls = known.get("calls") or {}
        if not all(verb + name in calls for name in CALLS.values() for verb in ("get", "set")):
            raise Refusal(
                "unsupported",
                "Picture settings can only be changed on TCL TVs with Google TV",
                "Open the TV's own settings instead.",
            )
        store.write("picture-calls.json", known)
        self.calls = calls

    def call(self, name: str, *args: int) -> int:
        words = " ".join(f"i32 {int(n)}" for n in args)
        out = self.shell(f"service call tcl_tv_display {self.calls[name]} {words}".rstrip())
        m = re.search(r"Parcel\(\s*00000000 ([0-9a-f]{8})", out)
        if not m:
            raise Refusal("unsupported", "Your TV didn't accept the picture command")
        return struct.unpack(">i", bytes.fromhex(m[1]))[0]

    def get(self, what: str) -> int:
        args = () if what in ("mode", "brightness") else (0,)
        return self.call("get" + CALLS[what], *args)

    def put(self, what: str, value: int) -> None:
        # Window 0, the mode in use only, the value, and 2: show it and keep it.
        args = {"mode": (0, value, 2, 2), "brightness": (0, value, 2)}
        self.call("set" + CALLS[what], *args.get(what, (0, 0, value, 2)))
        if self.get(what) != value:
            raise Refusal("not_applied", f"Your TV didn't keep the new {NAMES[what]}")

    # --- in words ---
    def kind(self) -> int:
        """0 for ordinary video, 1 for HDR, by the number of the mode in use."""
        now = self.get("mode")
        for hdr in (0, 1):
            if now in (pair[hdr] for pair in MODES.values()):
                return hdr
        raise Refusal(
            "unsupported",
            "The TV is in a picture mode that can't be changed from here",
            "Dolby Vision and game modes are set on the TV itself.",
        )

    def now(self) -> dict[str, Any]:
        self.ready()
        hdr, mode = self.kind(), self.get("mode")

        def word(what: str) -> str:
            value = self.get(what)
            return next((name for name, n in LEVELS[what].items() if n == value), "custom")

        return {
            "mode": next(name for name, pair in MODES.items() if pair[hdr] == mode),
            "brightness": self.get("brightness"),
            "smoothing": word("smoothing"),
            "warmth": word("warmth"),
            "hdr": bool(hdr),
        }

    def plan(self, wanted: dict[str, Any]) -> dict[str, Any]:
        """What was asked, checked, in words for the person to agree to."""
        wanted = {what: value for what, value in wanted.items() if value is not None}
        for what, value in wanted.items():
            if not makes_sense(what, value):
                raise Refusal("invalid_value", f"{NAMES[what].capitalize()} can't be {value}")
        if not wanted:
            raise Refusal("missing_argument", "Say what to change about the picture")
        if "brightness" in wanted:
            wanted["brightness"] = int(wanted["brightness"])
        return {what: wanted[what] for what in CALLS if what in wanted}

    # --- changing it, and back ---
    def apply(self, plan: dict[str, Any], hdr: int) -> bool:
        """The mode first, since each mode keeps its own brightness, smoothing and warmth. All of it, or none."""
        if self.kind() != hdr:
            problem = "Something else started playing, so the picture was left as it was"
            raise Refusal("changed", problem)
        was = []
        try:
            for what, word in plan.items():
                value = number(what, word, hdr)
                old = self.get(what)
                if old != value:
                    was.append([what, old])
                    self.put(what, value)
        except Refusal:
            self.back(was)
            raise
        if was:
            self.keep([*self.kept(), {"hdr": hdr, "in": self.get("mode"), "was": was}][-UNDOS:])
        return bool(was)

    def back(self, was: list) -> None:
        for what, old in reversed(was):
            self.put(what, old)

    def undo(self) -> None:
        self.ready()
        kept = self.kept()
        if not kept:
            raise Refusal("nothing", "There is no picture change to undo")
        last = kept[-1]
        if self.kind() != last["hdr"]:
            made_for = "HDR" if last["hdr"] else "ordinary"
            problem = f"That change was made for {made_for} video"
            raise Refusal("changed", problem, "Undo it while that kind of video is on.")
        if self.get("mode") != last["in"]:
            self.put("mode", last["in"])  # the values belong to the mode they were changed in
        self.back(last["was"])
        self.keep(kept[:-1])

    def kept(self) -> list[dict]:
        """The changes that can be undone, the last one at the end."""
        return store.read("picture.json", [])

    def keep(self, kept: list[dict]) -> None:
        store.write("picture.json", kept)


def makes_sense(what: str, value: Any) -> bool:
    if what == "mode":
        return value in MODES
    if what in LEVELS:
        return value in LEVELS[what]
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100


def number(what: str, word: Any, hdr: int) -> int:
    """The TV's number for a word of ours."""
    if what == "mode":
        return MODES[word][hdr]
    return LEVELS[what][word] if what in LEVELS else word
