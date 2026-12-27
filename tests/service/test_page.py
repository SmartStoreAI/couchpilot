# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The page: small, kept by the phone, and never held up by the TV."""

import gzip
import http.client
import json
import os
import threading
import time

from couchpilot.service import link, server
from couchpilot.service.app import App
from tests.support import Phone, make_films

setUpModule = make_films


class Page(Phone):
    def test_the_page_never_waits_for_the_tv(self):
        tv = link.Link()
        tv.get = lambda: time.sleep(30)
        os.environ.pop("TV_FAKE")
        live = server.make(App(tv, self.sofa), "127.0.0.1", 0)
        threading.Thread(target=live.serve_forever, daemon=True).start()
        try:
            began = time.time()
            c = http.client.HTTPConnection("127.0.0.1", live.server_port, timeout=10)
            c.request("GET", "/api/state", headers={"X-Key": self.key, "X-TV": "1"})
            r = json.loads(c.getresponse().read())
            self.assertIsNone(r["tv"])
            self.assertLess(time.time() - began, 2)
        finally:
            os.environ["TV_FAKE"] = str(self.fake)
            live.shutdown()
            live.server_close()

    def test_the_page_is_small_and_kept(self):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        get = lambda **h: (
            c.request("GET", "/", headers={"X-Key": self.key, **h}),
            (r := c.getresponse()),
            r.read(),
        )[1:]
        r, plain = get()
        _, small = get(**{"Accept-Encoding": "gzip"})
        self.assertEqual(gzip.decompress(small), plain)
        self.assertLess(len(small), len(plain) / 2)
        r, none = get(**{"If-None-Match": r.getheader("ETag")})
        self.assertEqual((r.status, none), (304, b""))
        c.request("GET", "/", headers={"If-None-Match": r.getheader("ETag") or "x"})
        self.assertEqual(c.getresponse().status, 403, "only for devices that were let in")
