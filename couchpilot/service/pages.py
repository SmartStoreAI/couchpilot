# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The pages this Mac serves to phones, and to the Mac's own window.

The app is written as many small files in web/app, and sent as one: a phone on slow Wi-Fi then waits for a single
answer, and the page needs nothing from anywhere else. So there is no build step, and a change is there on the next
visit."""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

from ..settings import ROOT
from .routing import Reply

WEB = ROOT / "web"
HTML = "text/html; charset=utf-8"
# Script and style only from the page itself, and nothing from another server.
RULES = {
    "Content-Security-Policy": "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
}
STYLES = re.compile(r'(?:\s*<link rel="stylesheet" href="[\w/-]+\.css" />)+')
SCRIPTS = re.compile(r'(?:\s*<script src="[\w/-]+\.js"></script>)+')
INDENT = re.compile(r"\n[ \n]+")  # for whoever reads the code, and a quarter of the page to a phone
PART = re.compile(r'"([\w/-]+\.(?:css|js))"')


def join(page: Path) -> str:
    """A page with its style sheets and scripts written into it: one of each, in the order they are named."""

    def inside(tag: str):
        def write(named: re.Match) -> str:
            parts = [(page.parent / name).read_text() for name in PART.findall(named[0])]
            # Each file's first line says whose it is; the page has said so already.
            return f"\n<{tag}>\n" + "".join(p.split("\n", 1)[1] for p in parts) + f"</{tag}>"

        return write

    whole = SCRIPTS.sub(inside("script"), STYLES.sub(inside("style"), page.read_text()))
    return INDENT.sub("\n", whole)


def app() -> Reply:
    parts = [*(WEB / "app").glob("*.*"), *(WEB / "app").glob("*/*.*")]
    newest = max(f.stat().st_mtime_ns for f in parts)
    return kept(joined(newest), HTML, **RULES)


@lru_cache(maxsize=1)
def joined(newest: int) -> bytes:
    """Joined once, and again when a file has changed."""
    return join(WEB / "app/app.html").encode()


def icon() -> Reply:
    return kept((WEB / "icon.png").read_bytes(), "image/png")


def hello() -> Reply:
    """Spudnik, as he greets a device that is not let in yet."""
    return kept((WEB / "covers/hello.webp").read_bytes(), "image/webp")


def small(name: str, code: int = 200) -> Reply:
    """pair.html, which lets a device in, and party.html, all that a guest of Movie Night sees."""
    return Reply((WEB / name).read_bytes(), code, HTML, RULES)


def kept(body: bytes, kind: str, **headers: str) -> Reply:
    """A file of the app's own: kept by the phone, which asks each time whether it changed."""
    tag = f'"{hashlib.sha256(body).hexdigest()[:20]}"'
    return Reply(body, 200, kind, {"Cache-Control": "private, no-cache", "ETag": tag, **headers})
