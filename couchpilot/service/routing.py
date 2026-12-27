# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What a request is, what a reply is, and which function answers which address."""

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from email.message import Message
from typing import Any, NamedTuple
from urllib.parse import parse_qs, urlsplit


@dataclass
class Request:
    method: str
    address: str  # with its query
    headers: Message
    client: str  # the address it came from
    body: dict | None = None  # what a POST says; None for a GET
    device: dict | None = None  # who it is, once the gate has said
    guest: str | None = None  # or a guest of Movie Night, by their token
    path: str = field(init=False)

    def __post_init__(self) -> None:
        self.path = urlsplit(self.address).path

    def query(self, name: str) -> str:
        return parse_qs(urlsplit(self.address).query).get(name, [""])[0]

    def cookie(self, name: str) -> str | None:
        m = re.search(rf"(?:^|;\s*){name}=([\w-]+)", self.headers.get("Cookie") or "")
        return m[1] if m else None

    def is_home(self) -> bool:
        """Did they ask for this Mac by a name it has? A web page that points its own name here still sends that
        name."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return bool(re.fullmatch(r"[\d.]+|localhost", host)) or host.endswith((".local", ".ts.net"))

    def is_from_this_mac(self) -> bool:
        return self.client == "127.0.0.1" and not self.headers.get("X-Forwarded-For")

    def is_host(self) -> bool:
        """A paired device, or a program on this Mac: not a guest."""
        return bool(self.device or self.headers.get("X-Key"))

    @property
    def said(self) -> dict:
        return self.body or {}


@dataclass
class Reply:
    body: Any = field(default_factory=dict)  # bytes as they are, anything else as JSON
    code: int = 200
    kind: str = "application/json"
    headers: Mapping[str, str] = field(default_factory=dict)
    events: Iterator[bytes] | None = None  # sent as they come, until the phone hangs up
    then: Callable[[], None] | None = None  # done once it is sent


def refusal(status: int, code: str, message: str, **more: Any) -> Reply:
    return Reply({"error": {"code": code, "message": message, **more}}, status)


def cookie(name: str, token: str, age: int, secure: bool = False) -> dict[str, str]:
    only = "; Secure" if secure else ""
    value = f"{name}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}{only}"
    return {"Set-Cookie": value}


# (app, request, *words that the path's groups caught) -> a Reply, or what to say as JSON
Answer = Callable[..., Any]


class Route(NamedTuple):
    pattern: re.Pattern
    answer: Answer


# By method. Those in OPEN answer before anybody is asked who they are, and may say None: then the gate decides.
OPEN: dict[str, list[Route]] = {"GET": [], "POST": []}
ROUTES: dict[str, list[Route]] = {"GET": [], "POST": []}


def route(method: str, path: str, open_: bool = False) -> Callable[[Answer], Answer]:
    """`path` is a pattern; a group in it is given to the function as a word."""

    def add(answer: Answer) -> Answer:
        table = OPEN if open_ else ROUTES
        table[method].append(Route(re.compile(path), answer))
        return answer

    return add


def get(path: str, open_: bool = False) -> Callable[[Answer], Answer]:
    return route("GET", path, open_)


def post(path: str, open_: bool = False) -> Callable[[Answer], Answer]:
    return route("POST", path, open_)


def find(table: dict[str, list[Route]], request: Request) -> tuple[Answer, tuple[str, ...]] | None:
    for r in table[request.method]:
        m = r.pattern.fullmatch(request.path)
        if m:
            return r.answer, m.groups()
    return None
