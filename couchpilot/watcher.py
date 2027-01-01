# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What happens without anybody pressing anything: history is kept, the next episode starts, a video that broke is
noticed and mended, and the neighbours' ceiling holds."""

import threading
import time
from datetime import datetime
from typing import Any

from . import doctor, journal, store
from .browser.sites import next_page
from .cast.player import WATCHING, State, current
from .libraries import connected
from .libraries.common import is_ref
from .refusals import Refusal
from .videos import progress
from .words import clock, complain

GLANCE, STARE = 2, 0.4  # seconds between two looks: usually, and around the end of an episode
MENDS, A_WHILE = 3, 900  # a player that failed is put back this often in so many seconds
WATCHED = 60  # seconds before it counts as watched
HISTORY_KEPT = 300
TRIES = (0, 6, 20)  # seconds before each try at the next episode


class Watcher:
    def __init__(self, couch):
        self.couch = couch
        self.last: dict | None = None  # what played, until it is clear how it ended
        self.mended: list[float] = []
        self.carried: str | None = None  # the video whose next episode has been taken care of
        self.since: tuple[str, float] | None = None  # what is on, and since when
        self.noted: str | None = None
        self.saved = self.looked = 0.0
        self.mac: tuple[bool, bool] | None = None
        self.nap: float = GLANCE

    # --- the ceiling ---
    def hold_ceiling(self) -> None:
        """Holds the neighbours' ceiling on its own clock, whatever else is under way."""
        while True:
            time.sleep(0.7)
            try:
                ceiling, tv = self.couch.night.ceiling(), self.couch.link.tv
                if ceiling is not None and tv and tv.snapshot()["volume"] > ceiling:
                    tv.do("volume", ceiling)
            except Exception as e:
                complain("hush", f"{type(e).__name__}: {e}")
                time.sleep(5)

    # --- the show ---
    def watch(self) -> None:
        while True:
            time.sleep(self.nap)
            try:
                if self.couch.link.tv:
                    self.look()
            except Refusal:
                pass
            except Exception as e:
                complain("watch", f"{type(e).__name__}: {e}")

    def look(self) -> None:
        couch, s, ours = self.couch, self.couch.state(), current()
        media = couch.link.tv.mc.status
        self.last = self.notice(s, media, ours, self.last)
        left = None
        if s["duration"] and s["position"] is not None:
            left = s["duration"] - s["position"]
        self.keep_place(s)
        self.set_pace(s, left)
        if s["page"] and left is not None and left < 70 and not couch.lineup.on:
            in_background(couch.playback.warm_next, s["page"])
        self.note_mac()
        self.note_history(s)
        ended = media.idle_reason == "FINISHED" and media.content_id == ours.get("url")
        couch.gallery.tick(s)
        if couch.lineup.tick(s, ended) and ours.get("page"):
            self.carried = ours["url"]
        if not couch.lineup.on and ended and ours.get("page") and self.carried != ours["url"]:
            self.carried = ours["url"]
            asleep = couch.timer.at
            if asleep is None or time.time() < asleep:
                self.carry(ours)

    def set_pace(self, s: State, left: float | None) -> None:
        """Quick around the end, so that the next one follows at once."""
        ending = left is not None and left < 8
        gone = (self.last or {}).get("gone")
        just_over = (
            self.nap == STARE and s["state"] != "playing" and gone and time.time() - gone < 5
        )
        self.nap = STARE if ending or just_over else GLANCE

    def keep_place(self, s: State) -> None:
        """The keeper does this too, but may have lost sight of the TV."""
        video = s["page"] or s["file"]
        if s["state"] != "playing" or not video or not s["duration"]:
            return
        if time.time() - self.saved > 5:
            self.saved = time.time()
            progress.remember(video, s["position"], s["duration"])
            if is_ref(s["page"]):
                in_background(connected.progress, s["page"], s["position"], s["duration"])

    def note_mac(self) -> None:
        """Web video hangs on Chrome and an unlocked Mac, so it is worth knowing when either went."""
        if time.time() - self.looked <= 20:
            return
        self.looked = time.time()
        now = (self.couch.bridge.answers(60), doctor.mac_locked())
        if self.mac and now != self.mac:
            chrome = "answers" if now[0] else "does not answer"
            journal.event(
                "mac", f"Chrome {chrome}, the Mac is {'locked' if now[1] else 'unlocked'}"
            )
        self.mac = now

    def note_history(self, s: State) -> None:
        if s["state"] != "playing" or not s["title"]:
            return
        if self.since is None or self.since[0] != s["rev"]:
            self.since = (s["rev"], time.time())
        elif time.time() - self.since[1] > WATCHED and self.noted != s["rev"]:
            self.noted = s["rev"]
            entry = {
                "when": datetime.now().isoformat(timespec="seconds"),
                "title": s["title"],
                "from": s["page"] or s["file"] or s["app"],
            }

            def change(history: list[dict]) -> list[dict]:
                others = [h for h in history if h["from"] != entry["from"]]
                return [*others, entry][-HISTORY_KEPT:]

            store.update("history.json", [], change)

    # --- when it is gone ---
    def notice(self, s: State, media: Any, ours: dict, last: dict | None) -> dict | None:
        """Remembers what plays, and says so when it is gone without having ended or been stopped."""
        if s["state"] in WATCHING:
            if s["state"] == "playing":
                self.couch.broke = None
            if not (s["page"] or s["file"]):
                return last
            kept = ("title", "page", "file", "position", "duration")
            return {**{k: s[k] for k in kept}, "url": ours.get("url")}  # type: ignore[literal-required]
        if not last:
            return None
        failed = media.idle_reason == "ERROR"  # the player gave up: nobody pressed anything
        last.setdefault("gone", time.time())
        if time.time() - last["gone"] < (6 if failed else 12):
            return last  # something else may be on its way to the TV
        at, length = last["position"] or 0, last["duration"]
        if is_ref(last["page"]):
            in_background(connected.progress, last["page"], at, length, over=True)
        finished = media.idle_reason == "FINISHED" and media.content_id == last["url"]
        over = finished or progress.all_but_over(at, length)
        if not over and ours.get("url") == last["url"] and not ours.get("stopped"):
            self.note_break(last, media, failed)
        return None

    def note_break(self, last: dict, media: Any, failed: bool) -> None:
        why = (
            "it left the TV without being stopped from here "
            f"(player: {media.player_state}, reason: {media.idle_reason})"
        )
        self.couch.broke = {**last, "when": time.time(), "why": why}
        at = clock(last["position"])
        journal.event("break", f"{last['title']} at {at}: {why}")
        self.mended = [t for t in self.mended if time.time() - t < A_WHILE]
        if not failed or len(self.mended) >= MENDS:
            return
        self.mended.append(time.time())
        try:
            doctor.carry_on(self.couch)
            journal.event("mended", f"put back on at {at}")
        except Refusal as r:
            journal.event("mended", f"that failed: {r.message}")

    def carry(self, ended: dict) -> None:
        """On to the next episode, with a second and a third try before giving up."""
        why = ""
        for wait in TRIES:
            time.sleep(wait)
            try:
                self.couch.playback.follow(ended["page"], on_its_own=True)
                return
            except Refusal as r:
                why = r.message
                journal.event("next", f"the next episode did not start: {why}")
                if r.code in ("not_found", "nothing_playing", "stale_revision"):
                    return
        self.couch.broke = {
            "title": "The next episode",
            "page": next_page(ended["page"]),
            "file": None,
            "position": None,
            "duration": None,
            "when": time.time(),
            "why": f"it did not start: {why}",
        }


def in_background(job, *args: Any, **more: Any) -> None:
    threading.Thread(target=job, args=args, kwargs=more, daemon=True).start()
