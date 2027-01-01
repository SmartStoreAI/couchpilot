# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Settings: sites, libraries, whose AI, other agents, devices, and what only the Mac can do."""

import os
from typing import Any

from ... import settings, store
from ...agent import minds
from ...agent.outside import add_to, installed
from ...browser import hands
from ...browser.sites import add_site, remove_site, set_note, set_signed_in, sites
from ...control.apps import PAID, services
from ...libraries import connected, jellyfin, sign_in
from ...libraries.common import save, servers
from ...origin import origin
from ...refusals import Refusal
from ..app import App
from ..away import away, set_away
from ..client import HERE
from ..routing import Reply, Request, get, post
from ..this_mac import local_name, open_app, show_extension

PHONES = ("iPhone", "iPad", "Android")
ANSWERS = 45  # seconds within which the extension has been heard from when it is there


@get("/api/origin")
def where_from(app: App, request: Request) -> Any:
    return {"origin": origin()}


@get("/api/ready")
def ready(app: App, request: Request) -> Any:
    """What is left of Finish Setup."""
    mind = minds.chosen()
    return {
        "tv": bool(settings.env("TV_NAME")),
        "remote": app.couch.clicker.status()["paired"],
        "phone": any(d["name"].startswith(PHONES) for d in app.doors.listed(request.device)),
        "mind": mind.ready(),
        "mindname": mind.label,
        # Our own browser does what the extension did for Spudnik, so with it nothing is left to install.
        "chrome": app.couch.bridge.answers(ANSWERS),
        "screen": app.couch.access.was_on(),
    }


@get("/api/screen")
def screen(app: App, request: Request) -> Any:
    """How far Screen Access is."""
    return {"state": app.couch.access.state()}


@post("/api/screen")
def allow_screen(app: App, request: Request) -> Any:
    app.couch.access.start(str(request.said.get("code") or "").replace(" ", ""))
    return {"state": "getting"}


# ---------- sites, services and what he remembers ----------


def known() -> dict:
    return {
        "sites": sites(),
        "taste": store.read("taste.json", []),
        "paid": list(PAID),
        "services": services(),
    }


@get("/api/sites")
def show_sites(app: App, request: Request) -> Any:
    here = {
        "devices": app.doors.listed(request.device),
        "extension": app.couch.bridge.chrome.answers(ANSWERS),
        "browser": app.couch.bridge.own.answers(ANSWERS),
    }
    return known() | here


@post("/api/sites")
def change_sites(app: App, request: Request) -> Any:
    said = request.said
    if said.get("add"):
        add_site(str(said["add"]))  # how it is searched is found out next (browser/search.py)
    if isinstance(said.get("services"), list):
        store.write("services.json", [name for name in PAID if name in said["services"]])
    if said.get("sign_in"):
        sign_in_to(app, said["sign_in"], said.get("from_chrome") is True)
    if said.get("sign_out") or said.get("remove"):
        forget_sign_in(app, said.get("sign_out") or said["remove"])
    if said.get("remove"):
        remove_site(said["remove"])
    if said.get("note"):
        set_note(str(said["note"]), str(said.get("text") or ""), theirs=True)
    if said.get("unwatch"):
        store.update("history.json", [], lambda _: [])
        for trace in (
            "positions.json",
            "heard.json",
        ):  # where each was left, and what was said in it
            store.write(trace, {})
    if said.get("forget"):
        store.update("taste.json", [], lambda tastes: [t for t in tastes if t != said["forget"]])
    if not said.get("sign_in"):
        start_afresh(app)  # the next question starts with the new list
    return known()


def sign_in_to(app: App, host: str, from_chrome: bool) -> None:
    """The site's own page in a window on the Mac, or the sign-in they already have in Chrome."""
    site = next((s for s in sites() if s["host"] == host), None)
    if not site:
        raise Refusal("not_saved", "That site isn't in your saved websites")
    if from_chrome:
        return hands.bring_sign_in(app.couch.bridge, site)
    app.couch.bridge.for_ours("sign_in", url=site["url"], host=host)


def forget_sign_in(app: App, host: str) -> None:
    """Everything the site has left in our browser, also when its sign-in has ended by itself."""
    site = next((s for s in sites() if s["host"] == host), None)
    been_there = site and "signed_in" in site
    if site and (been_there or app.couch.bridge.own.answers(ANSWERS)):
        others = [s["host"] for s in sites() if s["host"] != host and s.get("signed_in")]
        app.couch.bridge.for_ours("sign_out", host=host, keep=others)
        set_signed_in(host, False)


def start_afresh(app: App) -> None:
    if not app.couch.chat.busy:
        app.couch.chat.end()


# ---------- libraries ----------


def shown_libraries() -> dict:
    return {"libraries": connected.listed(), "archive": connected.archive_is_on()}


@get("/api/libraries")
def libraries(app: App, request: Request) -> Any:
    near = [server for server in jellyfin.near() if server["id"] not in servers()]
    return {**shown_libraries(), "near": near}


@post("/api/libraries")
def change_libraries(app: App, request: Request) -> Any:
    said, done = request.said, None
    if said.get("jellyfin") and said.get("name"):
        password = str(said.get("password") or "")[:200]
        jellyfin.with_password(str(said["jellyfin"]), str(said["name"])[:100], password)
    elif said.get("jellyfin"):
        return sign_in.begin_jellyfin(str(said["jellyfin"]))
    elif said.get("plex"):
        return sign_in.begin_plex()
    elif said.get("wait"):
        done = sign_in.agreed(str(said["wait"]))
    elif said.get("remove"):
        save(lambda every: {k: s for k, s in every.items() if k != said["remove"]})
    elif isinstance(said.get("archive"), bool):
        save(lambda every: {**every, "archive": {"off": not said["archive"]}})
    return {"done": done, **shown_libraries()}


# ---------- whose AI ----------


@get("/api/minds")
def show_minds(app: App, request: Request) -> Any:
    return {"minds": minds.listed()}


@post("/api/minds")
def change_minds(app: App, request: Request) -> Any:
    said = request.said
    if said.get("use"):
        minds.choose(str(said["use"]))
        start_afresh(app)
    if said.get("connect"):
        minds.connect(str(said["connect"]))
    if isinstance(said.get("key"), str):
        minds.set_key(said["key"].strip())
        start_afresh(app)
    return {"minds": minds.listed()}


# ---------- other people's agents ----------


@get("/api/agents")
def show_agents(app: App, request: Request) -> Any:
    here = [{"id": k, "label": mind.label} for k, mind in minds.ALL.items() if installed(k)]
    return {"agents": app.couch.agents.listed(), "here": here}


@post("/api/agents")
def change_agents(app: App, request: Request) -> Any:
    said, agents = request.said, app.couch.agents
    if said.get("remove"):
        agents.remove(said["remove"])
        return {"agents": agents.listed()}
    key = agents.add(said.get("name"), said.get("see") is True)
    door = f":{settings.port()}/agent/mcp"
    here = f"http://{HERE}{door}"
    into = str(said.get("into") or "")
    if into:
        try:
            add_to(into, key, here)
        except Refusal:
            agents.remove(agents.listed()[-1]["id"])
            raise
        return {"agents": agents.listed()}  # set up already: then nobody needs to see the key
    elsewhere = f"http://{local_name()}{door}"
    return {"agents": agents.listed(), "key": key, "here": here, "elsewhere": elsewhere}


# ---------- devices and the Mac ----------


@post("/api/devices")
def change_devices(app: App, request: Request) -> Any:
    me = (request.device or {}).get("id")
    if request.said.get("everyone"):
        app.doors.remove(lambda device: device["id"] != me)
    else:
        app.doors.remove(lambda device: device["id"] == request.said.get("remove"))
    return {"devices": app.doors.listed(request.device)}


@get("/api/away")
def show_away(app: App, request: Request) -> Any:
    return away()


@post("/api/away")
def change_away(app: App, request: Request) -> Any:
    set_away(request.said.get("on") is True)
    return away()


@post("/api/mac")
def on_the_mac(app: App, request: Request) -> Any:
    if request.said.get("open") == "app":
        open_app()
    else:
        show_extension()
    return {}


@post("/api/quit")
def quit_(app: App, request: Request) -> Reply:
    """A newer copy takes over, or the app starts this one again."""

    def leave() -> None:
        app.couch.chat.end()
        os._exit(0)

    return Reply(then=leave)
