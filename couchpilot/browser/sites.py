# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The websites the owner has saved. Spudnik's browser opens these and no others."""

import re
from urllib.parse import urlsplit

from .. import store
from ..libraries.common import AFTER, is_ref
from ..refusals import Refusal
from ..words import UNSAFE

FILE = "sites.json"
A_YEAR = 1000  # a number this high in an address is no episode


def sites() -> list[dict]:
    """[{host, url, note, signed_in}]: the note is Spudnik's own, on how the site works; signed in: in our browser."""
    return store.read(FILE, [])


def add_site(typed: str) -> None:
    """Only for the person's own press: a button, or a Yes to Spudnik's question. He never adds one by himself."""
    try:
        u = urlsplit(typed if "://" in typed else "https://" + typed)
        port = f":{u.port}" if u.port else ""
    except ValueError as e:
        raise Refusal("invalid_value", "Invalid website URL") from e
    host = (u.hostname or "").lower().removeprefix("www.")
    named = "." in host or host == "localhost"
    if u.scheme not in ("http", "https") or not named or not re.fullmatch(r"[a-z0-9.-]+", host):
        raise Refusal("invalid_value", "Invalid website URL")
    url = f"{u.scheme}://{u.hostname}{port}/"

    def added(every: list[dict]) -> list[dict]:
        known = next(
            (s for s in every if s["host"] == host), {"note": ""}
        )  # added again: still the same site
        return [s for s in every if s["host"] != host] + [{**known, "host": host, "url": url}]

    store.update(FILE, [], added)


def remove_site(host: str) -> None:
    store.update(FILE, [], lambda every: [s for s in every if s["host"] != host])


def change(host: str, **new: object) -> None:
    store.update(FILE, [], lambda every: [{**s, **new} if s["host"] == host else s for s in every])


def set_note(host: str, note: str, theirs: bool = False) -> None:
    """`theirs`: the person wrote it, so Spudnik leaves it as it is."""
    note = UNSAFE.sub(" ", note).strip()[:300]
    change(host, note=note, theirs=theirs and bool(note))


def set_signed_in(host: str, signed_in: bool) -> None:
    change(host, signed_in=signed_in)


def saved_site(url: str) -> dict | None:
    """The saved site an address belongs to. Something in one of their libraries counts as saved."""
    if is_ref(url):
        return {"host": url.split(":")[0]}
    u = urlsplit(url)
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https"):
        return None
    ours = (s for s in sites() if host == s["host"] or host.endswith("." + s["host"]))
    return next(ours, None)


def next_page(url: str) -> str | None:
    """The address of the next episode: the same one with its last number one higher."""
    if is_ref(url):
        return AFTER.get(url)
    u = urlsplit(url)
    m = re.search(r"(\d+)(\D*)$", u.path)
    if not m or int(m[1]) >= A_YEAR or "/" in m[2].rstrip("/"):
        return None
    after = str(int(m[1]) + 1).zfill(len(m[1]))
    return u._replace(path=u.path[: m.start()] + after + m[2]).geturl()
