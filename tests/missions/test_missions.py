# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Captions, lineup, night and Movie Night."""

import json
import time
from unittest import mock

from couchpilot import refusals
from couchpilot.agent import minds, senses
from couchpilot.cast import stand_in
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Missions(LivingRoom):
    def test_night_hours(self):
        n = self.couch.night
        n.set(on=True, ceiling=18, to=7, **{"from": 22})
        self.assertEqual(
            [n.ceiling(h) for h in (21, 22, 0, 6, 7, 12)], [None, 18, 18, 18, None, None]
        )
        n.set(**{"from": 1}, to=5)
        self.assertEqual([n.ceiling(h) for h in (0, 1, 4, 5)], [None, 18, 18, None])
        n.set(on=False)
        self.assertIsNone(n.ceiling(2))
        n.set(on=True, ceiling=10, to=24, **{"from": 0})
        n.rule.update({"from": 0, "to": 24})
        self.couch.loudness(level=9)
        self.couch.loudness(step=5)
        self.assertLessEqual(stand_in.StandInTV().s["volume"], 10)

    def test_movie_night(self):
        p = self.couch.party
        p.begin()
        self.assertIsNone(p.join("wrong", "x"))
        a, b = p.join(p.code, "Ann"), p.join(p.code, "Bo\u200b" * 30)
        p.waiting = self.couch.chat.turn
        p.dealt([{"title": t} for t in "XYZ"])
        p.vote(a, 0, False)
        p.vote(a, 1, True)
        p.vote(b, 0, True)
        self.assertIsNone(p.winner)
        p.vote("stranger", 1, True)
        self.assertIsNone(p.winner)
        p.vote(b, 1, True)
        self.assertEqual(p.winner, 1, "the first one everybody wants")
        p.waiting = self.couch.chat.turn
        p.dealt([{"title": t} for t in "XYZ"])
        p.winner = None
        for who, says in ((a, (1, 0, 0)), (b, (0, 1, 0))):
            for n, y in enumerate(says):
                p.vote(who, n, y)
        self.assertEqual(p.winner, 0, "no match: the most wanted, earliest first")
        self.assertLessEqual(len(p.view()["people"][1]["name"]), 20)
        self.assertEqual(
            p.join(p.code, "Ann again", a), a, "a phone that comes back keeps its seat"
        )
        self.assertEqual(len(p.people), 2)
        p.people[b]["seen"] -= 200
        p.winner = None
        p.waiting = self.couch.chat.turn
        p.dealt([{"title": "X"}, {"title": "Y"}])
        p.vote(a, 0, False)
        p.vote(a, 1, True)
        self.assertEqual(p.winner, 1, "someone who went home does not hold up the vote")
        p.waiting = -5
        p.dealt([{"title": "other"}])
        self.assertEqual(p.picks[0]["title"], "X", "another question's cards are not dealt")
        p.over_at = 1
        self.assertFalse(p.seated(a))
        self.assertEqual((p.on, p.people), (False, {}), "it ends by itself")
        p.begin()
        p.end()
        self.assertEqual((p.people, p.join("x", "y")), ({}, None))

    def test_one_captions_worker_that_goes_home(self):
        c = self.couch.captions

        self.couch.state = lambda: {
            "position": 5,
            "duration": 100,
            "file": "f",
            "page": None,
            "title": "Up",
            "state": "playing",
        }
        self.addCleanup(
            mock.patch.object(senses, "source", lambda s: "f").start() and mock.patch.stopall
        )
        heard = []
        c.said = lambda *a: heard.append(a) or [(1, "x")]

        def refuse(*_):
            raise refusals.Refusal("app_failed", "used up")

        c.translate = refuse
        real, time.sleep = time.sleep, lambda s: real(0.005)
        try:
            for _ in range(4):
                c.start()
            for _ in range(200):
                if not c.on:
                    break
                real(0.02)
            self.assertFalse(c.on, "it gives up")
            self.assertIn("used up", c.trouble)
            self.assertLessEqual(len(heard), 8, "listened to once per piece, not once per try")
            c.translate = lambda lines, *_: lines
            c.start()
            c.watched = 1
            real(0.3)
            self.assertFalse(c.on, "nobody is reading")
        finally:
            time.sleep = real

    def test_captions_stay_in_step(self):
        c = self.couch.captions
        real, minds.quick = (
            minds.quick,
            lambda ask, *_, **k: json.dumps([w.upper() for w in json.loads(ask)["lines"]]),
        )
        try:
            self.assertEqual(c.translate(["a", "b"], "English"), ["A", "B"])
            minds.quick = lambda *_, **k: '["only one"]'
            with self.assertRaises(refusals.Refusal, msg="a lost line would shift all the rest"):
                c.translate(["a", "b"], "English")
            says = iter(
                [
                    '["Kenapa dia melakukan ini?"]',
                    '["\u0909\u0938\u0928\u0947 \u0910\u0938\u093e \u0915\u094d\u092f\u094b\u0902 \u0915\u093f\u092f\u093e?"]',
                ]
            )
            minds.quick = lambda *_, **k: next(says)
            self.assertTrue(
                c.translate(["Why did he do it?"], "Hindi")[0].startswith("\u0909"),
                "another language's words are asked for again",
            )
            minds.quick = lambda *_, **k: '["Why did he do it?"]'
            with self.assertRaises(refusals.Refusal):
                c.translate(["Why did he do it?"], "Hindi")
        finally:
            minds.quick = real

    def test_captions_know_what_came_before(self):
        c, given = self.couch.captions, []
        at = {"position": 5, "duration": 200, "file": "f", "page": None, "title": "Up"}
        self.couch.state = lambda: at
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(senses, "source", lambda s: "f").start()
        mock.patch.object(
            minds, "quick", lambda ask, *_, **k: given.append(json.loads(ask)) or '["Oui"]'
        ).start()
        c.said = lambda src, start, end: [(start + 1, f"line at {start}")]
        c.language = "French"
        c.step(c.run)
        c.step(c.run)
        self.assertEqual(given[0], {"film": "Up", "before": [], "lines": ["line at 0"]})
        self.assertEqual(given[1]["before"], [{"line": "line at 0", "subtitle": "Oui"}])
        at["position"] = 165
        c.step(c.run)
        self.assertEqual(given[2]["before"], [], "after a jump, another scene's words are no help")

    def test_a_lineup_moves_on(self):
        played = []
        self.couch.launch = lambda app, v: played.append(v)
        self.couch.playback.start = lambda t, u=None, f=None, **k: played.append(t)
        line = self.couch.lineup
        line.set(
            "n",
            [
                {"title": "a", "video": "V1"},
                {"title": "b", "file": "f"},
                {"title": "c", "video": "V2"},
            ],
        )
        s = {"state": "playing", "title": "A", "position": 5, "duration": 100, "app": "YouTube"}
        film = {**s, "app": "Default Media Receiver", "file": "f"}
        line.began = 0
        line.tick(s, False)
        self.assertEqual(played, ["V1"])
        line.tick({**s, "title": "What YouTube chose next"}, False)
        self.assertEqual(played, ["V1", "b"])
        line.began = 0
        line.tick(film, False)
        line.tick(film, True)
        self.assertEqual(played, ["V1", "b", "V2"])
        line.began = 0
        line.tick(s, False)
        line.tick({**s, "position": 98}, False)
        self.assertEqual((line.at, line.items), (-1, []))
        line.set("n", [{"title": "a", "video": "V1"}, {"title": "c", "video": "V2"}])
        played.clear()
        line.began = 0
        line.tick(film, False)
        self.assertEqual((played, line.at), ([], -1), "someone put on their own film")
        r = self.couch.tools.call(
            "lineup",
            {
                "name": "n",
                "items": [
                    {"title": "x", "url": "https://evil.example/"},
                    {"title": "y", "video": "https://www.youtube.com/watch?v=aaaaaaaaaaa"},
                ],
            },
        )
        self.assertTrue(r["isError"] and "At least two" in r["content"][0]["text"])
