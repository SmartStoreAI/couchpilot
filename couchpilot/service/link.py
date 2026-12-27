# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The one TV connection the service keeps open, so that buttons answer at once."""

import threading
import time
from typing import Any

from .. import settings
from ..cast import devices
from ..cast.stand_in import StandInTV
from ..control import power


class Link:
    """The TV, reopened when the connection drops or another TV is chosen."""

    def __init__(self) -> None:
        self.tv: Any = None
        self.lock = threading.Lock()

    def get(self) -> Any:
        if settings.stand_in():
            return StandInTV()
        with self.lock:
            if self.tv and not self.is_good(self.tv):
                old, self.tv = self.tv, None
                try:
                    old.close()
                    old.cc.disconnect(timeout=1)
                except Exception:
                    pass  # it was broken already
            if not self.tv:
                self.tv = devices.connect()
            return self.tv

    def is_good(self, tv: Any) -> bool:
        return tv.cc.socket_client.is_connected and tv.name == settings.env("TV_NAME")

    def ready(self) -> Any:
        """The TV if it is there this moment. Never waits: `keep` does the connecting."""
        if settings.stand_in():
            return StandInTV()
        tv = self.tv
        return tv if tv and self.is_good(tv) else None

    def keep(self) -> None:
        """For as long as the service runs."""
        noted = 0.0
        while True:
            try:
                tv = self.get()
                if time.time() - noted > 900 and hasattr(tv, "cc"):
                    noted = time.time()
                    power.remember(tv.host)
            except Exception:
                pass  # it is off, or not chosen yet
            time.sleep(5)
