# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Web video, from a site that wants its cookie."""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from couchpilot import net, refusals
from couchpilot.cast import file_server, keeper, relay, streams
from tests.support import BASE


class Site(unittest.TestCase):
    """A site with a master playlist, separate audio, a key and relative paths."""

    PAGES = {
        "/v/master.m3u8": b'#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",URI="a/audio.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1,RESOLUTION=1920x1080,AUDIO="a"\nhi/index.m3u8?q=1\n',
        "/v/hi/index.m3u8": b'#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="/key"\n#EXTINF:10.0,\nseg0.jpg\n#EXTINF:5.5,\nhttp://10.99.99.99/x.ts\n#EXT-X-ENDLIST\n',
        "/v/hi/seg0.jpg": b"0123456789",
        "/key": b"k" * 16,
        "/page": b"<!doctype html><p>hi",
        "/drm.m3u8": b'#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x",KEYFORMAT="com.apple.streamingkeydelivery"\n#EXTINF:1,\na.ts\n',
        "/locked.m3u8": b"#EXTM3U\n#EXTINF:4,\nlocked.ts\n#EXT-X-ENDLIST\n",
        "/live.m3u8": b'#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:4,\na.m4s\n',
    }

    def setUp(self):
        # Never the real log; and left set, since threads outlive a test.
        os.environ["TV_STATE_DIR"] = tempfile.mkdtemp(dir=BASE)

    @classmethod
    def setUpClass(cls):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/locked.ts":
                    said = b'{"error":"Bot detected"}'
                    self.send_response(403)
                    self.send_header("Content-Length", str(len(said)))
                    self.end_headers()
                    self.wfile.write(said)
                    return None
                body = cls.PAGES.get(self.path.split("?")[0])
                if body is None or "sid=7" not in (self.headers.get("Cookie") or ""):
                    return self.send_error(404 if body is None else 403)
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.send_header(
                    "Content-Type",
                    "text/html"
                    if self.path == "/page"
                    else "image/jpeg"
                    if ".jpg" in self.path
                    else "application/vnd.apple.mpegurl"
                    if ".m3u8" in self.path
                    else "application/octet-stream",
                )
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        cls.site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()
        cls.url, cls.headers = (
            f"http://127.0.0.1:{cls.site.server_port}",
            {"Cookie": "sid=7", "Referer": "http://x/"},
        )


class Inspect(Site):
    def test_inspect(self):
        look = lambda p, h=self.headers: streams.inspect_stream(self.url + p, h)
        s = look("/v/master.m3u8")
        self.assertEqual(
            (s["kind"], s["duration"], s["height"], s["live"], s["fmp4"]),
            ("hls", 15, 1080, False, False),
        )
        self.assertEqual(
            s["parts"], [self.url + "/v/hi/index.m3u8?q=1", self.url + "/v/a/audio.m3u8"]
        )
        self.assertEqual(
            [look("/live.m3u8")[k] for k in ("live", "fmp4", "duration")], [True, True, None]
        )
        for path, headers, code in (
            ("/drm.m3u8", self.headers, "not_a_video"),
            ("/page", self.headers, "not_a_video"),
            ("/v/master.m3u8", {}, "site_unreachable"),
            ("/gone.m3u8", self.headers, "site_unreachable"),
        ):
            with self.assertRaises(refusals.Refusal) as c:
                look(path, headers)
            self.assertEqual(c.exception.code, code, path)
        with self.assertRaises(refusals.Refusal) as c:
            look("/locked.m3u8")
        self.assertIn("only its own player", c.exception.message)
        asked = [
            {"url": self.url + p, "headers": h}
            for p, h in (
                ("/locked.m3u8", self.headers),
                ("/v/master.m3u8", {}),
                ("/gone.m3u8", self.headers),
            )
        ]
        found = streams.inspect_all(asked)["items"]
        self.assertEqual([s["refused"] for s in found], [True, True, False])


class Relayed(Site):
    def test_relay_the_way_the_tv_reads_it(self):
        through = relay.Relay("/t/", self.url + "/v/master.m3u8", self.headers)
        s = file_server.make_server("127.0.0.1", "127.0.0.1", {}, through)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def get(p):
            c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=5)
            c.request("GET", p, headers={"Origin": "https://tv.example"})
            r = c.getresponse()
            return r, r.read()

        r, master = get(through.path("p", self.url + "/v/master.m3u8"))
        self.assertEqual(
            (r.status, r.getheader("Access-Control-Allow-Origin")), (200, "https://tv.example")
        )
        self.assertNotIn(b"index.m3u8", master)
        r, media = get(master.decode().splitlines()[-1])
        lines = media.decode().splitlines()
        r, seg = get(lines[3])
        self.assertEqual(
            (r.status, seg, r.getheader("Content-Type")), (200, b"0123456789", "video/mp2t")
        )
        self.assertEqual(get(streams.tag_uri(lines[1]))[1], b"k" * 16)
        self.assertEqual(
            get(lines[5])[0].status, 502, "a playlist cannot reach into the home network"
        )
        self.assertEqual(get("/other/p/abc")[0].status, 404)
        inline = through.rewrite(
            '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="data:text/plain;base64,AAECAwQFBgcICQoLDA0ODw=="\n',
            self.url,
        ).splitlines()[1]
        self.assertEqual(
            get(streams.tag_uri(inline))[1], bytes(range(16)), "a key written into the playlist"
        )
        s.shutdown()
        s.server_close()

    def test_the_relay_hides_a_stumbling_site(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        asked = {}

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                n = asked[self.path] = asked.get(self.path, 0) + 1
                if self.path == "/l.m3u8":
                    body = (
                        b"#EXTM3U\n"
                        + b"".join(b"#EXTINF:5,\ns%d.ts\n" % i for i in range(40))
                        + b"#EXT-X-ENDLIST\n"
                    )
                elif self.path == "/s3.ts" and n < 3:
                    return self.send_error(503)
                elif self.path == "/s39.ts":
                    return self.send_error(404)
                else:
                    body = self.path.encode() * 100
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:50] if self.path == "/s4.ts" and n == 1 else body)
                self.close_connection = True

            def log_message(self, *_):
                pass

        site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{site.server_port}/l.m3u8"
        through = relay.Relay("/t/", url, {})
        s = file_server.make_server("127.0.0.1", "127.0.0.1", {}, through)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def get(p):
            c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=30)
            c.request("GET", p)
            r = c.getresponse()
            return r.status, r.read()

        pieces = [
            line
            for line in get(through.path("p", url))[1].decode().splitlines()
            if not line.startswith("#")
        ]
        for i in range(6):
            self.assertEqual(
                get(pieces[i]), (200, f"/s{i}.ts".encode() * 100), f"piece {i} arrives whole"
            )
        self.assertEqual((asked["/s3.ts"], asked["/s4.ts"], asked["/s5.ts"]), (3, 2, 1))
        c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=30)
        c.request("GET", pieces[2], headers={"Range": "bytes=3-9"})
        q = c.getresponse()
        self.assertEqual(
            (q.status, q.read(), q.getheader("Content-Range"), asked["/s2.ts"]),
            (206, (b"/s2.ts" * 100)[3:10], "bytes 3-9/600", 1),
            "a still comes from what is at hand",
        )
        time.sleep(0.5)
        self.assertIn("/s16.ts", asked, "a minute ahead is at hand")
        self.assertNotIn("/s25.ts", asked)
        site.shutdown()
        site.server_close()  # the site goes away, and the show goes on
        for i in range(6, 17):
            self.assertEqual(get(pieces[i])[0], 200)
        self.assertLessEqual(len(through.kept), through.KEPT + 1)
        through.pool.shutdown(wait=False, cancel_futures=True)
        s.shutdown()
        s.server_close()

    def test_login_stays_with_its_site(self):
        sent = []
        real = urllib.request.OpenerDirector.open
        urllib.request.OpenerDirector.open = lambda self, req, **k: sent.append(
            {k.lower() for k in req.headers}
        ) or real(self, req, **k)
        try:
            net.fetch(self.url + "/key", self.headers, "127.0.0.1").read()
            old, net.may_fetch = net.may_fetch, lambda *_: True
            try:
                net.fetch(self.url + "/key", self.headers, "elsewhere.example")
            except OSError:
                pass
            finally:
                net.may_fetch = old
        finally:
            urllib.request.OpenerDirector.open = real
        self.assertEqual(
            [("cookie" in h, "referer" in h) for h in sent], [(True, True), (False, True)]
        )


class Kept(Site):
    def test_the_keeper_puts_a_broken_video_back(self):
        import types

        loads, dir_ = [], tempfile.mkdtemp(dir=BASE)

        class Clock:
            now = 1000.0

            def time(self):
                return self.now

            def sleep(self, s):
                self.now += s
                script(self.now - 1000)

        class Media:
            def play_media(self, url, kind, **k):
                loads.append((round(clock.now - 1000), k["current_time"]))
                self.status = st("BUFFERING", None, k["current_time"])

        st = lambda state, why, at: types.SimpleNamespace(
            content_id=media.url,
            player_state=state,
            idle_reason=why,
            adjusted_current_time=at,
            current_time=at,
            duration=1300,
        )
        media, clock, servers, blind = Media(), Clock(), [], []
        media.url = None
        make = file_server.make_server

        def note_server(*a):
            servers.append(make(*a))
            return servers[-1]

        def script(t):
            if media.url is None:
                return
            if t < 100:
                media.status = st("PLAYING", None, t)
            elif t < 101:
                media.status = st("IDLE", "ERROR", 0)  # the player gave up
            elif 105 < t < 200:
                media.status = st("PLAYING", None, t - 5)
            elif 200 <= t and len(loads) < 2:
                media.status = st("BUFFERING", None, 195)  # and later it freezes
            elif 260 < t < 5000:
                cc.socket_client.is_connected = False
                servers[-1].asked = clock.now
                blind.append(t)
            elif t >= 5000:
                cc.socket_client.is_connected = True
                media.status = st("IDLE", "FINISHED", 0)

        cc = types.SimpleNamespace(
            media_controller=media,
            socket_client=types.SimpleNamespace(is_connected=True),
            wait=lambda s: None,
        )

        def found(*a, **k):
            return cc

        fake = types.ModuleType("pychromecast")
        fake.get_chromecast_from_host = found

        class Gone(Exception):
            pass

        def leave(code):
            raise Gone

        def tell(text, **k):
            media.url = json.loads(text)["video"]
            media.status = st("BUFFERING", None, 0)

        with (
            mock.patch.dict(sys.modules, pychromecast=fake),
            mock.patch.dict(os.environ, TV_STATE_DIR=dir_),
            mock.patch.object(keeper, "time", clock),
            mock.patch.object(keeper, "print", tell, create=True),
            mock.patch.object(file_server, "make_server", note_server),
            mock.patch.object(os, "_exit", leave),
            mock.patch.object(os, "dup2"),
            mock.patch.object(subprocess, "Popen"),
        ):
            with self.assertRaises(Gone):
                keeper.keep(
                    {
                        "url": self.url + "/v/master.m3u8",
                        "headers": {},
                        "kind": "hls",
                        "type": "application/x-mpegURL",
                        "title": "X 4",
                        "page": "https://p/4",
                        "ip": "127.0.0.1",
                        "tv": "127.0.0.1",
                        "at": 0,
                    }
                )
            said = Path(dir_, "events.jsonl").read_text()
        self.assertEqual([at for _, at in loads], [99, 195], "back at the same second, both times")
        self.assertTrue(230 <= loads[1][0] <= 233)
        self.assertIn("the player failed", said)
        self.assertIn("stuck for 30 seconds", said)
        self.assertGreater(blind[-1], 4900, "it stayed for as long as the TV was fetching")
