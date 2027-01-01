# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What is on: the state every phone asks for once a second, and the buttons under it."""

import time
from typing import Any

from ... import doctor, journal, settings
from ...browser.sites import next_page, saved_site
from ...cast import player
from ...refusals import Refusal
from ...sending import mirror, sender
from ..app import App
from ..routing import Reply, Request, get, post

NEWS = 60  # seconds the others are told of a new device
BROKEN = 3600  # and that a video stopped


@get("/api/state")
def state(app: App, request: Request) -> Any:
    couch, news = app.couch, app.doors.news
    # The remote works over its own connection, so the page stays useful while Cast cannot be reached.
    tv = app.link.ready()
    mine = (request.device or {}).get("name")
    fresh = news and time.time() - news["at"] < NEWS and news["name"] != mine
    broke = couch.broke
    if broke and time.time() - broke["when"] > BROKEN:
        broke = None
    return {
        "tv": on_tv(app, tv) if tv else None,
        "name": settings.env("TV_NAME"),
        "asks": couch.questions.for_the_front(),
        "on_mac": couch.on_mac,
        "broke": broke and {k: broke[k] for k in ("title", "position")},
        "remote": couch.clicker.status(),
        "deck": couch.deck.view(tv.snapshot()["url"]) if tv else None,
        "missions": {
            "captions": couch.captions.on,
            "gallery": couch.gallery.view(),
            "lineup": couch.lineup.brief(),
            "night": couch.night.view(),
            "party": couch.party.on,
        },
        "joined": fresh and news,
        "timer": couch.timer.minutes_left(),
    }


@get("/api/still")
def still(app: App, request: Request) -> Reply:
    """The film as it is now, for behind the controls."""
    frame = app.couch.backdrop.still(app.couch.state())
    return Reply(frame, kind="image/jpeg") if frame else Reply(code=404)


def on_tv(app: App, tv: Any) -> dict:
    now = player.view(tv)
    after = next_page(now["page"]) if now["page"] else None
    listed = app.couch.playback.keeps_to_itself(now["page"])  # then the page has a list
    line = app.couch.lineup
    waiting = line.on and line.coming()
    more = bool(waiting or now["file"] or listed or (after and saved_site(after)))
    return {**now, "muted": tv.muted(), "next": more}


@post("/api/do")
def do(app: App, request: Request) -> Any:
    return app.couch.do(request.said.get("args"))


@post("/api/volume")
def volume(app: App, request: Request) -> Any:
    # A finger on the bar sends many of these: each is one short message, with nothing read back.
    said = request.said
    if not any(isinstance(said.get(k), (int, float)) for k in ("level", "step", "mute")):
        raise Refusal("invalid_value", "level is 0 to 100")
    app.couch.loudness(said.get("level"), said.get("step"), said.get("mute"))
    return {}


@post("/api/open")
def open_(app: App, request: Request) -> Any:
    said = request.said
    if said.get("app"):
        app.couch.launch(str(said["app"]), said.get("video"))
        return {}
    return app.couch.playback.start(said.get("title"), said.get("url"), said.get("file"))


@post("/api/carry")
def carry(app: App, request: Request) -> Any:
    """The card that says a video stopped: resume it, or put the card away."""
    if request.said.get("on") is True:
        return {"said": doctor.repair(app.couch, "carry_on")}
    app.couch.broke = None
    return {}


# ---------- from the Mac ----------


@post("/api/send")
def send(app: App, request: Request) -> Any:
    try:
        said = send_page(app, request.said) if request.said.get("url") else sender.send(app.couch)
    except Refusal as r:
        journal.event("send", f"it did not go: {r.message}")
        raise
    journal.event("send", said)
    return {"said": said}


def send_page(app: App, page: dict) -> str:
    """The page Chrome's button was pressed on."""
    at = page.get("at")
    start = at if isinstance(at, (int, float)) else 0
    said = sender.send_address(app.couch, str(page["url"]), start)
    if not said:
        problem = "That page isn't a title your TV's apps can open"
        raise Refusal("not_found", problem, "Open the video or title itself first.")
    return said


@post("/api/mirror")
def mirror_screen(app: App, request: Request) -> Any:
    return {"said": mirror.screen("toggle")}


@post("/api/deck")
def deck(app: App, request: Request) -> Any:
    said, slides = request.said, app.couch.deck
    if "step" in said:
        slides.step(1 if said["step"] == 1 else -1)
    elif isinstance(said.get("auto"), (int, float)):
        slides.play(said["auto"])
    elif said.get("stop"):
        slides.stop()
    return {}
