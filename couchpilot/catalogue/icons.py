# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The icons of the TV's apps, fetched from the App Store once and kept."""

import re

from .. import settings
from . import web

STORE = {  # their numbers there
    "netflix": 363590051,
    "youtube": 544007664,
    "disney": 1446075923,
    "prime": 545519333,
    "hulu": 376510438,
    "max": 1666653815,
    "tubi": 886445756,
    "plex": 383457673,
    "jellyfin": 1480192618,
    "pluto": 751712884,
    "retrocrush": 1501740207,
    "crunchyroll": 329913454,
}
LIMIT = 2_000_000


def icon(app: str) -> bytes | None:
    if app not in STORE:
        return None
    kept = settings.state_dir() / "icons" / f"{app}.jpg"
    if not kept.exists():
        kept.parent.mkdir(exist_ok=True)
        try:
            found = web.answer(f"https://itunes.apple.com/lookup?id={STORE[app]}")
            art = found["results"][0]["artworkUrl100"]
            if not re.match(r"https://[\w.-]+\.mzstatic\.com/", art):
                return None
            with web.visit(art.replace("100x100bb", "256x256bb")) as r:
                kept.write_bytes(r.read(LIMIT))
        except (OSError, ValueError, LookupError):
            return None
    return kept.read_bytes()
