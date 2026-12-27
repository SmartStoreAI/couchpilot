# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The wire between an AI and its tools: MCP over HTTP, one JSON answer for each request."""

from ..cli.grammar import TREE
from .outside import GREETING

LATEST = "2025-06-18"  # the version of MCP that is spoken to whoever does not name one
BAD_REQUEST, NO_SUCH_METHOD = -32600, -32601


def answer(tools, request: object, agent: dict | None = None) -> dict | None:
    """`tools` is a toolbox. `agent`: somebody else's, let in with a key of its own; None is Spudnik. A message without
    an id wants no answer."""
    if not isinstance(request, dict):
        return failure(None, BAD_REQUEST, "one request at a time")
    if "id" not in request:
        return None
    id_, method, params = request["id"], request.get("method"), request.get("params") or {}
    if not isinstance(params, dict):
        return failure(id_, BAD_REQUEST, "params is an object")
    result: dict
    match method:
        case "initialize":
            result = greet(params.get("protocolVersion", LATEST), agent)
        case "tools/list":
            result = {"tools": tools.offered(agent)}
        case "tools/call":
            result = tools.call(params.get("name"), params.get("arguments") or {}, agent)
        case "ping":
            result = {}
        case _:
            return failure(id_, NO_SUCH_METHOD, "no such method")
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def failure(id_: object, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def greet(version: str, agent: dict | None) -> dict:
    greeting = {
        "protocolVersion": version,
        "capabilities": {"tools": {}},
        "serverInfo": {"name": "couchpilot" if agent else "tv", "version": TREE["version"]},
    }
    return greeting | ({"instructions": GREETING} if agent else {})
