# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV reads films in ranges; one wrong byte is a stutter or a failed seek."""

import http.client
import os
import threading
import time
import unittest

from couchpilot.cast import file_server
from tests.support import BASE


class FileServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.file = BASE / "blob.mp4"
        cls.data = os.urandom(300_000)
        cls.file.write_bytes(cls.data)

    def ask(self, path="/t/v.mp4", allowed="127.0.0.1", method="GET", bind="127.0.0.1", **headers):
        s = file_server.make_server(
            bind, allowed, {"/t/v.mp4": (self.file, "video/mp4"), "/t/s": (b"WEBVTT", "text/vtt")}
        )
        threading.Thread(target=s.serve_forever, daemon=True).start()
        c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=5)
        c.request(method, path, headers=headers)
        r = c.getresponse()
        body = r.read()
        s.shutdown()
        s.server_close()
        c.close()
        return r, body

    def test_ranges(self):
        d = self.data
        for want, code, part in (
            (None, 200, d),
            ("bytes=0-", 206, d),
            ("bytes=1000-1999", 206, d[1000:2000]),
            ("bytes=299999-", 206, d[-1:]),
            ("bytes=-500", 206, d[-500:]),
            ("bytes=5-9999999", 206, d[5:]),
            ("bytes=300000-", 416, b""),
        ):
            r, body = self.ask(**({"Range": want} if want else {}))
            self.assertEqual((r.status, body), (code, part), want)
        self.assertEqual(
            self.ask(Range="bytes=10-19")[0].getheader("Content-Range"), "bytes 10-19/300000"
        )
        self.assertEqual(self.ask("/t/s")[1], b"WEBVTT")
        self.assertEqual(self.ask(method="HEAD")[1], b"")

    def test_only_the_tv_and_only_the_file(self):
        self.assertEqual(self.ask(allowed="10.0.0.9", bind="0.0.0.0")[0].status, 404, "a stranger")
        self.assertEqual(
            self.ask(allowed="10.0.0.9")[0].status, 200, "this Mac, at its own address"
        )
        self.assertEqual(self.ask("/t/../../etc/passwd")[0].status, 404)
        self.assertEqual(self.ask("/")[0].status, 404)

    def test_the_keeper_stays_while_the_tv_watches(self):
        """The control connection is lost for hours, and the TV goes on fetching: that is what broke films on 24 December."""
        fetched = file_server.Server(("127.0.0.1", 0), None)
        self.assertEqual(fetched.asked, 0)
        fetched.server_close()
        s = file_server.make_server("127.0.0.1", "127.0.0.1", {"/a": (b"x", "video/mp4")})
        threading.Thread(target=s.serve_forever, daemon=True).start()
        c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=5)
        c.request("GET", "/a")
        c.getresponse().read()
        c.close()
        self.assertLess(time.time() - s.asked, 5)
        s.shutdown()
        s.server_close()
