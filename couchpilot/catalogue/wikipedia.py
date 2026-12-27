# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Asking the encyclopedia, which wants few requests at a time and says when it has had enough."""

import threading
import time
import urllib.error
from typing import Any

from . import web

SEARCH = "https://en.wikipedia.org/w/rest.php/v1/search/title?limit=10&q="
SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"  # where a film keeps its poster
GAP = 0.12  # seconds between two requests


class Turn:
    """One request at a time, and a moment after the last one."""

    def __init__(self) -> None:
        self.lock, self.last = threading.Lock(), 0.0

    def __enter__(self) -> None:
        self.lock.acquire()
        self.rest()

    def __exit__(self, *_) -> None:
        self.last = time.monotonic()
        self.lock.release()

    def rest(self) -> None:
        time.sleep(max(0, self.last + GAP - time.monotonic()))


turn = Turn()


def ask(url: str) -> Any:
    with turn:
        try:
            return web.answer(url)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(min(4, int(e.headers.get("Retry-After") or 2)))
        return web.answer(url)
