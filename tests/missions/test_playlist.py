# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The playlist: what follows what, and that nobody loses theirs."""

import io
import json
import threading
import time
from unittest import mock

from couchpilot.browser.sites import saved_site
from couchpilot.catalogue import web
from couchpilot.missions import playlist
from couchpilot.refusals import Refusal
from couchpilot.service.routes import playlist as door
from tests.support import LivingRoom, make_films

setUpModule = make_films
TUBE = "https://www.youtube.com/watch?v="
SITE = "https://shows.example/show/"
IDLE = {
    "state": "idle",
    "title": None,
    "position": None,
    "duration": None,
    "app": None,
    "page": None,
    "file": None,
}


def tube(letter):
    return {"title": letter, "video": TUBE + letter * 11}


def page(n):
    return {"title": f"Show {n}", "url": f"{SITE}tap-{n}"}


class Playlists(LivingRoom):
    def setUp(self):
        super().setUp()
        self.line, self.played, self.bad = self.couch.lineup, [], set()
        self.line.find_covers = lambda items: None
        self.now = dict(IDLE)
        self.couch.state = lambda: dict(self.now)
        self.couch.launch = lambda app, v: self.put(v, app="YouTube", title=v[-1])
        self.couch.playback.start = self.start
        self.couch.playback.find_stream = lambda url, quiet=False: self.looked.append(url)
        self.looked = []

    def start(self, title, url=None, file=None, wanted=lambda: True):
        if url in self.bad:
            raise Refusal("no_stream", "No video started")
        self.put(url or file, app="Default Media Receiver", title=title, page=url, file=file)
        return {"tv": dict(self.now)}

    def put(self, what, **s):
        self.played.append(what)
        self.now = {**IDLE, "state": "playing", "position": 5, "duration": 100, **s}

    def tick(self, finished=False, **s):
        self.line.began = 0
        self.now |= s
        return self.line.tick(dict(self.now), finished)

    def titles(self):
        return [i["title"] for i in self.line.items]

    def do(self, do, **said):
        return door.change(mock.Mock(couch=self.couch), mock.Mock(said={"do": do, **said}))

    def spud(self, items, **more):
        r = self.couch.tools.call("lineup", {"name": "n", "items": items, **more})
        return r.get("isError", False), r["content"][0]["text"]

    def test_one_follows_the_other_and_then_it_stops(self):
        self.line.set("n", [tube("a"), page(1), tube("b")])
        self.assertFalse(self.tick())
        self.tick(position=80)
        self.assertTrue(self.tick(title="What YouTube chose next", position=0))
        self.assertTrue(self.tick(finished=True, state="idle"))
        self.assertEqual(self.played, [TUBE + "a" * 11, page(1)["url"], TUBE + "b" * 11])
        self.assertTrue(self.tick(position=98), "it has seen to what comes next: nothing")
        self.assertEqual(
            (self.line.on, len(self.line.items)), (False, 3), "and it can be played again"
        )
        self.line.repeat(True)
        self.line.go(self.line.items[2]["id"])
        self.tick()
        self.tick(position=98)
        self.assertEqual(self.played[-1], TUBE + "a" * 11, "round and round")

    def test_adding_while_something_plays_puts_it_after_that(self):
        self.start("Show 1", page(1)["url"])
        view = self.do("add", items=[tube("a")])
        self.assertEqual((self.titles(), view["at"], view["on"]), (["Show 1", "a"], 0, True))
        self.assertEqual((view["said"], view["next"]), ("Added to playlist", "a"))
        self.do("add", items=[tube("b")], soon=True)
        self.assertEqual(self.titles(), ["Show 1", "b", "a"])
        self.assertEqual(len(self.played), 1, "what is on is left alone")
        self.tick(finished=True)
        self.assertEqual(self.played[-1], TUBE + "b" * 11)

    def test_somebody_elses_film_plays_and_the_playlist_waits(self):
        self.line.set("n", [page(1), page(2), page(3)])
        self.start("Other", "https://shows.example/other")
        self.assertFalse(self.tick())
        self.assertEqual((self.line.on, len(self.line.items), self.line.place()), (False, 3, 0))
        self.do("add", items=[page(4)])
        self.assertEqual(self.titles(), ["Show 1", "Other", "Show 2", "Show 3", "Show 4"])
        self.do("resume")
        self.assertEqual(self.line.place(), 1)

    def test_what_will_not_play_is_passed_over_and_says_why(self):
        self.bad = {page(2)["url"]}
        self.line.set("n", [page(1), page(2), page(3)])
        self.tick(finished=True)
        self.assertEqual(self.played, [page(1)["url"], page(3)["url"]])
        self.assertEqual(self.line.view()["items"][1]["trouble"], "No video started")
        with self.assertRaises(Refusal):
            self.do("go", id=self.line.items[1]["id"])
        self.assertEqual(
            (self.line.place(), self.line.on), (2, True), "a tap on it changes nothing"
        )

    def test_it_is_still_there_after_a_restart(self):
        self.line.set("n", [page(1), page(2)])
        again = playlist.Playlist(self.couch)
        again.began = 0
        self.assertEqual((again.on, again.place(), len(again.items)), (True, 0, 2))
        again.tick(dict(self.now), True)
        self.assertEqual(self.played[-1], page(2)["url"])

    def test_order_removal_and_undo(self):
        self.line.set("n", [page(n) for n in range(1, 6)])
        ids = [i["id"] for i in self.line.items]
        self.do("move", id=ids[4], after=ids[0])
        self.assertEqual(self.titles(), ["Show 1", "Show 5", "Show 2", "Show 3", "Show 4"])
        token = self.do("drop", id=ids[1])["undo"]
        self.do("add", items=[page(9)])  # another phone, in between
        with self.assertRaises(Refusal):
            self.do("drop", id=ids[0])
        with self.assertRaises(Refusal):  # another phone was quicker
            self.do("drop", id=ids[1])
        self.do("undo", token=token)
        self.assertEqual(
            self.titles(), ["Show 1", "Show 5", "Show 2", "Show 3", "Show 4", "Show 9"]
        )
        with self.assertRaises(Refusal):
            self.do("undo", token=token)
        self.do("drop", id=self.line.items[5]["id"])
        self.do("shuffle")
        self.assertEqual((self.titles()[0], len(set(self.titles()))), ("Show 1", 5))
        token = self.do("clear")["undo"]
        self.assertEqual(self.titles(), ["Show 1"], "what is on stays")
        self.assertEqual(len(self.do("undo", token=token)["items"]), 5)
        self.assertEqual(self.line.place(), 0)
        self.now = dict(IDLE)
        self.line.at = ids[3]
        gone = self.do("clear")
        self.assertEqual(gone["count"], 0, "nothing is on")
        self.assertEqual(
            self.do("undo", token=gone["undo"])["at"], self.line.place(ids[3]), "where it was"
        )
        self.assertGreater(self.line.place(), 0)

    def slowly(self):
        """Playback that takes until it is told to go on, and then asks whether it is still wanted."""
        begun, go_on = threading.Event(), threading.Event()

        def start(title, url=None, file=None, wanted=lambda: True):
            begun.set()
            go_on.wait(5)
            if not wanted():
                raise Refusal("stopped", "Canceled before it reached the TV")
            return self.start(title, url, file)

        self.couch.playback.start = start
        return begun, go_on

    def test_a_tap_on_what_is_gone_does_not_stop_the_playlist(self):
        self.line.set("n", [page(1), page(2)])
        begun, go_on = self.slowly()
        opening = threading.Thread(target=self.line.step)
        opening.start()
        begun.wait(5)
        with self.assertRaises(Refusal):
            self.do("go", id="gone")
        go_on.set()
        opening.join(5)
        self.assertEqual((self.played[-1], self.line.opening), (page(2)["url"], None))
        self.assertTrue(self.tick(finished=True), "and it still sees the end")

    def test_what_was_cleared_while_it_loads_does_not_start(self):
        begun, go_on = self.slowly()
        opening = threading.Thread(target=self.line.set, args=("n", [page(1), page(2)]))
        opening.start()
        begun.wait(5)
        self.do("clear")
        go_on.set()
        opening.join(5)
        self.assertEqual((self.played, self.line.on, self.line.items), ([], False, []))

    def test_a_video_somebody_chose_on_youtube_is_theirs(self):
        self.line.set("n", [{**tube("a")}, page(1)])
        self.tick(position=30, duration=600)
        self.assertFalse(self.tick(title="Chosen", position=0))
        self.assertEqual((self.line.on, len(self.played)), (False, 1))

    def test_a_stream_of_no_known_page_is_not_ours(self):
        self.line.set("n", [page(1), page(2)])
        self.put("x", app="Default Media Receiver", title="Other")
        self.tick()
        self.assertFalse(self.line.on)

    def test_an_address_is_never_a_name_to_search_for(self):
        with mock.patch.object(playlist.titles, "poster", side_effect=AssertionError):
            self.assertIsNone(
                playlist.cover({"title": "new.example", "url": "https://new.example/?k=1"})
            )
            self.assertIsNone(playlist.cover({"title": "https://new.example/?k=1", "url": "x"}))

    def test_kept_under_a_name(self):
        self.line.set("n", [page(1), tube("a")])
        self.do("save", name="Friday")
        self.do("save", name="friday")
        self.do("clear")
        kept = self.do("add", items=[page(9)])["saved"]
        self.assertEqual([(p["name"], p["count"]) for p in kept], [("friday", 2)])
        self.do("load", id=kept[0]["id"])
        self.assertEqual((self.titles(), self.line.place()), (["Show 1", "a"], 0))
        self.assertEqual(self.do("forget", id=kept[0]["id"])["saved"], [])

    def test_the_rest_of_the_show(self):
        show = [[f"{n:02}", f"{SITE}tap-{n:02}-{n * 7}"] for n in range(1, 5)]
        self.browser({"links": show, "title": "Tập 02 Show"})
        self.start("Show – Episode 2", show[1][1])
        self.assertEqual(self.do("rest")["said"], "2 videos added to playlist")
        self.assertEqual(
            self.titles(), ["Show – Episode 2", "Show – Episode 3", "Show – Episode 4"]
        )

    def test_the_next_ones_video_is_looked_up_early(self):
        self.line.set("n", [page(1), page(2)])
        self.tick(position=5, duration=1000)
        self.assertEqual(self.looked, [])
        self.tick(position=900)
        self.tick(position=902)
        end = time.time() + 2
        while not self.looked and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(self.looked, [page(2)["url"]])

    def test_links(self):
        def row(letter, title, length):
            return {
                "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
                "contentId": letter * 11,
                "metadata": {"lockupMetadataViewModel": {"title": {"content": title}}},
                "contentImage": {"overlays": [{"badge": {"text": length}}]},
            }

        rows = {"contents": [{"x": row("a", "One", "3:16")}, {"x": row("b", "Two", "1:00:05")}]}
        feed = f"<script>var ytInitialData = {json.dumps(rows)};</script>".encode()
        with mock.patch.object(web, "visit", lambda url: io.BytesIO(feed)):
            said = self.do("link", link="https://www.youtube.com/playlist?list=PLabcdefghijklm")
        self.assertEqual(
            (said["said"], self.titles()), ("2 videos added to playlist", ["One", "Two"])
        )
        with mock.patch.object(web, "answer", lambda url: {"title": "Song"}):
            self.do("link", link="https://youtu.be/ccccccccccc?si=x")
        self.assertEqual(self.titles()[-1], "Song")
        self.browser({"title": "New Show 1"})
        self.do("link", link="https://new.example/a/1")
        self.assertTrue(saved_site("https://new.example/"))
        self.assertEqual(self.titles()[-1], "New Show 1")
        for wrong in ("javascript:alert(1)", "file:///etc/passwd", "hello", ""):
            with self.assertRaises(Refusal):
                self.do("link", link=wrong)

    def test_spudnik_adds_without_touching_what_is_on(self):
        self.start("Show 1", page(1)["url"])
        failed, said = self.spud([page(2)], add="end")
        self.assertFalse(failed, said)
        self.assertEqual((self.titles(), len(self.played)), (["Show 1", "Show 2"], 1))
        evil = {"title": "x", "url": "https://evil.example/"}
        self.assertTrue(self.spud([evil], add="end")[0])
        failed, said = self.spud([evil, tube("a")])
        self.assertTrue(failed and "At least two" in said)

    def test_next_on_the_remote_is_the_next_in_the_playlist(self):
        self.line.set("n", [page(1), tube("a")])
        self.couch.do(["next"])
        self.assertEqual(self.played[-1], TUBE + "a" * 11)


del LivingRoom
