# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What is noticed and mended while nobody presses anything."""

from tests.support import LivingRoom, make_films

setUpModule = make_films


class Watcher(LivingRoom):
    def test_a_break_is_noticed_and_mended(self):
        class Ms:
            idle_reason = None
            content_id = None
            player_state = "UNKNOWN"

        on = {
            "state": "playing",
            "title": "X 4",
            "page": "https://shows.example/x/tap-4",
            "file": None,
            "position": 700,
            "duration": 1300,
        }
        off = {**on, "state": "idle", "title": None, "page": None, "position": None}
        cur = {"url": "u", "page": on["page"], "title": "X 4"}
        n = lambda s, last, c=cur, ms=Ms: self.couch.watcher.notice(s, ms, c, last)
        last = n(on, None)
        last = n(off, last)
        self.assertIsNone(self.couch.broke, "a moment's gap is nothing")
        last["gone"] -= 20
        self.assertIsNone(n(off, dict(last), {**cur, "stopped": True}))
        self.assertIsNone(self.couch.broke, "stopped on purpose")

        class Done(Ms):
            idle_reason = "FINISHED"
            content_id = "u"

        n(off, dict(last), ms=Done)
        self.assertIsNone(self.couch.broke, "it ended")
        n(off, dict(last))
        self.assertEqual((self.couch.broke["position"], self.couch.broke["title"]), (700, "X 4"))

        class Failed(Ms):
            idle_reason = "ERROR"
            content_id = "u"

        put = []
        real, self.couch.playback.start = (
            self.couch.playback.start,
            lambda *a, **k: put.append(k["at"]) or {"tv": off | {"volume": 1}},
        )
        for _ in range(5):
            n(off, dict(last), ms=Failed)
        self.assertEqual(
            put, [700] * 3, "a player that failed is put back by itself, but not for ever"
        )
        self.couch.playback.start = real
        bad, said = self.call("checkup")
        self.assertFalse(bad)
        self.assertIn("X 4", said)
        self.assertIn("without being stopped", said)
        self.browser(streams=["https://cdn.example/a.m3u8"])
        bad, said = self.call("repair", what="carry_on")
        self.assertFalse(bad, said)
        self.assertEqual(self.changed[-1][0]["at"], 700)
        self.assertIsNone(self.couch.broke)
        asked = []
        self.couch.confirm = lambda q: asked.append(q) or False
        for what in ("restart_tv", "restart_chrome"):
            self.assertTrue(self.call("repair", what=what)[0])
        self.assertEqual(len(asked), 2, "nothing drastic without a tap")
        self.assertFalse(self.call("report", problem="It stopped")[0])
        self.assertEqual(len(list((self.dir / "state/reports").iterdir())), 1)
