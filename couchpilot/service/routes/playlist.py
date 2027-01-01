# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The playlist, for the phones and Chrome's button. Every change is answered with the whole of it."""

from typing import Any

from ...browser.sites import add_site, saved_site
from ...cast import player
from ...missions.playlist import from_link
from ...refusals import Refusal
from ..app import App
from ..routing import Request, get, post


@get("/api/playlist")
def see(app: App, request: Request) -> Any:
    return app.couch.lineup.view()


@post("/api/playlist")
def change(app: App, request: Request) -> Any:
    line, said, told, undo = app.couch.lineup, request.said, "", None
    match said.get("do"):
        case "add":
            items = said.get("items")
            if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
                raise Refusal("invalid_value", "items is a list")
            told = added(line.add(items, said.get("soon") is True))
        case "link":
            told = added(line.add(from_link(app.couch, str(said.get("link") or ""))))
        case "page":  # Chrome's button, on a page the person has open
            url = str(said.get("url") or "")
            if not saved_site(url):
                add_site(url)
            told = added(line.add([{"url": url, "title": said.get("title")}]))
        case "rest":
            told = added(line.add(app.couch.playback.rest_of_show()))
        case "go":
            line.go(str(said.get("id")))
        case "resume":
            line.resume()
        case "drop":
            undo = line.drop(str(said.get("id")))
            told = "Removed"
        case "move":
            after = said.get("after")
            line.move(str(said.get("id")), str(after) if after else None)
        case "shuffle":
            undo = line.shuffle()
            told = "Shuffled"
        case "repeat":
            line.repeat(said.get("on") is True)
        case "clear":
            undo = line.clear()
            told = "Cleared"
        case "undo":
            line.undo(str(said.get("token")))
        case "save":
            line.save(str(said.get("name") or ""))
            told = "Saved"
        case "load":
            undo = line.load(str(said.get("id")))
        case "forget":
            line.forget(str(said.get("id")))
        case "pause":
            line.pause()
            app.couch.watcher.carried = player.current().get("url")  # nor the next episode
        case _:
            raise Refusal("invalid_value", "The playlist can't do that")
    return {**line.view(), "said": told, "undo": undo}


def added(count: int) -> str:
    return "Added to playlist" if count == 1 else f"{count} videos added to playlist"
