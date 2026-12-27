# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Asking the running service from another process on this Mac: `tv remote`, and the app's shortcut."""

import http.client
import json
import socket

from .. import settings
from .this_mac import local_name

START = "open -g -a 'CouchPilot'"
HERE = "127.0.0.1"


def post(path: str, timeout: float) -> dict:
    connection = http.client.HTTPConnection(HERE, settings.port(), timeout=timeout)
    headers = {"X-Key": settings.key(), "X-TV": "1", "Content-Type": "application/json"}
    connection.request("POST", path, "{}", headers)
    return json.loads(connection.getresponse().read())


def is_running() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex((HERE, settings.port())) == 0


def addresses() -> dict:
    """Links that each let one device in: {mac, phone, running}."""
    if not is_running():
        return {"mac": None, "phone": None, "running": False}

    def link(host: str) -> str:
        code = post("/api/pair/new", timeout=5)["code"]
        return f"http://{host}:{settings.port()}/pair?c={code}"

    return {"mac": link(HERE), "phone": link(local_name()), "running": True}


def press(path: str) -> str:
    """For the app's shortcut: presses a button of the running service, and returns what it says in words."""
    try:
        said = post(path, timeout=120)
    except (OSError, ValueError) as e:
        raise SystemExit("CouchPilot has not started yet") from e
    error = said.get("error")
    if error:
        raise SystemExit(". ".join(filter(None, [error["message"], error.get("hint")])))
    return said.get("said", "")


def ask_to_quit() -> None:
    try:
        post("/api/quit", timeout=5)
    except (OSError, ValueError):
        pass  # it is gone before it has answered
