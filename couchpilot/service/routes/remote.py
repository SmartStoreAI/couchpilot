# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's remote: keys, typing, its apps, pairing with it, and which TV it is."""

from typing import Any

from ...cast import devices
from ...control import power
from ...refusals import Refusal
from ..app import App
from ..routing import Request, get, post


def not_volume(key: object) -> None:
    """How loud it may get is decided in Couch.loudness, so the TV's own volume keys are no way round it."""
    if str(key).startswith("volume"):
        raise Refusal("invalid_value", "Use the volume controls instead")


@post("/api/keys")
def keys(app: App, request: Request) -> Any:
    pressed = request.said.get("keys")
    if not isinstance(pressed, list):
        raise Refusal("invalid_value", "keys is a list")
    for key in pressed:
        not_volume(key)
    app.couch.clicker.keys([str(key) for key in pressed][:8])
    return {}


@post("/api/hold")
def hold(app: App, request: Request) -> Any:
    key = request.said.get("key")
    not_volume(key)
    app.couch.clicker.hold(str(key), request.said.get("down") is True)
    return {}


@post("/api/text")
def text(app: App, request: Request) -> Any:
    app.couch.clicker.text(str(request.said.get("text") or "")[:300])
    return {}


@post("/api/link")
def pair_remote(app: App, request: Request) -> Any:
    said, clicker = request.said, app.couch.clicker
    if said.get("start"):
        clicker.pair_start()
    else:
        clicker.pair_finish(str(said.get("code") or "")[:12])
    return {}


@post("/api/wake")
def wake(app: App, request: Request) -> Any:
    return {"on": power.wake(app.couch.clicker)}


@get("/api/apps")
def apps(app: App, request: Request) -> Any:
    return {"apps": app.couch.apps()}


@post("/api/launch")
def launch(app: App, request: Request) -> Any:
    app.couch.launch(str(request.said.get("app")))
    return {}


@post("/api/search")
def search_tv(app: App, request: Request) -> Any:
    said = request.said
    app.couch.search_tv(str(said.get("q") or "").strip()[:200], str(said.get("where")))
    return {}


@get("/api/tvs")
def tvs(app: App, request: Request) -> Any:
    return {"tvs": devices.devices()}


@post("/api/tvs")
def choose_tv(app: App, request: Request) -> Any:
    devices.choose(str(request.said.get("name") or ""))
    app.link.get()
    return {}
