# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Something to watch: files, libraries, titles, and the pictures that go with them."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ... import settings
from ...browser import search as site_search
from ...catalogue import anime, covers, icons, titles
from ...libraries import connected
from ...refusals import Refusal
from ...videos import files
from ..app import App
from ..pages import WEB
from ..routing import Reply, Request, get

A_DAY, A_MONTH = 86400, 2592000


def picture(data: bytes | None, keep: int, kind: str = "image/jpeg") -> Reply:
    if not data:
        return Reply(code=404)
    return Reply(data, kind=kind, headers={"Cache-Control": f"private, max-age={keep}"})


@get(r"/shot/([\w-]+\.jpg)")
def shot(app: App, request: Request, name: str) -> Reply:
    file = settings.state_dir() / "shots" / name
    return picture(file.read_bytes() if file.exists() else None, A_DAY)


@get(r"/cover/(party|captions|lineup|gallery|night|spudnik)\.webp")
def mission_cover(app: App, request: Request, name: str) -> Reply:
    return picture((WEB / f"covers/{name}.webp").read_bytes(), A_DAY, "image/webp")


@get(r"/icon/(\w+)\.jpg")
def app_icon(app: App, request: Request, name: str) -> Reply:
    return picture(icons.icon(name), A_MONTH)


@get(r"/art/([0-9a-f]{16})\.jpg")
def cover(app: App, request: Request, key: str) -> Reply:
    return picture(covers.art(key), A_MONTH)


@get("/api/videos")
def videos(app: App, request: Request) -> Any:
    return files.library(request.query("match"))


@get("/api/shelf")
def shelf(app: App, request: Request) -> Any:
    return {"items": app.couch.shelf.items()}


@get("/api/search")
def search(app: App, request: Request) -> Any:
    words = request.query("q").strip()[:80]
    with ThreadPoolExecutor(2) as pool:
        mine = pool.submit(connected.search, words) if len(words) > 1 else None
        known = pool.submit(titles.titles, words)
    return {"titles": known.result(), "mine": mine.result() if mine else []}


@get("/api/search/sites")
def search_sites(app: App, request: Request) -> Any:
    """The same words on every saved website. It takes some seconds, so the page asks for it by itself."""
    words = request.query("q").strip()[:80]
    if len(words) < 2:
        return {"found": [], "missed": [], "sites": 0}
    answers, slow = site_search.find(app.couch.finder, words)
    return {
        "found": [
            {"title": said, "url": url, "from": a.host, "maybe": not a.hits}
            for a in sorted(answers, key=lambda a: not a.hits)
            for said, url in (a.hits or a.maybe)[:3]
        ][:90],
        "missed": [{"host": a.host, "why": a.why} for a in answers if a.why]
        + [{"host": host, "why": "still searching"} for host in slow],
        "sites": len(answers) + len(slow),
    }


@get("/api/media")
def media(app: App, request: Request) -> Any:
    """What there is before anything has been typed. Without the internet, their own libraries are still there."""
    with ThreadPoolExecutor(2) as pool:
        mine, popular = pool.submit(connected.shelf), pool.submit(anime.rows)
    try:
        rows = popular.result()
    except (Refusal, KeyError, TypeError):
        rows = []
    return {**mine.result(), "anime": rows}
