# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Covers. A picture has a name of ours, so the page can ask for no other address, and a phone never learns where it
is."""

import hashlib
import re
import uuid
from pathlib import Path

from .. import settings
from ..libraries.request import ask
from ..refusals import Refusal
from . import web, wikipedia

FULL, KEPT = 700, 500  # past so many kept covers, the oldest go
LIMIT = 2_000_000
KINDS = ("image/jpeg", "image/png", "image/webp")
STARTS = (b"\xff\xd8", b"\x89PNG", b"RIFF")  # of the same three, for a server that does not say
WIKIMEDIA = re.compile(r"https://(upload|thumb)\.wikimedia\.org/")

# Where each picture is, by our name for it, and what to say there: headers for a library, None for an open catalogue.
known: dict[str, tuple[str, dict | None]] = {}


def name_for(url: str, headers: dict | None = None) -> str:
    key = hashlib.sha256(url.encode()).hexdigest()[:16]
    if headers is None:
        url = url.replace("http://", "https://")
    known[key] = (url, headers)
    return key


def art(key: str) -> bytes | None:
    """The picture by that name, fetched once and kept."""
    file = settings.state_dir() / "art" / f"{key}.jpg"
    if file.exists():
        return file.read_bytes()
    if key not in known:
        return None
    file.parent.mkdir(exist_ok=True)
    url, headers = known[key]
    try:
        picture = from_catalogue(url) if headers is None else from_library(url, headers)
        if not picture:
            return None
        half = file.with_suffix(f".{uuid.uuid4().hex[:6]}")  # two phones may ask at once
        half.write_bytes(picture)
        half.replace(file)
    except (OSError, ValueError, Refusal):
        return None
    throw_out_oldest(file.parent)
    return picture


def from_library(url: str, headers: dict) -> bytes | None:
    picture = ask(url, headers, raw=True)
    return picture if picture.startswith(STARTS) else None


def from_catalogue(url: str) -> bytes | None:
    if url.startswith(wikipedia.SUMMARY):
        url = (wikipedia.ask(url).get("thumbnail") or {}).get("source", "")
        if not WIKIMEDIA.match(url):
            return None
    with web.visit(url) as r:
        return r.read(LIMIT) if r.headers.get_content_type() in KINDS else None


def throw_out_oldest(folder: Path) -> None:
    covers = list(folder.glob("*.jpg"))
    if len(covers) > FULL:
        covers.sort(key=lambda f: f.stat().st_mtime if f.exists() else 0)
        for old in covers[:-KEPT]:
            old.unlink(missing_ok=True)
