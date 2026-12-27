# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Web video: found on a page, kept, prepared ahead, and carried on."""

from couchpilot import refusals
from couchpilot.cast import player
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Playback(LivingRoom):
    def test_a_tab_that_wandered_off_is_not_played(self):
        self.browser(
            streams=["https://ads.evil.example/a.m3u8"], lands="https://ads.evil.example/x"
        )
        self.assertTrue(self.call("play", title="x", url="https://shows.example/tap-1")[0])
        self.assertEqual(self.changed, [])

    def test_stop_reaches_a_play_under_way(self):
        self.browser(
            streams=["https://cdn.example/a.m3u8"],
            before=lambda: setattr(self.couch.chat, "turn", self.couch.chat.turn + 1),
        )
        self.assertIn(
            "Canceled", self.call("play", title="x", url="https://shows.example/tap-1")[1]
        )
        self.assertEqual(self.changed, [])
        self.browser(streams=["https://cdn.example/a.m3u8"])
        self.assertFalse(self.call("play", title="x", url="https://shows.example/tap-1")[0])
        self.assertEqual(len(self.changed), 1)

    def test_the_next_page_must_be_linked(self):
        self.browser()
        with self.assertRaises(refusals.Refusal):
            self.couch.playback.follow("https://shows.example/film/456")

    def test_the_show_goes_on_only_when_the_tv_is_free(self):
        moves = self.browser(
            {"linked": lambda find: find == "https://shows.example/a/ep-2"},
            ["https://cdn.example/a.m3u8"],
        )

        def front():
            raise refusals.Refusal("tv_unreachable", "debugging is off")

        self.couch.front = front
        self.couch.playback.follow("https://shows.example/a/ep-1?server=2", on_its_own=True)
        self.assertEqual(
            [m[1]["url"] for m in moves if m[0] == "open"],
            ["https://shows.example/a/ep-1?server=2", "https://shows.example/a/ep-2?server=2"],
        )
        self.assertEqual(self.changed[0][0], {"at": 0, "if-rev": "idle"})
        fronts = iter(["com.google.android.apps.mediashell", "com.netflix.ninja"])
        self.couch.front = lambda: (next(fronts), "")
        with self.assertRaises(refusals.Refusal):
            self.couch.playback.follow("https://shows.example/a/ep-1", on_its_own=True)
        self.assertEqual(len(self.changed), 1, "Netflix was opened while Chrome was looking")

    def test_the_next_one_is_warm_before_the_end(self):
        page, nxt = "https://shows.example/x/tap-4", "https://shows.example/x/tap-5"
        made = []

        class Alive:
            def poll(self):
                return None

        class Tv:
            def keeper(self, src):
                made.append(src)
                return (Alive(), {"video": "v", "type": "t", "subs": None})

        real, player.prepare = (
            player.prepare,
            lambda url, opts, stream: {"url": url, "title": "t", "at": opts["at"]},
        )
        self.couch.link.get = lambda: Tv()
        try:
            self.couch.playback.warm_next(page)
            self.assertEqual(made, [], "nothing is known of the next one")
            self.couch.playback.linked.add(nxt)
            self.couch.playback.keep_stream(
                nxt, {"url": "https://cdn.example/5", "headers": {}, "title": "X 5", "page": nxt}
            )
            self.couch.playback.warm_next(page)
            self.couch.playback.warm_next(page)
            self.assertEqual([m["early"] for m in made], [100], "once")
        finally:
            player.prepare = real
        seen = []
        player.change = lambda cmd, opts, arg, tv_, stream: seen.append(stream) or {
            "effect": "updated"
        }
        self.couch.playback.start("X 5", nxt, at=0)
        self.couch.playback.start("X 5", nxt, at=0)
        self.assertEqual(
            [("keeper" in x, x.get("prepared", {}).get("title")) for x in seen],
            [(True, "X 5"), (False, None)],
        )

    def test_the_second_time_needs_no_chrome(self):
        moves = self.browser(streams=["https://cdn.example/a.m3u8"])
        page = "https://shows.example/x/tap-4"
        self.assertFalse(self.call("play", title="X 4", url=page)[0])
        self.assertTrue(moves)
        moves.clear()
        self.assertFalse(self.call("play", title="X 4", url=page)[0])
        self.assertEqual((moves, len(self.changed)), ([], 2))
        change, player.change = (
            player.change,
            lambda cmd, opts, arg, *a: (_ for _ in ()).throw(
                refusals.Refusal("site_unreachable", "expired")
            )
            if not moves
            else change(cmd, opts, arg),
        )
        self.assertFalse(
            self.call("play", title="X 4", url=page)[0],
            "an address that ran out is asked for again",
        )
        self.assertTrue(moves)

    def test_episodes_are_prepared_ahead(self):
        moves = self.browser(
            page={"linked": lambda find: not find.endswith("tap-7")},
            streams=["https://cdn.example/a.m3u8"],
        )
        page = "https://shows.example/x/tap-4"
        self.assertTrue(self.couch.playback.prepare(page))
        self.assertTrue(self.couch.playback.prepare(page))
        self.assertEqual(self.couch.playback.prepared(page), 2)
        with self.assertRaises(refusals.Refusal):
            self.couch.playback.prepare(page)
        self.assertFalse(
            {"show", "click"} & {op for op, _ in moves}, "nothing comes to the front unasked"
        )
        moves.clear()
        self.couch.state = lambda: {"title": "X 4", "page": page}
        self.couch.playback.follow(page)
        self.assertEqual(moves, [], "with the Mac locked, the next one still starts")
