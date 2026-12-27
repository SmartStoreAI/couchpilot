# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The door the browsers knock on, our own (`own=1`) and Chrome's extension: jobs for them, and videos from them."""

import re
from typing import Any

from ...browser.sites import saved_site, set_signed_in
from ...cast import player
from ...refusals import Refusal
from ...words import UNSAFE
from ..app import App
from ..routing import Request, get, post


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


@post("/api/inspect")
def inspect(app: App, request: Request) -> Any:
    """What the streams on a page are, so that the button can offer the right one."""
    return app.couch.playback.inspect(request.said.get("streams") or [])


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
    stream = {"headers": one_line, "title": title, "page": page}
    return player.change("play", opts, url, app.link.get(), stream)
