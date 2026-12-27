# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What is in front on the Mac, on its way to the TV."""

import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from couchpilot import refusals, settings
from couchpilot.agent import tools
from couchpilot.cast import stand_in
from couchpilot.sending import front, mirror, sender
from tests.support import BASE, LivingRoom, make_films

setUpModule = make_films


class Sending(LivingRoom):
    def test_what_is_in_front_goes_the_best_way(self):
        launched, calls = [], []
        self.couch.clicker = type(
            "C",
            (),
            {
                "launch": lambda s, w: launched.append(w),
                "status": lambda s: {"connected": True, "on": True, "app": None},
            },
        )()
        web = {}
        self.couch.bridge.call = lambda op, **k: calls.append(op) or (web if op == "front" else {})
        old = front.front, mirror.screen
        front.front, mirror.screen = (
            lambda: ("com.google.Chrome", "Google Chrome"),
            lambda want: f"screen {want}",
        )
        try:
            web.update(
                tab=7,
                url="https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=x",
                title="Song",
                video={"at": 83.4, "area": 1, "length": 200},
                streams=[],
            )
            self.assertIn("at 0:01:23", sender.send(self.couch))
            self.assertEqual(
                (launched.pop(), calls[-1]),
                ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=83s", "pause"),
            )
            web.update(url="https://www.netflix.com/watch/81948057?trackId=1")
            self.assertIn("Netflix", sender.send(self.couch))
            self.assertIn("81948057", launched.pop())
            web.update(url="https://www.netflix.com/browse")
            self.assertEqual(sender.send(self.couch), "screen toggle")
            web.update(
                url="https://films.example/x",
                title="A film",
                streams=[{"url": "https://cdn.example/a.m3u8", "headers": {}}],
                video={"at": 600, "area": 1, "length": 1200},
            )
            self.assertEqual(sender.send(self.couch), "Playing A film")
            self.assertEqual(self.changed[-1][0]["at"], 600)
            self.assertNotIn(
                "https://films.example/x",
                self.couch.playback.streams,
                "not one of their saved sites: not kept",
            )
            asked = front.script
            front.script = lambda app, words, wait=20: "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            web.clear()
            web["elsewhere"] = True
            self.assertIn(
                "YouTube",
                sender.send(self.couch),
                "another profile is in front: its address is enough for YouTube",
            )
            front.script = lambda *a, **k: "https://x.com/home"
            self.assertEqual(sender.send(self.couch), "screen toggle")
            web["elsewhere"] = False
            self.assertEqual(sender.send(self.couch), "screen toggle", "a page of Chrome's own")
            front.script = asked
            front.front = lambda: ("com.apple.loginwindow", "loginwindow")
            with self.assertRaises(refusals.Refusal):
                sender.send(self.couch)
        finally:
            front.front, mirror.screen = old
        helper = Path(BASE) / "helper"
        log = Path(BASE) / "helper.log"
        os.environ["COUCH_APP"] = str(helper)
        named = settings.env
        settings.env = lambda k: "Den TV" if k == "TV_NAME" else named(k)
        try:
            helper.write_text(
                f'#!/bin/sh\necho "$2 $3" >> "{log}"\n[ "$2" != toggle ] || {{ echo "Allow it first." >&2; exit 1; }}\necho on\n'
            )
            helper.chmod(0o755)
            mirror.make_room()
            self.assertEqual(
                [line.split()[0] for line in log.read_text().splitlines()],
                ["state", "off"],
                "a video takes the TV back from the mirrored screen",
            )
            with self.assertRaises(refusals.Refusal) as no:
                mirror.screen("toggle")
            self.assertEqual(no.exception.message, "Allow it first.")
        finally:
            del os.environ["COUCH_APP"]
            settings.env = named
        for url, want in (
            ("https://youtu.be/dQw4w9WgXcQ?t=90", ("dQw4w9WgXcQ", 90)),
            ("https://www.youtube.com/shorts/dQw4w9WgXcQ", ("dQw4w9WgXcQ", 0)),
            ("https://www.youtube.com/feed/subscriptions", None),
            ("https://notyoutube.com/watch?v=dQw4w9WgXcQ", None),
        ):
            self.assertEqual(sender.youtube(url), want, url)
        for url, want in (
            ("https://www.hulu.com/watch/abc-123", "Hulu"),
            ("https://www.amazon.com/gp/video/detail/B0X", "Prime Video"),
            ("https://www.amazon.com/dp/B0X", None),
            ("https://evilnetflix.com/watch/81948057", None),
            ("https://www.netflix.com/login/help", None),
        ):
            self.assertEqual(sender.service(url), want, url)
        self.assertNotIn("send", {x["name"] for x in tools.TOOLS}, "a person's button only")

    def test_pictures_and_pages(self):
        import http.client as h

        folder = Path(tempfile.mkdtemp(dir=BASE))
        deck = self.couch.deck
        for n, c in enumerate(("red", "blue", "green")):
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color={c}:s=2400x1600",
                    "-frames:v",
                    "1",
                    str(folder / f"{n}.png"),
                ],
                check=True,
            )
        got = lambda: (
            lambda u: (lambda c: (c.request("GET", u.path), c.getresponse())[1])(
                h.HTTPConnection(u.netloc, timeout=5)
            )
        )(urlsplit(stand_in.StandInTV().s["url"]))
        self.assertIn("3 photos", sender.send_files(self.couch, [str(folder)]))
        r = got()
        self.assertEqual(
            (r.status, r.getheader("Content-Type"), r.read(2)), (200, "image/jpeg", b"\xff\xd8")
        )
        first = stand_in.StandInTV().s["url"]
        self.assertEqual(deck.view(first), {"title": "3 photos", "at": 1, "of": 3, "auto": 0})
        deck.step(1)
        deck.step(1)
        deck.step(1)
        self.assertEqual(deck.at, 2, "it stops at the last")
        self.assertNotEqual(stand_in.StandInTV().s["url"], first)
        u = urlsplit(first)
        c = h.HTTPConnection(u.netloc, timeout=5)
        c.request("GET", u.path)
        self.assertEqual(c.getresponse().status, 404, "only what is showing can be fetched")
        deck.play(1)
        time.sleep(2.2)
        self.assertNotEqual(deck.at, 2, "and by itself it goes round")
        deck.play(0)
        pdf = folder / "talk.pdf"
        subprocess.run(
            ["/usr/bin/sips", "-s", "format", "pdf", str(folder / "0.png"), "--out", str(pdf)],
            capture_output=True,
            check=True,
        )
        self.assertIn("talk", sender.send_files(self.couch, [str(pdf)]))
        self.assertEqual((deck.of, got().status), (1, 200))
        room = deck.folder
        deck.shown -= 60
        self.assertIsNone(deck.view("http://something/else"), "the TV shows something else now")
        self.assertFalse(room.exists(), "and nothing is left behind")
        with self.assertRaises(refusals.Refusal):
            sender.send_files(self.couch, [str(Path(__file__))])
        with self.assertRaises(refusals.Refusal):
            deck.step(1)
