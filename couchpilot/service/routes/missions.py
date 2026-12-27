# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Spudnik's missions, and Movie Night, where guests have a vote and nothing else."""

import time
from typing import Any

from ...refusals import Refusal
from ..app import App
from ..routing import Request, get, post


@post("/api/mission")
def mission(app: App, request: Request) -> Any:
    couch, said = app.couch, request.said
    on = said.get("on") is True
    match said.get("name"):
        case "captions":
            couch.captions.start(said.get("language")) if on else couch.captions.stop()
        case "gallery":
            couch.gallery.start() if on else couch.gallery.stop()
        case "night":
            couch.night.set(**{k: said.get(k) for k in ("on", "from", "to", "ceiling")})
        case "lineup":
            if said.get("stop"):
                couch.lineup.stop()
            elif "drop" in said:
                couch.lineup.drop(int(said["drop"]))
            else:
                couch.lineup.go(int(said["go"]))
        case _:
            raise Refusal("invalid_value", "Mission not found")
    return {}


@get("/api/captions")
def captions(app: App, request: Request) -> Any:
    at = app.couch.state()["position"]
    app.couch.captions.watched = time.time()
    return {"position": at, **app.couch.captions.view(at)}


@get("/api/party")
def party(app: App, request: Request) -> Any:
    quips = app.couch.gallery.view()["quips"][-6:]
    return {**app.couch.party.view(request.guest), "quips": quips}


@get("/api/party/code")
def party_code(app: App, request: Request) -> Any:
    return {"code": app.couch.party.code}


@post("/api/party")
def change_party(app: App, request: Request) -> Any:
    party, said = app.couch.party, request.said
    if request.guest:
        if isinstance(said.get("n"), int):
            party.vote(request.guest, int(said["n"]), said.get("yes") is True)
        if "mood" in said:
            party.mood(request.guest, said["mood"])
    if request.is_host():
        if said.get("begin"):
            party.begin()
        if said.get("end"):
            party.end()
        if said.get("deal"):
            party.fetch()
        if said.get("away"):
            party.send_home(str(said["away"]))
        if said.get("play") and party.winner is not None:
            party.play_winner()
    return party.view(request.guest)
