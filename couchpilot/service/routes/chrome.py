# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The door the browsers knock on, our own (`own=1`) and Chrome's extension: jobs for them, and videos from them."""

import base64
import re
from typing import Any
from urllib.parse import urlsplit

from ...browser.sites import add_site, remove_site, saved_site, set_signed_in
from ...cast import player
from ...refusals import Refusal
from ...videos import tracks
from ...words import UNSAFE
from ..app import App
from ..routing import Reply, Request, get, post


@get("/api/bridge")
def next_job(app: App, request: Request) -> Any:
    return app.couch.bridge.next(ours(request))


def ours(request: Request) -> bool:
    return request.query("own") == "1"


@post("/api/bridge")
def job_done(app: App, request: Request) -> Any:
    said = request.said
    if "signed_in" in said:  # the person closed the sign-in window
        set_signed_in(str(said.get("host")), said["signed_in"] is True)
        app.couch.bridge.person_done(str(said.get("host")), True)
    if (
        "passed" in said
    ):  # the window for a site's check is closed: by itself after it, or by the person
        app.couch.bridge.person_done(str(said.get("host")), said["passed"] is True)
    app.couch.bridge.done(said, ours(request))
    return {}


@get("/api/check")
def see_check(app: App, request: Request) -> Reply:
    """The window in which a site checks for a person, as it looks now."""
    waits = app.couch.on_mac
    seen = app.couch.bridge.for_ours("peek", host=waits["host"], timeout=8) if waits else {}
    if not seen.get("jpeg"):
        return Reply(code=404)
    return Reply(base64.b64decode(seen["jpeg"]), kind="image/jpeg")


@post("/api/check")
def touch_check(app: App, request: Request) -> Any:
    """The person's own finger on that picture: `x` and `y` are parts of its width and height."""
    said, waits = request.said, app.couch.on_mac
    if not waits:
        raise Refusal("nothing", "That check is over")
    if said.get("leave") is True:
        return app.couch.bridge.for_ours("leave", host=waits["host"])
    x, y = said.get("x"), said.get("y")
    if not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in (x, y)):
        raise Refusal("invalid_value", "x and y are from 0 to 1")
    return app.couch.bridge.for_ours("tap", host=waits["host"], x=x, y=y)


@post("/api/inspect")
def inspect(app: App, request: Request) -> Any:
    """What the streams on a page are, so that the button can offer the right one."""
    return app.couch.playback.inspect(request.said.get("streams") or [])


@post("/api/page")
def play_page(app: App, request: Request) -> Any:
    """Play on TV was pressed on a page whose video Chrome sees no address of."""
    said = request.said
    url, at = str(said.get("url") or ""), said.get("at")
    new = not saved_site(url)
    if new:
        add_site(url)  # it is the person's own press, on a page they have open
    at = at if isinstance(at, (int, float)) else None
    host = urlsplit(url).hostname or ""
    try:
        done = app.couch.playback.play_seen(url, said.get("title"), at)
    except Refusal:
        if new:  # nothing came of it, so nothing is kept
            remove_site(host.removeprefix("www."))
        raise
    return {**done, "said": f"Playing on TV. {host} is now in your websites."} if new else done


@post("/api/stream")
def play_stream(app: App, request: Request) -> Any:
    """Play on TV was pressed: this stream, with the headers its site expects."""
    said = request.said
    url, headers, page = said.get("url"), said.get("headers") or {}, said.get("page")
    if isinstance(page, str) and saved_site(page):
        stream = {"url": url, "headers": headers, "title": said.get("title"), "page": page}
        app.couch.playback.keep_stream(page, stream)
    if not isinstance(url, str) or not re.match(r"https?://", url):
        raise Refusal("invalid_value", "url is a web address")
    one_line = {str(k): str(v) for k, v in headers.items() if not re.search(r"[\r\n]", f"{k}{v}")}
    title = UNSAFE.sub("", str(said.get("title") or ""))[:200]
    at = said.get("at")
    opts = {"at": int(at)} if isinstance(at, (int, float)) and at > 5 else {}
    words = [w for w in said.get("words") or [] if isinstance(w, dict)]
    stream = {"headers": one_line, "title": title, "page": page, "tracks": tracks.ready(words)}
    return player.change("play", opts, url, app.link.get(), stream)
