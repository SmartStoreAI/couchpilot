# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""A JSON file standing in for the TV, so that tests and trials never touch a real one. TV_FAKE names it."""

import json
import os
from pathlib import Path
from typing import Any

from ..refusals import Refusal
from .tv import PLAYER, Snapshot, Source, rejected

BLANK = {
    "state": "idle",
    "title": None,
    "url": None,
    "position": None,
    "duration": None,
    "volume": 20,
    "app": None,
    "rev": "idle",
    "loads": 0,
}
OURS = ("loads", "subs", "muted")  # in the file, but not something a TV tells


class StandInTV:
    host = "127.0.0.1"

    def __init__(self, wait: float = 0):
        self.path = Path(os.environ["TV_FAKE"])
        if self.path.name == "unreachable":
            problem = 'no TV named "fake" answered'
            raise Refusal("tv_unreachable", problem, "Make sure your TV is on.", ["tv status"])
        self.s = json.loads(self.path.read_text()) if self.path.exists() else dict(BLANK)

    def refresh(self) -> None:
        pass

    def close(self) -> None:
        pass

    def lan_ip(self) -> str:
        return self.host

    def snapshot(self) -> Snapshot:
        return {k: v for k, v in self.s.items() if k not in OURS}  # type: ignore[return-value]

    def save(self, **changes: Any) -> None:
        self.s |= changes
        self.path.write_text(json.dumps(self.s))

    def put_on(self, **what: Any) -> None:
        n = self.s["loads"] + 1
        self.save(**what, app=PLAYER, rev=f"fa4e0000-{n}", loads=n)

    def load(self, src: Source, kept: Any = None) -> str:
        if "rejected" in src["title"]:
            problem = "Your TV couldn't play this file"
            raise Refusal("tv_rejected", problem, *rejected(src), changed="partial")
        self.put_on(
            state="playing",
            title=src["title"],
            url=f"fake://{self.s['loads'] + 1}",
            position=src["at"] or 0,
            duration=src["duration"],
            subs=src["subs"],
        )
        return self.s["url"]

    def show(self, url: str, title: str) -> None:
        self.put_on(state="paused", title=title, url=url, position=0, duration=None)

    def do(self, action: str, value: Any = None) -> None:
        if action == "stop":
            self.save(**{k: v for k, v in BLANK.items() if k not in ("volume", "loads")})
            return
        change = {
            "pause": {"state": "paused"},
            "resume": {"state": "playing"},
            "seek": {"position": value},
            "volume": {"volume": value},
            "mute": {"muted": value},
            "subs": {"subs": value},
        }
        self.save(**change[action])

    def muted(self) -> bool:
        return bool(self.s.get("muted"))
