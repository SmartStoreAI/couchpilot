# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Waiting for the person to say yes on their server's own page."""

import secrets
import time

from ..refusals import Refusal
from . import jellyfin, plex

waiting: dict[str, dict] = {}  # sign-ins under way: only in memory


def begin_jellyfin(typed: str) -> dict:
    under_way, code = jellyfin.begin(typed)
    return {"wait": wait_for("jellyfin", under_way, minutes=10), "code": code}


def begin_plex() -> dict:
    under_way, page = plex.begin()
    return {"wait": wait_for("plex", under_way, minutes=15), "open": page}


def wait_for(kind: str, under_way: dict, minutes: int) -> str:
    id_ = secrets.token_hex(6)
    waiting[id_] = {**under_way, "kind": kind, "until": time.time() + minutes * 60}
    return id_


def agreed(id_: str) -> bool:
    """Has the person said yes yet?"""
    under_way = waiting.get(id_)
    if not under_way or time.time() > under_way["until"]:
        waiting.pop(id_, None)
        raise Refusal("not_found", "Connection timed out. Please try again.")
    server = jellyfin if under_way["kind"] == "jellyfin" else plex
    if not server.agreed(under_way):
        return False
    waiting.pop(id_, None)
    return True
