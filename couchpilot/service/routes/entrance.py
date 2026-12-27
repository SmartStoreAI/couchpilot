# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Getting in: the pages themselves, pairing a device, and joining Movie Night."""

import io
from typing import Any

from ... import settings
from .. import pages
from ..app import App
from ..away import away
from ..doors import device_name
from ..routing import Reply, Request, cookie, get, post, refusal
from ..this_mac import local_name

A_YEAR, HALF_A_DAY = 31536000, 43200
BLACK = "#000000"


def remember(token: str, request: Request) -> dict[str, str]:
    encrypted = request.headers.get("X-Forwarded-Proto") == "https"
    return cookie("couch", token, A_YEAR, secure=encrypted)


def qr(link: str) -> Reply:
    import segno

    out = io.BytesIO()
    segno.make(link, error="m").save(out, kind="svg", scale=5, border=2, dark="#111", light="#fff")
    return Reply(out.getvalue(), kind="image/svg+xml")


def at_home(path: str) -> str:
    return f"http://{local_name()}:{settings.port()}{path}"


# ---------- open to anyone on the network ----------


@get("/icon.png", open_=True)
def icon(app: App, request: Request) -> Reply:
    return pages.icon()


@get("/hello.webp", open_=True)
def hello(app: App, request: Request) -> Reply:
    return pages.hello()


@get("/pair", open_=True)
def pair_page(app: App, request: Request) -> Reply:
    if request.is_home() and app.doors.known(request.cookie("couch")):
        return Reply(b"", 302, headers={"Location": "/"})  # opening the app again adds no device
    return pages.small("pair.html")


@post("/api/pair", open_=True)
def pair(app: App, request: Request) -> Reply:
    # A tap, not a visit: link previews open links too.
    name = device_name(request.headers.get("User-Agent") or "")
    token = request.is_home() and app.doors.let_in(str(request.said.get("code")), name)
    if not token:
        problem = (
            "This code was used already, or is older than ten minutes. Get a new one on the Mac."
        )
        return refusal(403, "forbidden", problem)
    return Reply(headers=remember(token, request))


@get("/home", open_=True)
def home(app: App, request: Request) -> Reply | None:
    """Where the home-screen icon opens: iPhones give it a cookie jar of its own."""
    token = request.query("d")
    if not request.is_home() or not app.doors.known(token):
        return None
    return Reply(b"", 302, headers={**remember(token, request), "Location": "/"})


@get("/party", open_=True)
def party_page(app: App, request: Request) -> Reply:
    return pages.small("party.html")


@post("/api/party/join", open_=True)
def join_party(app: App, request: Request) -> Reply:
    said, was = request.said, request.cookie("guest")
    code = str(said.get("code") or "")
    token = request.is_home() and app.couch.party.join(code, said.get("name"), was)
    if not token:
        problem = "This party is over, or full. Ask for the code again."
        return refusal(403, "forbidden", problem)
    return Reply(headers=cookie("guest", token, HALF_A_DAY))


# ---------- for those who are in ----------


@get("/")
def app_page(app: App, request: Request) -> Reply:
    return pages.app()


@get("/app.webmanifest")
def manifest(app: App, request: Request) -> Reply:
    start = f"/home?d={request.cookie('couch')}" if request.device else "/"
    about = {
        "name": "CouchPilot",
        "short_name": "CouchPilot",
        "display": "standalone",
        "start_url": start,
        "background_color": BLACK,
        "theme_color": BLACK,
        "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png"}],
    }
    return Reply(about, kind="application/manifest+json")


@post("/api/pair/new")
def new_code(app: App, request: Request) -> Any:
    return {"code": app.doors.code()}


@get("/qr.svg")
def pairing_qr(app: App, request: Request) -> Reply:
    outside = away() if request.query("away") else None
    code = app.doors.code()
    if outside and outside["on"]:
        return qr(f"{outside['url']}/pair?c={code}")
    return qr(at_home(f"/pair?c={code}"))


@get("/party.svg")
def party_qr(app: App, request: Request) -> Reply:
    party = app.couch.party
    return qr(at_home(f"/party?c={party.code}")) if party.on else Reply(code=404)
