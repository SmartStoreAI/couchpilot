# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Web video on its way to the TV: fetched by this Mac as the browser would, and handed on."""

import hashlib
import http.client
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import Future, ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import urljoin, urlsplit

from .. import journal, net
from .file_server import cors
from .streams import tag_uri

# What an address of ours leads to, by the letter in it: its type, and the ending that some players look at.
PLAYLIST, SEGMENT, FMP4, KEY, FILE = "p", "s", "m", "k", "f"
TYPES = {
    PLAYLIST: "application/x-mpegURL",
    SEGMENT: "video/mp2t",
    FMP4: "video/mp4",
    KEY: "application/octet-stream",
}
ENDINGS = {PLAYLIST: ".m3u8", SEGMENT: ".ts", FMP4: ".mp4"}
PLAYLIST_LIMIT = 5_000_000
Piece = tuple[bytes, str]  # its bytes, and its type


def said_by(e: Exception) -> str:
    """What a site gave as its reason, for the log. Only words we know: the rest of its answer may hold an address or a
    name that is nobody's business."""
    if not isinstance(e, urllib.error.HTTPError):
        return ""
    try:
        text = e.read(400).decode("utf-8", "replace").lower()
    except (OSError, ValueError):
        text = ""
    known = [w for w in ("bot", "token", "expired", "denied", "region", "captcha") if w in text]
    if e.headers.get("cf-mitigated"):
        known.append("cloudflare")
    return f" ({', '.join(known)})" if known else ""


class Relay:
    """Rewrites playlists so every playlist, key and segment comes through this Mac. It keeps the next minute
    or so of video at hand and asks again for what the site stumbles over, so that the TV never sees it."""

    AHEAD = 12  # segments fetched before they are asked for
    KEPT = 30
    BIG = 40_000_000  # bytes; a piece past this is passed through instead of held

    def __init__(self, base: str, url: str, headers: dict, tape: bool = False):
        """`tape`: its pieces are made when the TV asks for them (browser/showing.py), so none is asked for early."""
        self.tape = tape
        self.base, self.headers, self.origin = base, headers, urlsplit(url).hostname
        self.names: dict[str, str] = {}  # the real address behind each of ours
        self.lock, self.pool = threading.Lock(), ThreadPoolExecutor(3)
        self.kept: dict[str, Future] = {}  # the newest are at the end
        self.order: dict[
            str, tuple[list[str], int]
        ] = {}  # each segment's playlist, and its place in it

    # --- getting it from the site ---
    def whole(self, url: str, tries: int = 6) -> Piece | None:
        """One piece, complete. None when it is too big to hold."""
        if not net.may_fetch(url, self.origin):
            raise urllib.error.URLError("not a public address")
        for n in range(1, tries + 1):
            try:
                with net.fetch(url, self.headers, self.origin, timeout=8) as site:
                    size = int(site.headers.get("Content-Length") or 0)
                    if size > self.BIG:
                        return None
                    body = site.read(self.BIG + 1)
                    if len(body) > self.BIG:
                        return None
                    if len(body) < size:
                        raise OSError("cut short")
                    if n > 1:
                        journal.event("stream", f"a piece arrived at try {n}")
                    return body, site.headers.get_content_type()
            except (OSError, http.client.HTTPException) as e:
                code = getattr(e, "code", None)
                if n == tries or (code in (404, 410) and n > 1):
                    why = f"HTTP {code}" if code else type(e).__name__
                    why += f" from {urlsplit(url).hostname}" + said_by(e)
                    gave_up = f"the site did not give a piece after {n} tries: {why}"
                    journal.event("stream", gave_up)
                    raise
                time.sleep(min(4, 0.4 * 2**n))
        return None

    def piece(self, url: str) -> Piece | None:
        """A segment, and a start on the ones that follow it."""
        with self.lock:
            line, at = self.order.get(url) or ([url], 0)
            wanted = line[at : at + 1 + self.AHEAD]
            for u in wanted:
                if u not in self.kept or (self.kept[u].done() and self.kept[u].exception()):
                    self.kept[u] = self.pool.submit(self.whole, u)
            mine = self.kept[url] = self.kept.pop(url)
            old = [u for u in self.kept if u not in wanted]
            for u in old[: max(0, len(self.kept) - self.KEPT)]:
                self.kept.pop(u).cancel()
        return mine.result(60)

    def warm_up(self, url: str) -> None:
        """Has the opening minute at hand before the TV asks. With a choice of qualities, the choice is the TV's."""
        try:
            with net.fetch(url, self.headers, self.origin) as site:
                text = site.read(PLAYLIST_LIMIT).decode("utf-8", "replace")
                self.rewrite(text, site.geturl())
            if self.order:
                self.piece(next(iter(self.order)))
        except Exception:
            pass  # then it is fetched when the TV asks

    # --- addresses of our own ---
    def path(self, kind: str, url: str) -> str:
        # Named by its print, not its text: an address can hold the key to someone's library.
        name = hashlib.sha256(url.encode()).hexdigest()[:32]
        self.names[name] = url
        return f"{self.base}{kind}/{name}" + ENDINGS.get(kind, "")

    def rewrite(self, text: str, at: str) -> str:
        """A playlist with every address in it made one of ours. `at` is where it was found."""
        master = "#EXT-X-STREAM-INF" in text
        piece = FMP4 if "#EXT-X-MAP" in text else SEGMENT
        out, segments = [], []
        for line in map(str.strip, text.splitlines()):
            if line and not line.startswith("#"):
                address = urljoin(at, line)
                segments.append(address)
                line = self.path(PLAYLIST if master else piece, address)
            elif uri := tag_uri(line):
                if line.startswith(("#EXT-X-KEY", "#EXT-X-SESSION-KEY")):
                    kind = KEY
                elif line.startswith(("#EXT-X-MEDIA:", "#EXT-X-I-FRAME-STREAM-INF")):
                    kind = PLAYLIST
                else:
                    kind = piece
                line = line.replace(f'URI="{uri}"', f'URI="{self.path(kind, urljoin(at, uri))}"')
            out.append(line)
        if not master and "#EXT-X-BYTERANGE" not in text:
            row = [u for u in segments if u.startswith("http")]
            with self.lock:
                self.order.update({u: (row, n) for n, u in enumerate(row)})
        return "\n".join(out) + "\n"

    # --- giving it to the TV ---
    def answer(self, tv: BaseHTTPRequestHandler, only_look: bool = False) -> None:
        """`only_look`: it is this Mac that asks, for a still or some sound, and not the TV."""
        m = re.fullmatch(r"([psmkf])/([\w=-]+)(?:\.\w+)?", tv.path[len(self.base) :])
        url = self.names.get(m[2]) if m else None
        if not m or not url:
            return tv.send_error(404)
        kind = m[1]
        if url.startswith("data:"):
            # Some sites write a key or a first segment into the playlist itself.
            with urllib.request.urlopen(url) as d:
                return self.hand(tv, d.read(), TYPES.get(kind, "application/octet-stream"))
        asked = tv.headers.get("Range")
        span = re.fullmatch(r"bytes=(\d+)-(\d*)", (asked or "").strip())
        if self.tape and kind == SEGMENT:
            return self.pass_through(tv, kind, url + ("?look" if only_look else ""), None)
        if kind in (SEGMENT, FMP4) and url in self.order and (span or not asked):
            try:
                got = self.piece(url)
            except urllib.error.HTTPError as e:
                return tv.send_error(e.code)
            except Exception:
                return tv.send_error(502)
            if got and (not span or int(span[1]) < len(got[0])):
                return self.hand(tv, got[0], TYPES[kind], span)
        return self.pass_through(tv, kind, url, asked)

    def hand(self, tv, body: bytes, kind: str, span: re.Match | None = None) -> None:
        """Something this Mac holds, or the span of it that was asked for."""
        size, first = len(body), int(span[1]) if span else 0
        if span:
            body = body[first : int(span[2]) + 1 if span[2] else None]
        tv.send_response(206 if span else 200)
        tv.send_header("Content-Type", kind)
        tv.send_header("Content-Length", str(len(body)))
        if span:
            tv.send_header("Content-Range", f"bytes {first}-{first + len(body) - 1}/{size}")
        for name, value in cors(tv).items():
            tv.send_header(name, value)
        tv.end_headers()
        if tv.command != "HEAD":
            tv.wfile.write(body)

    def pass_through(self, tv, kind: str, url: str, asked: str | None) -> None:
        """Straight from the site as it arrives, or a playlist rewritten on the way."""
        try:
            span = None if kind == PLAYLIST else asked
            site = net.fetch(url, self.headers, self.origin, span)
        except urllib.error.HTTPError as e:
            return tv.send_error(e.code)
        except (OSError, ValueError):
            return tv.send_error(502)
        with site:
            body = None
            if kind == PLAYLIST:
                text = site.read(PLAYLIST_LIMIT).decode("utf-8", "replace")
                body = self.rewrite(text, site.geturl()).encode()
            size = site.headers.get("Content-Length") if body is None else len(body)
            tv.send_response(site.status if body is None else 200)
            for name in ("Content-Range", "Accept-Ranges"):
                if body is None and site.headers.get(name):
                    tv.send_header(name, site.headers[name])
            tv.send_header("Content-Type", TYPES.get(kind) or site.headers.get_content_type())
            for name, value in cors(tv).items():
                tv.send_header(name, value)
            if size is not None:
                tv.send_header("Content-Length", str(size))
            else:
                tv.send_header("Connection", "close")
                tv.close_connection = True
            tv.end_headers()
            if tv.command == "HEAD":
                return None
            if body is not None:
                tv.wfile.write(body)
            else:
                shutil.copyfileobj(site, tv.wfile, 256 * 1024)
        return None
