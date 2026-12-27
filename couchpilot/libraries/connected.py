# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""All the libraries that are connected, asked as one. One that is asleep holds up nobody."""

import hashlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlsplit

from .. import journal, settings
from ..refusals import Refusal
from .archive import Archive
from .common import Library, servers
from .jellyfin import Jellyfin
from .plex import Plex
from .request import ask

KINDS: dict[str, Callable[[dict], Library]] = {"jellyfin": Jellyfin, "plex": Plex}
TRACKS_KEPT = 20


def libraries() -> list[Library]:
    own = [KINDS[s["kind"]](s) for s in servers().values() if s.get("kind") in KINDS]
    return own + ([Archive()] if archive_is_on() else [])


def archive_is_on() -> bool:
    return servers().get("archive") != {"off": True}


def library_of(ref: str) -> tuple[Library, str]:
    """The library a ref belongs to, and what the thing is called there."""
    kind, first, *rest = ref.split(":")
    if kind == "archive":
        return Archive(), first
    server = servers().get(first)
    if not server or server["kind"] != kind or not rest:
        raise Refusal("not_found", "Media library disconnected")
    return KINDS[kind](server), rest[0]


def ask_each(job: Callable[[Library], Any]) -> list[tuple[Library, Any, str | None]]:
    """Asks all libraries at once: each with its answer, or what was wrong."""

    def one(library: Library) -> tuple[Library, Any, str | None]:
        try:
            return library, job(library), None
        except Refusal as r:
            return library, None, f"{library.name}: {r.message}"
        except Exception as e:
            return library, None, f"{library.name}: {type(e).__name__}"

    every = libraries()
    if not every:
        return []
    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(one, every))


def search(words: str) -> list[dict]:
    answers = ask_each(lambda library: library.search(words))
    return [item for _, found, _ in answers for item in found or []][:30]


def shelf() -> dict:
    """What to carry on with, and what is new, library by library."""
    rows, begun, trouble = [], [], []
    for library, got, why in ask_each(lambda library: library.shelf()):
        if why:
            trouble.append(why)
            continue
        begun += got[0]
        if got[1]:
            free = isinstance(library, Archive)
            name = "Classics, Free for Everyone" if free else f"New on {library.name}"
            rows.append({"name": name, "items": got[1]})
    return {"on": begun[:16], "rows": rows, "trouble": trouble}


def stream(ref: str) -> dict:
    """A cast.tv.Stream, with `at`: the library knows where they are, whatever they watched it on last."""
    library, id_ = library_of(ref)
    found = library.stream(id_)
    return {
        "url": found["url"],
        "headers": found["headers"],
        "title": found["title"],
        "page": found["ref"],
        "at": found.get("position") or 0,
        "duration": found.get("duration"),
        "words": fetch_subtitles(found) if found.get("words") else None,
    }


def fetch_subtitles(found: dict) -> str | None:
    """Kept as a file, since the keeper that serves them has no key to the library."""
    folder = settings.state_dir()
    name = hashlib.sha256(found["ref"].encode()).hexdigest()[:10]
    file = folder / f"words-{name}{'.vtt' if '.vtt' in found['words'] else '.srt'}"
    try:
        file.write_bytes(ask(found["words"], found["headers"], raw=True))
        fetched = True
    except (Refusal, OSError):
        fetched = False
    kept = sorted(folder.glob("words-*"), key=lambda f: f.stat().st_mtime)
    for old in kept[:-TRACKS_KEPT]:
        old.unlink(missing_ok=True)
    return str(file) if fetched else None


def progress(
    ref: str, at: float, duration: float | None, paused: bool = False, over: bool = False
) -> None:
    """Tells the library where they are, so that their other devices know."""
    try:
        library, id_ = library_of(ref)
        library.progress(id_, at, duration, paused, over)
    except Exception as e:
        why = getattr(e, "message", type(e).__name__)
        journal.event("library", f"could not note the place: {why}")


def listed() -> list[dict]:
    """The servers as the page shows them: without their keys."""
    return [
        {"id": id_, "kind": s["kind"], "name": s["name"], "url": urlsplit(s["url"]).hostname}
        for id_, s in servers().items()
        if s.get("kind")
    ]
