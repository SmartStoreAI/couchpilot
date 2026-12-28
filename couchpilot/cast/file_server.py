# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""A web server for one video: only the TV may read from it, and only what is playing."""

import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

Files = dict[str, tuple[Path | bytes, str]]  # by the address it is served at: what, and its type


class Server(ThreadingHTTPServer):
    """Also the remote service's: both serve phones and TVs that come and go."""

    daemon_threads = True
    asked = 0.0  # when the TV last wanted something

    def handle_error(self, request, client_address):
        # A phone or a TV that hangs up is not news.
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def cors(request: BaseHTTPRequestHandler) -> dict[str, str]:
    # The Cast player wants its own origin named, not `*`.
    return {
        "Access-Control-Allow-Origin": request.headers.get("Origin") or "*",
        "Access-Control-Expose-Headers": "Content-Length, Content-Range",
    }


def part(asked: str, size: int) -> tuple[int, int] | None:
    """The first and last byte a Range header asks for, or None when it asks for all of it."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", asked.strip())
    if not m or not (m[1] or m[2]):
        return None
    if m[1]:
        return int(m[1]), min(int(m[2] or size - 1), size - 1)
    return max(0, size - int(m[2])), size - 1


def make_server(ip: str, allowed: str, files: Files, relay=None) -> Server:
    """`relay` answers for what is not in `files`. Only the TV (`allowed`) may read, and this Mac, which takes stills
    and sound from the same stream."""
    readers = {allowed, ip}

    class Handler(BaseHTTPRequestHandler):
        protocol_version, disable_nagle_algorithm = "HTTP/1.1", True
        server: Server

        def do_GET(self):
            who = self.client_address[0]
            if who == allowed:
                self.server.asked = time.time()
            if who not in readers:
                return self.send_error(404)
            if self.path in files:
                return self.hand_over(*files[self.path])
            if not relay or not self.path.startswith(relay.base):
                return self.send_error(404)
            try:
                relay.answer(self, only_look=who != allowed)
            except (ConnectionError, TimeoutError):
                self.close_connection = True

        do_HEAD = do_GET

        def hand_over(self, body: Path | bytes, kind: str) -> None:
            size = len(body) if isinstance(body, bytes) else body.stat().st_size
            span = part(self.headers.get("Range", ""), size)
            first, last = span or (0, size - 1)
            if span and first > last:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            self.send_response(206 if span else 200)
            if span:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(last - first + 1))
            self.send_header("Accept-Ranges", "bytes")
            for name, value in cors(self).items():
                self.send_header(name, value)
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                if isinstance(body, bytes):
                    self.wfile.write(body[first : last + 1])
                else:
                    with open(body, "rb") as f:
                        self.connection.sendfile(f, first, last - first + 1)
            except (ConnectionError, TimeoutError):
                self.close_connection = True  # the TV seeked or stopped

        def do_OPTIONS(self):
            self.send_response(204)
            for name, value in cors(self).items():
                self.send_header(name, value)
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept-Encoding, Range")
            self.end_headers()

    return Server((ip, 0), Handler)
