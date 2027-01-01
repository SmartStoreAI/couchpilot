# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Our own browser, the real one, against a small site on this Mac that wants a sign-in."""

import json
import os
import pwd
import shutil
import subprocess
import sys
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

from couchpilot import settings
from couchpilot.browser import adverts, hands, sites
from couchpilot.refusals import Refusal
from couchpilot.videos import tracks
from tests.support import BASE, Phone

LOGIN = '<title>Sign in</title><form><input type="email"><input type="password"></form>'
TEASER = "<title>Members only</title><p>This one is for members.</p>"
PLAYER = """<title>Episode 1</title><p>Some words.</p><a href="/watch-2">Episode 2</a>
<iframe src="/frame" width="640" height="360"></iframe>"""
# Starts nothing until its button is pressed, and hides the kind of its stream from the address.
FRAME = """<button class="big-play" style="width:200px;height:200px"
onclick="fetch('/stream?token=1')">Play</button>"""

# A site that wants to see a person first: passed by a press at one place on the page.
CHECK = """<title>Just a moment...</title><p>Are you a person?</p>
<button style="position:fixed;left:25%;top:50%;width:50%;height:20%"
onclick="document.cookie='person=1; path=/'; location.reload()">I am</button>"""
BOXES = """<title>Boxes</title><form method="post" action="/sent"><input name="newsletter" placeholder="Your time">
</form><input name="runtime"><form method="post" action="/sent"><input name="s" id="user"><input type="password"></form>
<button aria-label="Open search" onclick="q.hidden=false">o</button>
<form method="post" action="/sent"><input hidden id="q" name="searchBox" placeholder="Search" onkeydown="
if(event.key==='Enter') out.append(' return pressed ')"></form><p id="out"></p><script>
for (const [n, e] of [['news', document.forms[0][0]], ['runtime', document.querySelector('[name=runtime]')],
['user', user], ['search', q]]) e.addEventListener('input', () => out.append(' ' + n + ': ' + e.value + ' '))
</script>"""
# Lets everyone in after a moment; and then its player is only there once its cover has been pressed.
MOMENT = """<title>Just a moment...</title><script>setTimeout(() => location.replace('/covered'), 3000)</script>"""
COVERED = """<title>Episode 1</title><iframe id="f" width="640" height="360"></iframe>
<div class="click-to-load" style="position:absolute;left:0;top:0;width:640px;height:360px"
onclick="this.remove(); f.src='/frame'">Click to load</div>"""
# The same under a name nobody knows: all that tells is the hand the mouse turns into there.
WRAPPED = """<title>Episode 1</title><iframe id="f" width="640" height="360"></iframe><button>Sub</button>
<div id="w" style="position:absolute;left:0;top:0;width:640px;height:360px;cursor:pointer">
<span>Show the film</span></div><div id="d" style="cursor:pointer">Delete my account</div>
<script>w.addEventListener('click', () => { w.remove(); f.src = '/frame'; })</script>"""
# Its subtitles are files of their own: one is named in the page, and its script fetches the other.
SUBTITLED = """<title>Episode 1</title><video><track kind="subtitles" srclang="en" label="English" src="/words/1">
<track kind="metadata" src="/words/sprites.vtt"></video><script>
fetch('/words/vie-2.srt').then(() => fetch('/stream?token=1'))</script>"""
ADVERTS = """<title>Episode 1</title><script src="/ads/pop.js"></script><p class="advert">Buy this</p><p>Some words.</p>"""


class Site(BaseHTTPRequestHandler):
    seen: list[tuple[str, dict]] = []
    guarded = False

    def log_message(self, *_):
        pass

    def do_GET(self):
        self.seen.append((self.path, dict(self.headers)))
        inside = "session=abc" in (self.headers.get("Cookie") or "")
        kind, extra, body = "text/html", [], PLAYER if inside else LOGIN
        if (
            self.path == "/enter"
        ):  # what a sign-in form would lead to; the cookie ends with the browser
            extra, body = (
                [("Set-Cookie", "session=abc; Path=/; HttpOnly")],
                "<title>Welcome</title>",
            )
        elif self.path == "/away":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_port}/")
            self.end_headers()
            return
        elif self.path == "/teaser" and not inside:
            body = TEASER
        elif self.path in ("/", "/guarded") and Site.guarded:
            body = PLAYER if "person=1" in (self.headers.get("Cookie") or "") else CHECK
        elif self.path in ("/moment", "/covered", "/wrapped"):
            body = {"/moment": MOMENT, "/covered": COVERED, "/wrapped": WRAPPED}[self.path]
        elif self.path == "/subtitled":
            body = SUBTITLED
        elif self.path.startswith("/words/"):
            kind, line = "text/plain", "00:00:01,000 --> 00:00:02,000"
            body = f"WEBVTT\n\n{line}\n{self.path}\n"
        elif self.path == "/boxes":
            body = BOXES
        elif self.path == "/stubborn":  # no adverts, no film
            body = '<title>Episode 1</title><script src="/ads/needed.js"></script>'
        elif self.path == "/ads/needed.js":
            kind, body = "text/javascript", "fetch('/stream?token=1')"
        elif self.path == "/adverts":
            body = ADVERTS
        elif self.path == "/frame":
            body = FRAME
        elif self.path.startswith("/stream"):
            kind, body = "application/vnd.apple.mpegurl", "#EXTM3U\n"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body.encode())


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("cc"), "needs a Mac's own engine")
class OwnBrowser(Phone):
    @classmethod
    def setUpClass(cls):
        # A name of its own, because WebKit files what it keeps under the program's name.
        cls.name = "couchpilot-test-" + uuid.uuid4().hex[:8]
        cls.program = Path(BASE) / cls.name
        source = str(settings.ROOT / "mac/browser.m")
        frameworks = ["-framework", "Cocoa", "-framework", "WebKit"]
        build = ["cc", "-DALONE", "-fobjc-arc", source, *frameworks, "-o", str(cls.program)]
        subprocess.run(build, check=True)
        cls.site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        Thread(target=cls.site.serve_forever, daemon=True).start()
        cls.at = f"http://127.0.0.1:{cls.site.server_port}"
        cls.kept = Path(pwd.getpwuid(os.getuid()).pw_dir) / "Library/WebKit" / cls.name

    @classmethod
    def tearDownClass(cls):
        cls.site.shutdown()
        cls.site.server_close()
        shutil.rmtree(cls.kept, ignore_errors=True)

    def setUp(self):
        super().setUp()
        sites.add_site(self.at)
        self.start()
        self.bridge.for_ours("sign_out", host="127.0.0.1")

    def tearDown(self):
        self.stop()
        super().tearDown()

    def start(self):
        port = str(self.server.server_port)
        self.running = subprocess.Popen([self.program, port, settings.key()])
        self.bridge.own.seen = 0
        end = time.time() + 15
        while not self.bridge.own.answers(5) and time.time() < end:
            time.sleep(0.1)
        self.assertTrue(self.bridge.own.answers(5), "it asks for work")

    def stop(self):
        self.running.terminate()
        self.running.wait(10)

    @property
    def bridge(self):
        return self.sofa.bridge

    def test_a_sign_in_is_asked_for_once_kept_and_forgotten(self):
        with self.assertRaises(Refusal) as no:
            hands.read(self.bridge, self.at + "/watch-1")
        self.assertEqual(no.exception.code, "signed_out")

        hands.read(self.bridge, self.at + "/enter")  # in place of the person's window
        page = hands.read(self.bridge, self.at + "/watch-1")
        self.assertEqual(page["title"], "Episode 1")
        self.assertEqual(page["links"], [["Episode 2", self.at + "/watch-2"]])

        self.assertEqual(self.kept.stat().st_mode & 0o777, 0o700, "nobody else's to read")
        time.sleep(1)
        self.stop()  # the Mac restarts; the site had said "until the browser is closed"
        self.start()
        self.assertEqual(hands.read(self.bridge, self.at + "/watch-1")["title"], "Episode 1")

        self.bridge.for_ours("sign_out", host="127.0.0.1")
        with self.assertRaises(Refusal) as no:
            hands.read(self.bridge, self.at + "/watch-1")
        self.assertEqual(no.exception.code, "signed_out")

    def test_a_player_behind_a_cover_after_a_moments_wait(self):
        page = hands.play(self.bridge, self.at + "/moment")
        self.assertEqual((page["title"], len(page["streams"])), ("Episode 1", 1))

    def test_subtitles_that_are_files_of_their_own(self):
        words = hands.play(self.bridge, self.at + "/subtitled")["words"]
        made = tracks.ready(words)
        self.assertEqual([t["label"] for t in made], ["English", "Vietnamese"])
        self.assertIn("/words/1", Path(made[0]["file"]).read_text())
        # What the page does not hand over, such as a very long one, the Mac asks for; but never at home for a page.
        self.assertTrue(all(w["text"] for w in words))

    def test_a_cover_nobody_knows_is_named_and_can_be_pressed(self):
        with hands.Tab(self.bridge, self.at + "/wrapped") as tab:
            named = tab.buttons()
        self.assertIn('<page>"Show the film", "Sub"</page>', named)
        page = hands.play(self.bridge, self.at + "/wrapped", ["Show the film"])
        self.assertEqual(len(page["streams"]), 1)

    def test_a_check_for_a_person_is_shown_to_the_person(self):
        """Not passed by us, and not left in a page that nobody sees: the person sees it, on the Mac and on their phone,
        and presses there themselves. The window closes once the site is satisfied."""
        with mock.patch.object(Site, "guarded", True), mock.patch.object(hands, "PASSES", 1):
            page = self.at + "/guarded"
            for work in (hands.read, hands.play):
                with self.assertRaises(Refusal) as no:
                    work(self.bridge, page)
                self.assertEqual(no.exception.code, "human_check")
            phone = {"X_Key": self.key, "X_TV": "1"}
            self.assertEqual(self.ask("/api/check", {"x": 0.5, "y": 0.6}, **phone)[0], 409)
            came = []
            reading = lambda: came.append(
                self.sofa.playback.past_check(page, lambda: hands.read(self.bridge, page))
            )
            waiting = Thread(target=reading)
            waiting.start()
            end = time.time() + 10
            while self.ask("/api/check", None, **phone)[0] != 200 and time.time() < end:
                time.sleep(0.1)
            time.sleep(1)
            self.assertEqual(self.sofa.on_mac["host"], "127.0.0.1")
            self.assertEqual(self.ask("/api/check", {"x": 0.05, "y": 0.05}, **phone)[0], 200)
            time.sleep(1)
            self.assertEqual(came, [], "beside it is beside it")
            self.assertEqual(self.ask("/api/check", {"x": 0.5, "y": 0.6}, **phone), (200, {}))
            waiting.join(15)
            self.assertEqual([p["title"] for p in came], ["Episode 1"])
            self.assertIsNone(self.sofa.on_mac)

    def test_adverts_are_neither_loaded_nor_seen(self):
        page = self.at + "/adverts"
        self.assertIn("Buy this", hands.read(self.bridge, page)["text"])
        made = adverts.rules(["/ads/pop.js$script\n##.advert"])
        (adverts.folder() / "rules-test.json").write_text(json.dumps(made))
        Site.seen.clear()
        said = hands.read(self.bridge, page)["text"]
        self.assertEqual(("Buy this" in said, "Some words." in said), (False, True))
        self.assertNotIn("/ads/pop.js", [path for path, _ in Site.seen])

    def test_only_a_search_box_is_typed_into(self):
        """Not the newsletter's field, not a sign-in, and a form that sends something in is not submitted."""
        page = self.at + "/boxes"
        with hands.Tab(self.bridge, page) as tab:
            self.assertFalse(
                tab.first("seek", "Metropolis", False),
                "it is hidden, and its button is pressed first",
            )
            time.sleep(0.3)
            self.assertTrue(tab.first("seek", "Metropolis", False))
            typed = tab.first("read", "")["text"]
            self.assertIn("search: Metropolis", typed)
            for other in ("news: Metropolis", "runtime: Metropolis", "user: Metropolis"):
                self.assertNotIn(other, typed)
            self.assertTrue(tab.first("enter", "Metropolis"))
            time.sleep(0.5)
            self.assertIn("return pressed", tab.first("read", "")["text"])
            self.assertEqual([p for p, _ in Site.seen if p.startswith("/sent")], [])
            self.assertFalse(
                tab.first("enter", "Something else"), "what is in the box is not what was typed"
            )

    def test_a_player_that_needs_its_adverts_gets_them(self):
        made = adverts.rules(["/ads/needed.js$script"])
        (adverts.folder() / "rules-needed.json").write_text(json.dumps(made))
        found = hands.play(self.bridge, self.at + "/stubborn")
        self.assertEqual([s["url"].split("?")[0] for s in found["streams"]], [self.at + "/stream"])

    def test_a_sign_in_is_brought_over_from_chrome(self):
        cookie = {
            "name": "session",
            "value": "abc",
            "domain": "127.0.0.1",
            "path": "/",
            "httpOnly": True,
        }
        foreign = {**cookie, "domain": "accounts.example"}
        answers = {
            "open": {"tab": 1},
            "cookies": {"cookies": [cookie, foreign]},
            "run": {"results": [{"token": "t-1"}]},
        }

        def chrome():
            while self.bridge.chrome:
                job = self.bridge.next()
                result = (
                    {"results": [False]}
                    if job.get("name") == "wall"
                    else answers.get(job.get("op"), {})
                )
                self.bridge.done({"id": job.get("id"), "result": result})

        Thread(target=chrome, daemon=True).start()
        body = {"sign_in": "127.0.0.1", "from_chrome": True}
        code, said = self.ask("/api/sites", body, X_Key=self.key, X_TV="1")
        self.assertEqual((code, said["sites"][0]["signed_in"]), (200, True), said)
        self.assertNotIn("abc", str(said), "and the cookie is not told to the page")
        with mock.patch.object(self.bridge, "in_chrome", set()):
            self.assertEqual(hands.read(self.bridge, self.at + "/watch-1")["title"], "Episode 1")
            self.assertFalse(self.bridge.in_chrome, "read in our own browser")
        with hands.Tab(self.bridge, self.at + "/watch-1") as tab:
            self.assertEqual(tab.first("stored"), {"token": "t-1"})

    def test_a_removed_site_leaves_nothing_behind(self):
        hands.read(self.bridge, self.at + "/enter")
        self.assertFalse(
            sites.sites()[0].get("signed_in"), "nobody pressed Sign In; it knows them all the same"
        )
        self.ask("/api/sites", {"remove": "127.0.0.1"}, X_Key=self.key, X_TV="1")
        sites.add_site(self.at)
        with self.assertRaises(Refusal) as no:
            hands.read(self.bridge, self.at + "/watch-1")
        self.assertEqual(no.exception.code, "signed_out")

    def test_signing_out_keeps_what_another_site_needs(self):
        hands.read(self.bridge, self.at + "/enter")
        self.bridge.for_ours("sign_out", host="127.0.0.1", keep=["127.0.0.1"])
        self.assertEqual(hands.read(self.bridge, self.at + "/watch-1")["title"], "Episode 1")

    def test_a_player_in_a_frame_is_started_and_its_stream_found(self):
        hands.read(self.bridge, self.at + "/enter")
        Site.seen.clear()
        found = hands.play(self.bridge, self.at + "/watch-1")["streams"]
        self.assertEqual(
            [(s["url"], s["hls"]) for s in found], [(self.at + "/stream?token=1", True)]
        )
        said = found[0]["headers"]
        self.assertEqual(said["Referer"], self.at + "/frame")
        self.assertIn("session=abc", said["Cookie"], "the TV's request has to look like the page's")
        self.assertIn("CouchPilot", said["User-Agent"], "it says who it is")
        real = next(h for path, h in Site.seen if path.startswith("/stream"))
        self.assertEqual(
            (real["User-Agent"], real["Referer"]), (said["User-Agent"], said["Referer"])
        )

    def test_a_site_that_shows_strangers_something_else(self):
        with self.assertRaises(Refusal) as no:
            hands.play(self.bridge, self.at + "/teaser")
        self.assertEqual(no.exception.code, "signed_out", "said as what it most likely is")
        sites.set_signed_in("127.0.0.1", True)
        with self.assertRaises(Refusal) as no:
            hands.play(self.bridge, self.at + "/teaser")
        self.assertEqual(
            no.exception.code, "no_stream", "signed in, it is just a page without a video"
        )

    def test_it_stays_on_saved_sites(self):
        for url in (self.at + "/away", "http://localhost:1/", "file:///etc/hosts"):
            with self.assertRaises(Refusal) as no:
                hands.read(self.bridge, url)
            self.assertIn("not saved", no.exception.message)
