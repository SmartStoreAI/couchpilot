# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's own apps, and how to name something to the TV's shell."""

import re
from typing import NamedTuple

from .. import store
from ..words import UNSAFE


class App(NamedTuple):
    package: str
    search: str | None = None  # the address that searches in it


APPS = {
    "netflix": App("com.netflix.ninja", "https://www.netflix.com/search?q={}"),
    "youtube": App(
        "com.google.android.youtube.tv", "https://www.youtube.com/results?search_query={}"
    ),
    "disney": App("com.disney.disneyplus"),
    "prime": App("com.amazon.amazonvideo.livingroom"),
    "hulu": App("com.hulu.livingroomplus"),
    "max": App("com.wbd.stream"),
    "tubi": App("com.tubitv"),
    "plex": App("com.plexapp.android"),
    "jellyfin": App("org.jellyfin.androidtv"),
    "pluto": App("tv.pluto.android"),
    "retrocrush": App("com.dmr.retrocrush.tv"),
    "crunchyroll": App("com.crunchyroll.crunchyroid"),
}
USUAL = list(APPS)[:7]  # what most TVs have, for when this one cannot be asked
PAID = ("Netflix", "Disney+", "Prime Video", "Hulu", "Max", "Crunchyroll", "HIDIVE")
VIDEO = re.compile(
    r"https://(?:www\.|m\.)?(?:youtube\.com/watch\?(?:[^#\s]*&)?v=|youtu\.be/)([\w-]{11})(?:[&?#]\S*)?"
)


def short_name(package: str) -> str:
    """Our name for an app, or the last part of its own."""
    ours = next((name for name, app in APPS.items() if app.package == package), None)
    return ours or package.rsplit(".", 1)[-1]


def services() -> list[str] | None:
    """What they pay for, once they have said so; until then nobody knows."""
    return store.read("services.json", None)


def youtube(address: str | None) -> str | None:
    """A YouTube address as the TV's app takes it, or None when it is not one video."""
    m = VIDEO.fullmatch(address or "")
    return f"https://www.youtube.com/watch?v={m[1]}" if m else None


def quoted(words: str) -> str:
    """One word for the TV's own shell."""
    return "'" + UNSAFE.sub(" ", words)[:400].replace("'", "'\\''") + "'"


def open_command(package: str) -> str:
    return f"monkey -p {package} -c android.intent.category.LEANBACK_LAUNCHER 1"


def view_command(address: str, package: str) -> str:
    return f"am start -a android.intent.action.VIEW -d {quoted(address)} {package}"


def search_command(words: str) -> str:
    return f"am start -a android.search.action.GLOBAL_SEARCH --es query {quoted(words)}"
