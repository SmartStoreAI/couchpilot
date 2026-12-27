# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What the tests share: a few made-up films, the `tv` command beside a stand-in TV, a living room, and a phone.

Nothing here touches a real TV. TV_FAKE names a JSON file that stands in for it, and every test has a state folder of
its own."""

import atexit
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from couchpilot import couch, settings
from couchpilot.browser import sites
from couchpilot.cast import player, stand_in, streams
from couchpilot.service import link, server
from couchpilot.service.app import App

ROOT = Path(__file__).resolve().parent.parent
TV = str(ROOT / "tv.py")
BASE = Path(tempfile.mkdtemp(prefix="tv-test-"))
FILM, OTHER = BASE / "videos/It's a film 🎬.mp4", BASE / "videos/Other.mkv"
atexit.register(shutil.rmtree, BASE)


def make_films() -> None:
    """An hour of one colour, twice, and some files that only look like videos. Made once for all tests."""
    if FILM.parent.exists():
        return
    FILM.parent.mkdir()
    colour = ["-f", "lavfi", "-i", "color=size=64x64:rate=1:duration=3600", "-pix_fmt", "yuv420p"]
    for film in (FILM, OTHER):
        subprocess.run(["ffmpeg", "-v", "error", *colour, str(film)], check=True)
    with open(OTHER, "ab") as f:
        f.write(bytes(3_000_000))  # the app's library leaves out files under 2 MB
    shutil.copy(FILM, FILM.parent / "rejected.mp4")
    (FILM.parent / "broken.mp4").write_text("junk")
    (FILM.parent / "code.ts").write_text("export const a = 1")
    (FILM.parent / "ok.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello\n")


class Command(unittest.TestCase):
    """Runs `tv` as a program of its own."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=BASE))
        self.fake = self.dir / "tv.json"

    def tv(self, *args, code=0, **env):
        r = subprocess.run(
            [TV, *map(str, args)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            env={
                **os.environ,
                "TV_FAKE": str(self.fake),
                "TV_STATE_DIR": str(self.dir / "state"),
                "TV_DIRS": str(FILM.parent),
                **env,
            },
        )
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def js(self, *args, **kw):
        return json.loads(self.tv(*args, "--json", **kw).stdout)

    def refused(self, exit_, code, *args, **kw):
        before = self.fake.read_bytes() if self.fake.exists() else None
        r = self.tv(*args, "--json", code=exit_, **kw)
        e = json.loads(r.stderr.splitlines()[-1])["error"]
        self.assertEqual((e["code"], r.stdout), (code, ""))
        self.assertTrue(e["next"], "a refusal ends in a command")
        self.assertEqual(
            before,
            self.fake.read_bytes() if self.fake.exists() else None,
            "a refusal changes nothing",
        )
        text = self.tv(*args, code=exit_, **kw).stderr
        self.assertIn("next: ", text.splitlines()[-1])
        return e


class Phone(Command):
    """The service, running in this process, and requests to it."""

    def setUp(self):
        super().setUp()
        self.old = dict(os.environ)
        os.environ.update(
            TV_FAKE=str(self.fake), TV_STATE_DIR=str(self.dir / "state"), TV_DIRS=str(FILM.parent)
        )

        self.key = settings.key()

        tv = link.Link()
        self.sofa = couch.Couch(tv, streams.inspect_all)
        self.server = server.make(App(tv, self.sofa), "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        os.environ.clear()
        os.environ.update(self.old)

    def ask(self, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        c.request(
            "POST" if body is not None else "GET",
            path,
            json.dumps(body) if body is not None else None,
            {k.replace("_", "-"): v for k, v in headers.items()},
        )
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data) if data and "json" in r.getheader(
            "Content-Type", ""
        ) else data

    def pair(self, code):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        c.request(
            "POST",
            "/api/pair",
            json.dumps({"code": code}),
            {"X-TV": "1", "User-Agent": "iPhone Safari"},
        )
        r = c.getresponse()
        r.read()
        c.close()
        return r.status, (r.getheader("Set-Cookie") or "").split(";")[0]


class LivingRoom(unittest.TestCase):
    """Everything behind the service, with a stand-in TV and a stand-in for the Chrome extension."""

    def setUp(self):
        self.dir, self.old = Path(tempfile.mkdtemp(dir=BASE)), dict(os.environ)
        os.environ.update(
            TV_FAKE=str(self.dir / "tv.json"),
            TV_STATE_DIR=str(self.dir / "state"),
            TV_DIRS=str(FILM.parent),
        )

        self.couch = couch.Couch(
            link.Link(),
            lambda streams: {
                "items": [
                    {"kind": "hls", "duration": 60, "height": 720, "url": s["url"]} for s in streams
                ]
            },
        )
        sites.add_site("shows.example")
        self.real, self.changed = player.change, []
        player.change = lambda name, opts, arg, *_: self.changed.append((opts, arg)) or {
            "effect": "updated",
            "tv": player.view(stand_in.StandInTV()),
        }

    def tearDown(self):
        player.change = self.real
        os.environ.clear()
        os.environ.update(self.old)

    def browser(self, page=None, streams=(), before=lambda: None, lands=None):
        """A stand-in for the extension: one tab that holds `page`, and starts `streams` at once."""
        moves = []

        def answer(op, timeout=45, **job):
            moves.append((op, job))
            if op == "open":
                before()
            at = (
                lands
                or job.get("url")
                or next(m[1]["url"] for m in reversed(moves) if m[0] == "open")
            )
            if op == "open":
                return {"tab": 1, "url": at, "title": "t"}
            if op == "streams":
                return {
                    "url": at,
                    "title": "t",
                    "streams": [{"url": u, "headers": {}} for u in streams],
                }
            if op == "run":
                return {
                    "results": [
                        {
                            "url": at,
                            "title": "t",
                            "text": "x",
                            "links": [],
                            **(page or {}),
                            "linked": (page or {}).get("linked", lambda f: False)(job["args"][0]),
                        }
                    ]
                    if job["name"] == "read"
                    else []
                }
            return {}

        self.couch.bridge.call = answer
        return moves

    def call(self, name, **args):
        r = self.couch.tools.call(name, args)
        return r.get("isError", False), r["content"][0].get("text", "")
