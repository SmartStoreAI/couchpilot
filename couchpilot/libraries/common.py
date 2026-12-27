# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What every library of films has in common: names of ours for what is in it, and where its key is kept.

Everything in a library has a short name of ours, a ref, such as `jellyfin:1a2b:9f3c`: the kind, which server, and its
name there. It stands wherever a page's address would, and only this package knows how to turn one into a stream. The
keys to a server stay in a file only this user can read; they never reach a phone, the TV or the couch agent.
"""

import os
import re
import secrets
from collections.abc import Callable, Iterable
from typing import Any, Protocol

from .. import settings, store

REF = re.compile(r"(jellyfin|plex|archive):[\w.-]+(?::[\w.-]+)?")
SERVERS = "libraries.json"
# What a Google TV plays as it is.
BOXES = {"mp4", "m4v", "mov", "mkv", "matroska", "webm"}
VIDEO = {"h264", "hevc", "vp8", "vp9", "av1"}
SOUND = {"aac", "mp3", "ac3", "eac3", "opus", "vorbis", "flac"}

AFTER: dict[str, str | None] = {}  # the next episode of a ref, once its library has said


class Library(Protocol):
    """What Jellyfin, Plex and the Internet Archive all do. An item is {ref, title, about, kind, from, position,
    duration, art}, which is also what the page draws."""

    name: str

    def search(self, words: str) -> list[dict]: ...
    def shelf(self) -> tuple[list[dict], list[dict]]:
        """What was left part-way, and what is new."""
        ...

    def stream(self, id_: str) -> dict:
        """An item with its url, headers and words (subtitles). A show means the episode they are at."""
        ...

    def progress(self, id_: str, at: float, duration: float | None, paused: bool, over: bool): ...


def is_ref(x: str | None) -> bool:
    return bool(REF.fullmatch(x or ""))


def servers() -> dict[str, dict]:
    return store.read(SERVERS, {})


def save(change: Callable[[dict], dict]) -> None:
    store.update(SERVERS, {}, change)
    os.chmod(settings.state_dir() / SERVERS, 0o600)


def short_id(id_: str) -> str:
    """A server's own id, as part of a ref."""
    return re.sub(r"\W", "", id_)[:12]


def me() -> str:
    """One lasting name for this Mac, as both servers ask for."""
    known = store.read("client.json", {})
    if not known:
        known = {"id": secrets.token_hex(12)}
        store.write("client.json", known)
    return known["id"]


def fits(box: str | None, video: str | None, sounds: list) -> bool:
    """Can the TV play the file as it is? Container, picture and sound all have to agree."""
    boxes = set(re.split(r"\W+", (box or "").lower()))
    heard = not sounds or (sounds[0] or "").lower() in SOUND
    return bool(boxes & BOXES) and (video or "").lower() in VIDEO and heard


def numbered(season: Any, episode: Any) -> str:
    return f"S{season} E{episode}" if season is not None and episode is not None else ""


def listing(parts: Iterable[Any]) -> str:
    """The parts that are there, with commas: "1959, film"."""
    return ", ".join(str(part) for part in parts if part)
