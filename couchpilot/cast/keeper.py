# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The keeper: a small process for one video, that serves it until the TV is done with it.

It outlives whatever started it: the shell's `tv play` has ended long before the film has, and the service can be
restarted under it. It also remembers the position, starts the next episode, and puts back a video that broke.
"""

import json
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .. import journal, store
from ..settings import ROOT
from ..videos import progress, subtitles, tracks
from ..videos.episodes import next_episode
from ..videos.files import MIME
from ..words import clock
from . import file_server
from .google_cast import quiet_library
from .relay import Relay
from .tv import Source, open_on

CAST_PORT = 8009
SETTLING = 60  # the first minute is for loading: nothing said by the TV then means it has moved on
GONE = 30  # seconds the TV shows something else, or nothing, before the keeper leaves
UNHEARD = 3 * 3600  # the same, while the control connection is down
STUCK = 30
MENDS, A_WHILE = 4, 900  # a broken video is opened again this often in this many seconds


def keep(src: Source) -> None:
    import pychromecast

    server, relay, offer = serve(src)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # A sleeping Mac would cut the film off; this ends with the keeper.
    awake = ["/usr/bin/caffeinate", "-is", "-w", str(os.getpid())]
    subprocess.Popen(awake, stdout=subprocess.DEVNULL)
    print(json.dumps(offer), flush=True)
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # that was all it had to say to who started it
    quiet_library()
    at: Any = (src["tv"], CAST_PORT, None, None, None)  # its other names are not needed
    cast = pychromecast.get_chromecast_from_host(at)
    cast.wait(30)
    if relay and src.get("early"):
        threading.Thread(target=relay.warm_up, args=(src["url"],), daemon=True).start()
    vigil = Vigil(src, offer, server, cast)
    while True:
        time.sleep(1)
        vigil.look()


def serve(src: Source) -> tuple[file_server.Server, Relay | None, dict]:
    """The web server for one video, and what the TV is offered: {video, type, subs}."""
    base = f"/{secrets.token_urlsafe(16)}/"
    files: file_server.Files = {}
    relay = None
    if src.get("file"):
        video = Path(src["file"])
        path, kind = f"{base}{quote(video.name)}", MIME[video.suffix.lower()]
        files[path] = (video, kind)
    else:
        relay = Relay(base, src["url"], src["headers"], tape=bool(src.get("tape")))
        kind = src["type"]
        path = relay.path("p" if src["kind"] == "hls" else "f", src["url"])
    subs = []
    for n, track in enumerate(src.get("tracks") or []):
        name = f"{base}subs-{n}.vtt"
        files[name] = (subtitles.to_vtt(track["file"], src.get("file")), "text/vtt")
        code = tracks.code_of(track["lang"])
        subs.append({"url": name, "label": track["label"], "lang": code})
    server = file_server.make_server(src["ip"], src["tv"], files, relay)
    at = f"http://{src['ip']}:{server.server_port}"
    offer = {"video": at + path, "type": kind, "subs": [{**s, "url": at + s["url"]} for s in subs]}
    return server, relay, offer


class Vigil:
    """Watches one video on the TV, a look every second, and mends what breaks."""

    def __init__(self, src: Source, offer: dict, server: file_server.Server, cast):
        self.src, self.offer, self.server, self.cast = src, offer, server, cast
        self.place = src.get("file") or src["page"]  # what its position is remembered under
        self.at = src.get("at") or 0
        self.told: tuple[str, str | None] | None = None  # what the player said last
        self.mended: list[float] = []
        self.started = time.time() + src.get("early", 0)
        self.last_ours = self.saved = self.moved = self.started

    def look(self) -> None:
        status, now = self.cast.media_controller.status, time.time()
        ours = status.content_id == self.offer["video"]
        self.note(status if ours else None, now)
        if ours and status.player_state != "IDLE":
            self.follow(status, now)
        elif ours and status.idle_reason == "FINISHED":
            self.finish()
        broke = self.trouble(status, now) if ours else None
        if broke and self.may_mend(now):
            self.mend(broke, now)
        self.leave_when_done(now)

    @property
    def connected(self) -> bool:
        return self.cast.socket_client.is_connected

    def note(self, status, now: float) -> None:
        """Writes down what the player says, whenever that changes."""
        told = (status.player_state, status.idle_reason) if status else ("gone", None)
        if told != self.told and now - self.started > 10:
            why = f" ({told[1].lower()})" if told[1] else ""
            line = "connected" if self.connected else "TV connection down"
            journal.event("player", f"{told[0].lower()}{why} at {clock(self.at)}, {line}")
        self.told = told

    def follow(self, status, now: float) -> None:
        """It is on: where is it, and is it moving?"""
        self.last_ours = now
        playing = status.player_state == "PLAYING"
        place = int((status.adjusted_current_time if playing else status.current_time) or 0)
        if status.player_state != "BUFFERING" or abs(place - self.at) > 1:
            self.moved = now
        self.at = place or self.at
        settled = status.player_state in ("PLAYING", "PAUSED") and not self.src.get("live")
        if settled and now - self.saved > 5:
            self.saved = now
            progress.remember(self.place, self.at, status.duration)

    def finish(self) -> None:
        progress.remember(self.place, None, None)
        after = next_episode(Path(self.src["file"])) if self.src.get("file") else None
        if after and not self.src.get("once"):
            # `idle`: if someone has started something else by now, theirs stays on.
            play = [
                sys.executable,
                str(ROOT / "tv.py"),
                "play",
                "--if-rev",
                "idle",
                "--",
                str(after),
            ]
            subprocess.run(play, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        os._exit(0)

    def trouble(self, status, now: float) -> str | None:
        if status.player_state == "IDLE" and status.idle_reason == "ERROR":
            return "the player failed"
        if status.player_state == "BUFFERING" and now - self.moved > STUCK:
            return "stuck for 30 seconds"
        return None

    def may_mend(self, now: float) -> bool:
        self.mended = [t for t in self.mended if now - t < A_WHILE]
        lately = self.mended and now - self.mended[-1] <= 15
        loading = now - self.started <= 20
        return len(self.mended) < MENDS and self.connected and not lately and not loading

    def mend(self, broke: str, now: float) -> None:
        """Opens it again at the same second."""
        self.mended.append(now)
        self.moved = self.last_ours = now
        journal.event(
            "mended", f"{broke} at {clock(self.at)}: opened again, time {len(self.mended)}"
        )
        try:
            track = store.read("current.json", {}).get("track")  # they may have switched since
            on = [] if track is None else [track + 1]
            open_on(self.cast.media_controller, self.src, self.offer, self.at, on)
        except Exception as e:
            journal.event("mended", f"that failed: {type(e).__name__}")

    def leave_when_done(self, now: float) -> None:
        # A TV that still fetches the video is still showing it, whatever has become of the control connection. Without
        # one it may as well be paused, so that gets hours: leaving would break the film under the viewer.
        self.last_ours = max(self.last_ours, self.server.asked)
        patience = GONE if self.connected else UNHEARD
        if now - self.started > SETTLING and now - self.last_ours > patience:
            journal.event("player", f"the video left the TV at {clock(self.at)}")
            os._exit(0)
