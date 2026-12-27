# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV itself, over Google Cast."""

import json
import logging
import shlex
import socket
import subprocess
import sys
import threading
import time
from typing import Any

from .. import settings
from ..refusals import Refusal
from .tv import PLAYER, Snapshot, Source, container, rejected, stream_type

MEDIA_NAMESPACE = "urn:x-cast:com.google.cast.media"
PLAYER_APP = "CC1AD845"  # Google's own player, as the Cast protocol names it
STATES = {
    "PLAYING": "playing",
    "PAUSED": "paused",
    "BUFFERING": "buffering",
    "LOADING": "buffering",
}
LOADING = 30  # seconds the TV gets to start a video
LOG_LIMIT = 1_000_000


def quiet_library() -> None:
    logging.getLogger("pychromecast").setLevel(logging.CRITICAL + 1)


class CastTV:
    def __init__(self, wait: float = 8):
        import pychromecast

        quiet_library()
        self.name = settings.env("TV_NAME")
        if not self.name:
            raise Refusal("no_tv_chosen", "no TV has been chosen yet", next=["tv devices"])
        try:
            found, self.browser = pychromecast.get_listed_chromecasts(
                [self.name], tries=1, timeout=wait, discovery_timeout=wait
            )
        except OSError as e:
            problem = f"Network unavailable ({e.strerror})"
            raise Refusal("tv_unreachable", problem, next=["tv status"]) from e
        if not found:
            self.browser.stop_discovery()
            raise Refusal(
                "tv_unreachable",
                f'no TV named "{self.name}" answered',
                "Turn the TV on. If it is on, allow this app under System Settings > "
                "Privacy & Security > Local Network. TV_NAME sets the name.",
                ["tv status"],
            )
        self.cc: Any = found[0]
        try:
            self.cc.wait(wait)
        except Exception as e:
            raise Refusal(
                "tv_unreachable",
                f'"{self.name}" was found but did not connect',
                "Your TV's Cast receiver may still be waking up.",
                ["tv status"],
            ) from e
        self.mc: Any = self.cc.media_controller
        self.host = self.cc.cast_info.host
        self.refresh()

    def refresh(self) -> None:
        if MEDIA_NAMESPACE not in (self.cc.status.namespaces or []):
            return
        done = threading.Event()
        try:
            self.mc.update_status(callback_function=lambda *_: done.set())
            done.wait(5)
        except Exception:
            pass  # the app closed under us; what we know stands

    def snapshot(self) -> Snapshot:
        cast, media = self.cc.status, self.mc.status
        app = None if self.cc.is_idle or not cast.app_id else cast.display_name
        playing = STATES.get(media.player_state) if app else None
        state = playing or ("idle" if app in (None, PLAYER) else "other_app")
        out: Snapshot = {
            "state": state,
            "title": None,
            "url": None,
            "position": None,
            "duration": None,
            "volume": round((cast.volume_level or 0) * 100),
            "app": app,
            "rev": "idle",
        }
        if playing:
            out["title"] = media.title
            out["url"] = media.content_id
            out["position"] = int(media.adjusted_current_time or 0)
            out["duration"] = int(media.duration) if media.duration else None
        if state != "idle":
            session = (cast.session_id or "").replace("-", "")[:8]
            out["rev"] = f"{session:0>8}-{media.media_session_id or 0 if playing else 0}"
        return out

    def lan_ip(self) -> str:
        """This Mac's address, as the TV sees it."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((self.host, 9))
            return s.getsockname()[0]

    def keeper(self, src: Source) -> tuple[subprocess.Popen, dict]:
        """Start the process that serves one video to the TV, and say where it serves it. `early` in `src`: how many
        seconds before it is wanted."""
        path = settings.state_dir() / "server.log"
        log = open(path, "a" if path.exists() and path.stat().st_size < LOG_LIMIT else "w")
        server = subprocess.Popen(
            [sys.executable, str(settings.ROOT / "tv.py"), "__serve"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            start_new_session=True,
            text=True,
        )
        assert server.stdin and server.stdout
        # By pipe: headers can hold a login, and a command line can be read by any program.
        server.stdin.write(json.dumps({**src, "tv": self.host, "ip": self.lan_ip()}))
        server.stdin.close()
        urls = json.loads(server.stdout.readline() or "null")
        if not urls:
            look = [f"cat {shlex.quote(log.name)}"]
            raise Refusal("internal", "Local media server failed to start", next=look)
        return server, urls

    def load(self, src: Source, kept: Any = None) -> str:
        """Tell the TV to open the video, and return its URL once it is really playing. `kept`: a keeper started
        early."""
        server, urls = kept or self.keeper(src)
        failed = threading.Event()

        class Listener:
            def new_media_status(self, status) -> None:
                pass

            def load_media_failed(self, queue_item_id, error_code) -> None:
                failed.set()

        self.mc.register_status_listener(Listener())
        try:
            self.open_player()
            self.mc.play_media(
                urls["video"],
                urls["type"],
                title=src["title"],
                current_time=src["at"] or None,
                stream_type=stream_type(src),
                subtitles=urls["subs"],
                media_info=container(src),
            )
            deadline = time.time() + LOADING
            while time.time() < deadline:
                s = self.mc.status
                ours = s.content_id == urls["video"]
                if failed.is_set() or (ours and s.idle_reason == "ERROR"):
                    problem = "Your TV couldn't play this file"
                    raise Refusal("tv_rejected", problem, *rejected(src), changed="partial")
                if ours and s.player_state == "PLAYING":
                    return urls["video"]
                time.sleep(0.1)
            raise Refusal(
                "unknown_outcome",
                "TV didn't start playback within 30 seconds",
                "It may still be buffering.",
                ["tv status"],
                changed="unknown",
            )
        except Refusal as r:
            if r.code == "tv_rejected":
                server.terminate()
            raise
        except BaseException:
            server.terminate()
            raise

    def open_player(self) -> None:
        # With another app in front (YouTube, say), a request to play would go to that app and be ignored.
        if self.cc.app_id != PLAYER_APP:
            self.cc.start_app(PLAYER_APP)

    def show(self, url: str, title: str) -> None:
        """One picture. It goes quicker than a video: nothing has to be prepared."""
        self.open_player()
        self.mc.play_media(url, "image/jpeg", title=title, stream_type="NONE")

    def do(self, action: str, value: Any = None) -> None:
        actions = {
            "pause": self.mc.pause,
            "resume": self.mc.play,
            "stop": self.cc.quit_app,
            "seek": lambda: self.seek(value),
            "volume": lambda: self.cc.set_volume(value / 100),
            "mute": lambda: self.cc.set_volume_muted(value),
            "subs": lambda: (
                self.mc.enable_subtitle(1) if value == "on" else self.mc.disable_subtitle()
            ),
        }
        actions[action]()

    def muted(self) -> bool:
        return bool(self.cc.status.volume_muted)

    def seek(self, to: int) -> None:
        # The library's own seek always starts a paused video.
        paused = self.mc.status.player_state == "PAUSED"
        self.mc.send_message(
            {
                "type": "SEEK",
                "currentTime": to,
                "resumeState": "PLAYBACK_PAUSE" if paused else "PLAYBACK_START",
                "mediaSessionId": self.mc.status.media_session_id,
            },
            inc_session_id=True,
        )

    def close(self) -> None:
        self.browser.stop_discovery()
