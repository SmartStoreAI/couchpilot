# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The remote service: the app for this Mac and phones, the couch agent's tools, and the door the Chrome extension
knocks on.

It keeps one connection to the TV open, so buttons answer at once, and runs the same commands the command line does.
A request passes the gate here and goes to its function in routes/.

Who gets in: a device this Mac's owner has let in (see doors.py). The key in `<state>/remote.key` is for programs on
this Mac (the extension, the agent, `tv`) and works from nowhere else.
"""

import gzip
import hmac
import json
import os
import re
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler
from typing import Any

from .. import settings
from ..cast.file_server import Server
from ..cast.streams import inspect_all
from ..couch import Couch
from ..refusals import Refusal
from ..words import complain
from . import (
    client,
    pages,
    routes,  # noqa: F401  importing them fills the tables in routing
    routing,
)
from .app import App
from .link import Link
from .routing import Reply, Request, refusal

LOG_LIMIT = 5_000_000  # bytes of the app's own log
MOST_BODY = 1_000_000
WORTH_PACKING = 1200
SAFE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"}
# With the covers of the picks, all that a guest of Movie Night can reach.
# For programs on this Mac alone, never for a phone that was let in: the browsers' work, which can carry a sign-in
# from one to the other, and Spudnik's own tools.
WITH_THE_KEY = {"/api/bridge", "/api/inspect", "/api/page", "/api/stream", "/mcp"}
GUESTS = ("/api/party", "/party", "/icon.png")


def run() -> None:
    """The service, for as long as this process lives."""
    link = Link()
    couch = Couch(link, inspect_all)
    app = App(link, couch)
    try:
        if os.fstat(2).st_size > LOG_LIMIT:
            os.ftruncate(2, 0)
    except OSError:
        pass  # the log is not a file
    loops = (
        couch.watcher.watch,
        couch.playback.look_ahead,
        couch.finder.learn_ahead,
        couch.watcher.hold_ceiling,
        couch.chat.rest,
        link.keep,
    )
    for loop in loops:
        threading.Thread(target=loop, daemon=True).start()
    tell_extension()
    if client.is_running():  # a newer copy takes over from an older one
        client.ask_to_quit()
        time.sleep(1)
    make(app).serve_forever()


def tell_extension() -> None:
    """Where this service is and the key to it, in a file of the extension's own folder that only this user can read."""
    config = settings.ROOT / "extension/config.local.js"
    config.touch(0o600)
    key = json.dumps(settings.key())
    config.write_text(f"export const PORT = {settings.port()}, KEY = {key};\n")


def make(app: App, bind: str = "0.0.0.0", port: int | None = None) -> Server:
    """The server, not yet started. `port` 0 is any free one."""

    class ForThisApp(Handler):
        pass

    ForThisApp.app, ForThisApp.secret = app, settings.key()
    return Server((bind, settings.port() if port is None else port), ForThisApp)


class Handler(BaseHTTPRequestHandler):
    app: App
    secret: str
    # One write, sent at once: headers and body apart cost a phone on Wi-Fi up to 40 ms for every tap.
    protocol_version, disable_nagle_algorithm, wbufsize = "HTTP/1.1", True, 1 << 16
    timeout = 60

    def log_message(self, *_) -> None:
        pass  # the address carries the key

    def do_GET(self) -> None:
        self.answer(self.request_with(None))

    def do_POST(self) -> None:
        length = self.headers.get("Content-Length", "")
        # X-TV cannot be sent by another site's page without a permission this server never gives.
        # Other agents do not know of it; their door turns away whatever comes from a web page.
        marked = self.headers.get("X-TV") == "1" or self.path == "/agent/mcp"
        if not re.fullmatch(r"[0-9]{1,9}", length) or int(length) > MOST_BODY or not marked:
            self.close_connection = True
            return self.send(refusal(400, "invalid_value", "bad request"))
        try:
            body = json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return self.send(refusal(400, "invalid_value", "send a JSON object"))
        return self.answer(self.request_with(body))

    def request_with(self, body: dict | None) -> Request:
        return Request(self.command, self.path, self.headers, self.client_address[0], body)

    def answer(self, request: Request) -> None:
        try:
            reply = self.call(routing.find(routing.OPEN, request), request)
            if reply is not None:
                return self.send(reply)
            if not self.let_in(request):
                if request.body is None and request.path in ("/", "/home"):
                    return self.send(pages.small("pair.html", 403))
                return self.send(refusal(403, "forbidden", "This device isn't paired."))
            reply = self.call(routing.find(routing.ROUTES, request), request)
            if reply is None:
                reply = refusal(404, "not_found", "no such page")
            return self.stream(reply, request) if reply.events else self.send(reply)
        except Refusal as r:
            return self.send(refusal(409, r.code, r.message, hint=r.hint))
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            complain(type(e).__name__, str(e))
            return self.send(refusal(500, "internal", "Something went wrong on the Mac."))
        return None

    def call(self, found: tuple[Callable, tuple] | None, request: Request) -> Reply | None:
        if not found:
            return None
        function, words = found
        said: Any = function(self.app, request, *words)
        return said if said is None or isinstance(said, Reply) else Reply(said)

    def let_in(self, request: Request) -> bool:
        """The gate. Says on the request who it is."""
        if not request.is_home():
            return False
        key = request.headers.get("X-Key")
        if key:
            right = hmac.compare_digest(key.encode(), self.secret.encode())
            return request.is_from_this_mac() and right
        request.device = self.app.doors.known(request.cookie("couch"))
        token, party = request.cookie("guest"), self.app.couch.party
        # A guest of Movie Night reaches the vote and its pictures, and nothing else, until the night ends.
        request.guest = token if token and party.seated(token) else None
        if request.device:
            return request.path not in WITH_THE_KEY
        covers = {f"/art/{pick.get('poster')}.jpg" for pick in party.picks}
        looking = request.method == "GET" and request.address in covers
        return bool(request.guest) and (request.path in GUESTS or looking)

    def send(self, reply: Reply) -> None:
        body, code, headers = reply.body, reply.code, dict(reply.headers)
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        if (
            code == 200
            and "ETag" in headers
            and self.headers.get("If-None-Match") == headers["ETag"]
        ):
            code, body = 304, b""
        packs = "gzip" in (self.headers.get("Accept-Encoding") or "")
        if packs and len(body) > WORTH_PACKING and not reply.kind.startswith("image/"):
            body = gzip.compress(body, 5)
            headers |= {"Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
        self.send_response(code)
        first = {"Content-Type": reply.kind, "Content-Length": str(len(body))}
        for name, value in {**first, **SAFE, **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)
        if reply.then:
            reply.then()

    def stream(self, reply: Reply, request: Request) -> None:
        """Sends what comes for as long as somebody listens."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        for event in reply.events or ():
            if not self.let_in(request):
                return  # removed while listening
            self.wfile.write(event)
            self.wfile.flush()
