# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Lineup: a channel made for you. Each stop on it is something the app can start by itself."""

import time

from ..cast.player import WATCHING, State
from ..refusals import Refusal
from ..words import UNSAFE

SETTLING = 12  # seconds in which what the TV says may still be about the one before
MOST = 20


class Lineup:
    def __init__(self, couch):
        self.couch = couch
        self.name, self.items = "", []
        self.at = -1  # which stop is on; -1 is none, so the channel is off
        self.run = 0  # counts the jumps, so that an earlier one still under way sees it is over
        self.began = 0.0
        self.opening = False
        self.seen: str | None = None  # the title YouTube gave

    def set(self, name: str, items: list[dict]) -> None:
        self.name, self.items = UNSAFE.sub("", name)[:60], items[:MOST]
        self.at = -1
        self.go(0)

    def go(self, n: int) -> None:
        """Puts on stop `n`, or the first one after it that works."""
        self.run += 1
        mine, self.seen = self.run, None
        while 0 <= n < len(self.items):
            stop = self.items[n]
            self.at, self.began, self.opening = n, time.time(), True
            try:
                self.open(stop, mine)
                self.began = time.time()
                return
            except Refusal as r:
                if mine != self.run:
                    return
                stop["trouble"] = r.message
                n += 1
            finally:
                self.opening = False
        self.at, self.items = -1, []

    def open(self, stop: dict, mine: int) -> None:
        if stop.get("video"):
            self.couch.launch("youtube", stop["video"])
        else:
            self.couch.playback.start(
                stop["title"], stop.get("url"), stop.get("file"), wanted=lambda: mine == self.run
            )

    def drop(self, n: int) -> None:
        if 0 <= n < len(self.items) and n != self.at:
            self.items.pop(n)
            if n < self.at:
                self.at -= 1

    def stop(self) -> None:
        self.items, self.at = [], -1
        self.run += 1

    def tick(self, s: State, finished: bool) -> None:
        """Called every two seconds."""
        if self.at < 0 or self.opening or time.time() - self.began < SETTLING:
            return
        stop = self.items[self.at]
        if s["state"] in WATCHING and not self.is_ours(stop, s):
            # Someone put on something else, here or on the TV itself: theirs stays, and the channel is over.
            self.stop()
        elif self.youtube_is_over(s) if stop.get("video") else finished:
            self.go(self.at + 1)

    def is_ours(self, stop: dict, s: State) -> bool:
        if stop.get("video"):
            return s.get("app") == "YouTube"
        if stop.get("file"):
            return s.get("file") == stop["file"]
        return bool(s.get("page"))

    def youtube_is_over(self, s: State) -> bool:
        """YouTube never says it is done, but it moves on to a video of its own choosing, or stops at the end."""
        if s["state"] == "playing" and s["title"] and self.seen is None:
            self.seen = s["title"]
        moved_on = bool(self.seen and s["title"] and s["title"] != self.seen)
        at, length = s["position"], s["duration"]
        at_end = bool(length and at is not None and length > 20 and at >= length - 3)
        return moved_on or at_end

    def view(self) -> dict:
        items = [
            {"title": i["title"], "about": i.get("about", ""), "trouble": i.get("trouble")}
            for i in self.items
        ]
        return {"name": self.name, "at": self.at, "items": items}
