# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The picture behind the phone's controls: a small frame of the video that was sent."""

import subprocess
import threading
import time

from .agent import senses
from .cast.player import State
from .refusals import Refusal

FRESH = 10  # seconds one is kept
SMALL = ["-frames:v", "1", "-vf", "scale=780:-2", "-q:v", "5", "-f", "mjpeg", "-"]


class Backdrop:
    """One is made at a time and kept a while, however many phones ask."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.made, self.of = 0.0, ""
        self.picture: bytes | None = None

    def still(self, s: State) -> bytes | None:
        """None when nothing of ours is on, or it cannot be read just now."""
        src = senses.source(s) if s["position"] is not None else None
        if not src:
            return None
        with self.lock:
            if self.of != src or time.monotonic() - self.made > FRESH:
                try:
                    self.picture = senses.media(SMALL, src, s["position"] or 0, timeout=12)
                except (Refusal, subprocess.TimeoutExpired):
                    self.picture = None
                self.made, self.of = time.monotonic(), src
            return self.picture
