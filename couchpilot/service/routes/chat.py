# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The talk with Spudnik, and the two doors for agents: his own, and that of other people's."""

import json
from collections.abc import Iterator
from typing import Any

from ...agent import mcp, minds, senses
from ...refusals import Refusal
from ...words import complain
from ..app import App
from ..routing import Reply, Request, get, post


@get("/api/chat")
def talk(app: App, request: Request) -> Reply:
    return Reply(events=as_it_changes(app.couch.chat))


def as_it_changes(chat: Any) -> Iterator[bytes]:
    """The conversation, sent again whenever it changes."""
    seen = had = None
    while True:
        now, all_ = chat.version, chat.snapshot()
        same = (chat.id, len(all_["messages"]))
        if same == had and all_["messages"]:
            # While he types, only the message he is typing.
            news = {"last": all_["messages"][-1], "n": same[1], "busy": all_["busy"]}
        else:
            news = all_
        had = same
        if now == seen:
            yield b": still here\n\n"
        else:
            yield f"data: {json.dumps(news, ensure_ascii=False)}\n\n".encode()
        seen = now
        chat.wait(seen)


@post("/api/ask")
def ask(app: App, request: Request) -> Any:
    """A question; with `look`, the video pauses first and its exact frame goes along."""
    couch = app.couch
    if couch.chat.busy:
        raise Refusal("busy", "Still working on your last request")
    if not couch.chat.running():
        minds.must_be_ready()  # before anything is paused for a question that nobody can answer
    shot = None
    if request.said.get("look"):
        try:
            shot = this_moment(couch)
        except Exception as e:
            complain("look", str(e))  # he can still look for himself
    couch.chat.send(str(request.said.get("text") or ""), shot)
    return {}


def this_moment(couch: Any) -> bytes:
    now = couch.state()
    src = senses.source(now) if now["position"] is not None else None
    if src and now["state"] == "playing":
        now = couch.do(["pause"])["tv"]
    return senses.frame(src, now["position"]) if src else couch.screen()


@post("/api/chat/wake")
def wake(app: App, request: Request) -> Any:
    app.couch.chat.wake()
    return {}


@post("/api/chat/stop")
def stop(app: App, request: Request) -> Any:
    app.couch.chat.stop()
    return {}


@post("/api/chat/new")
def new(app: App, request: Request) -> Any:
    app.couch.chat.new()
    return {}


@post("/api/confirm")
def confirm(app: App, request: Request) -> Any:
    app.couch.questions.answer(request.said.get("id"), request.said.get("yes") is True)
    return {}


# ---------- for agents ----------


@post("/mcp")
def spudnik(app: App, request: Request) -> Reply:
    return on_the_wire(mcp.answer(app.couch.tools, request.said))


@get("/agent/mcp", open_=True)
@post("/agent/mcp", open_=True)
def outside(app: App, request: Request) -> Reply:
    """The door for other agents: a key of its own, and no way from here to the rest of the app."""
    # A web page can make a browser call this address, but it cannot leave out where it comes from.
    from_a_page = bool(request.headers.get("Origin"))
    agent = None
    if not from_a_page and request.is_home():
        agent = app.couch.agents.known(request.headers.get("Authorization"))
    if not agent:
        problem = "This needs a key. Get one in CouchPilot under Settings → External Agents."
        return Reply({"error": problem}, 401)
    if request.body is None:
        return Reply({"error": "POST only"}, 405, headers={"Allow": "POST"})
    return on_the_wire(mcp.answer(app.couch.tools, request.body, agent))


def on_the_wire(answer: dict | None) -> Reply:
    return Reply(answer) if answer else Reply(b"", 202)
