# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Plex and the Internet Archive."""

import json
import threading
import time

from couchpilot import refusals
from couchpilot.browser import sites
from couchpilot.libraries import archive, common, connected, jellyfin
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Libraries(LivingRoom):
    def test_a_plex_library(self):
        """Against a stand-in written from Plex's own documents: nobody here has a real one."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        said = []
        ep = lambda n, **k: {
            "ratingKey": str(10 + n),
            "type": "episode",
            "title": f"Part {n}",
            "grandparentTitle": "Harbor",
            "grandparentRatingKey": "9",
            "parentIndex": 1,
            "index": n,
            "duration": 1_300_000,
            **k,
        }
        media = lambda box, sound: [
            {
                "container": box,
                "videoCodec": "h264",
                "audioCodec": sound,
                "Part": [{"key": "/library/parts/3/file.mkv", "Stream": []}],
            }
        ]

        class Server(BaseHTTPRequestHandler):
            def answer(self):
                u = self.path.split("?")[0]
                said.append((self.command, self.path))
                n = int(self.headers.get("Content-Length") or 0)
                n and self.rfile.read(n)
                if self.headers.get("X-Plex-Token") != "secret-token":
                    return self.send_error(401)
                box = {
                    "/hubs/search": {
                        "Hub": [
                            {
                                "type": "show",
                                "Metadata": [
                                    {
                                        "ratingKey": "9",
                                        "type": "show",
                                        "title": "Harbor",
                                        "year": 2020,
                                        "thumb": "/t/9",
                                    }
                                ],
                            },
                            {"type": "actor", "Metadata": [{"title": "x"}]},
                        ]
                    },
                    "/library/metadata/9": {
                        "Metadata": [
                            {
                                "ratingKey": "9",
                                "type": "show",
                                "title": "Harbor",
                                "OnDeck": {"Metadata": ep(2)},
                            }
                        ]
                    },
                    "/library/metadata/9/allLeaves": {"Metadata": [ep(1), ep(2), ep(3)]},
                    "/library/metadata/12": {
                        "Metadata": [ep(2, viewOffset=61_000, Media=media("mkv", "aac"))]
                    },
                    "/library/metadata/13": {"Metadata": [ep(3, Media=media("avi", "dca"))]},
                    "/library/onDeck": {"Metadata": [ep(2)]},
                    "/library/recentlyAdded": {},
                }.get(u, {})
                body = json.dumps({"MediaContainer": box}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = answer

            def log_message(self, *_):
                pass

        s = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            common.save(
                lambda d: {
                    "archive": {"off": True},
                    "p1": {
                        "id": "p1",
                        "kind": "plex",
                        "name": "Den",
                        "url": f"http://127.0.0.1:{s.server_port}",
                        "token": "secret-token",
                    },
                }
            )
            self.assertEqual(
                [(i["ref"], i["about"]) for i in connected.search("harbor")],
                [("plex:p1:9", "2020, series")],
            )
            x = connected.stream("plex:p1:9")
            self.assertEqual(
                (x["title"], x["page"], x["at"], common.AFTER[x["page"]]),
                ("Harbor, S1 E2", "plex:p1:12", 61, "plex:p1:13"),
            )
            self.assertTrue(x["url"].endswith("/library/parts/3/file.mkv"))
            self.assertNotIn("secret", x["url"])
            self.assertIn(
                "/transcode/universal/start.m3u8",
                connected.stream("plex:p1:13")["url"],
                "sound the TV cannot play is converted",
            )
            self.assertIsNone(common.AFTER["plex:p1:13"])
            self.assertEqual([i["title"] for i in connected.shelf()["on"]], ["Harbor, S1 E2"])
            said.clear()
            connected.progress("plex:p1:12", 1290, 1300, over=True)
            self.assertEqual(
                [(m, p.split("?")[0]) for m, p in said],
                [("POST", "/:/timeline"), ("PUT", "/:/scrobble")],
            )
            self.assertTrue(sites.saved_site("plex:p1:12"))
            self.assertEqual(sites.next_page("plex:p1:12"), "plex:p1:13")
            self.assertFalse(sites.saved_site("https://plex.tv/x"))
            bad, out = self.call("find", words="harbor")
            self.assertFalse(bad)
            self.assertIn("plex:p1:9", out)
            self.assertNotIn("secret-token", out + json.dumps(connected.listed()))
            self.assertFalse(self.call("play", title="Harbor", url="plex:p1:9")[0])
            self.assertEqual(self.changed[-1][0]["at"], 61)
            s.shutdown()
            s.server_close()
            self.assertIn(
                "Den: Media server isn't responding",
                connected.shelf()["trouble"][0],
                "one that is asleep says so",
            )
            with self.assertRaises(refusals.Refusal):
                connected.stream("plex:gone:1")
        finally:
            common.AFTER.clear()

    def test_libraries_keep_to_what_is_free(self):
        asked = []
        real, archive.ask = (
            archive.ask,
            lambda url, *a, **k: asked.append(url)
            or {
                "response": {
                    "docs": [
                        {"identifier": "a", "title": "The House on Haunted Hill", "year": 1959},
                        {"identifier": "b", "title": "House On Haunted Hill (1959)", "year": 1959},
                    ]
                }
            },
        )
        try:
            self.assertEqual(len(archive.Archive().search("house")), 1)
            self.assertIn(f"TO+{time.localtime().tm_year - 96}", asked[0])
        finally:
            archive.ask = real
        for good, bad in (
            ("10.0.0.20", "ftp://x"),
            ("jelly.example:8920", "http://a:b@host"),
            ("https://films.example", ""),
        ):
            self.assertTrue(jellyfin.address(good).startswith("http"))
            with self.assertRaises(refusals.Refusal):
                jellyfin.address(bad)
        self.assertEqual(
            [
                common.fits(*x)
                for x in (
                    ("mov,mp4", "h264", ["aac"]),
                    ("mkv", "hevc", ["dts", "aac"]),
                    ("avi", "mpeg4", ["mp3"]),
                )
            ],
            [True, False, False],
        )
