# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Who gets in, and who does not."""

import http.client
import json
import time

from couchpilot import refusals, store
from couchpilot.service import doors
from tests.support import Phone, make_films

setUpModule = make_films


class Doors(Phone):
    def test_odd_requests_get_an_answer(self):
        """From outside or by a slip of the thumb: a refusal, never a fault or a dropped line."""
        inside = {"X_Key": self.key, "X_TV": "1"}
        for path, body, wanted in (
            ("/api/sites", {"add": "example.com:99999"}, 409),
            ("/api/sites", {"add": "http://["}, 409),
            ("/api/keys", {"keys": 5}, 409),
            ("/api/screen", {"code": "12"}, 409),
        ):
            self.assertEqual(self.ask(path, body, **inside)[0], wanted, (path, body))
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        c.request("POST", "/api/pair", "[" * 60000, {"X-TV": "1"})
        self.assertEqual(c.getresponse().status, 400)

    def test_only_with_the_key(self):
        good = {"X_Key": self.key, "X_TV": "1"}
        for path, body in (
            ("/", None),
            ("/api/state", None),
            ("/qr.svg", None),
            ("/api/do", {"args": ["stop"]}),
            ("/api/stream", {"url": "http://x"}),
            ("/api/page", {"url": "http://x"}),
        ):
            self.assertEqual(self.ask(path, body, X_TV="1")[0], 403, path)
            self.assertEqual(self.ask(path, body, X_TV="1", X_Key="wrong")[0], 403, path)
            self.assertEqual(
                self.ask(path, body, **good, Host="evil.example")[0], 403, "a borrowed name"
            )
        self.assertEqual(
            self.ask("/api/do", {"args": ["stop"]}, X_Key=self.key)[0],
            400,
            "another site's page cannot press buttons",
        )
        self.assertEqual(
            self.ask("/?k=" + self.key)[0], 403, "the Mac's own key opens nothing as a link"
        )
        self.assertEqual(self.ask("/api/state", None, Cookie="tv=" + self.key)[0], 403)

    def test_a_phone_never_sees_the_browsers_work(self):
        """A sign-in on its way from Chrome to our own browser passes there."""
        code = self.ask("/api/pair/new", {}, X_Key=self.key, X_TV="1")[1]["code"]
        phone = {"Cookie": self.pair(code)[1], "X_TV": "1"}
        self.assertEqual(self.ask("/api/state", **phone)[0], 200)
        for path in ("/api/bridge", "/api/bridge?own=1"):
            self.assertEqual(self.ask(path, **phone)[0], 403, path)
        for path in ("/api/bridge", "/api/page", "/api/stream", "/api/inspect", "/mcp"):
            self.assertEqual(self.ask(path, {}, **phone)[0], 403, path)

    def test_devices_are_let_in_one_by_one(self):
        new = lambda: self.ask("/api/pair/new", {}, X_Key=self.key, X_TV="1")[1]["code"]
        self.assertEqual(
            self.ask("/api/pair/new", {}, X_TV="1")[0], 403, "a stranger cannot make a code"
        )
        code = new()
        self.assertEqual(self.ask("/pair?c=" + code)[0], 200)
        self.assertEqual(self.ask("/pair?c=" + code)[0], 200)
        (ok, phone), (again, _) = self.pair(code), self.pair(code)
        self.assertEqual(
            (ok, again), (200, 403), "visiting does not use a code up; a device does, once"
        )
        for bad in ("", "None", "x"):
            self.assertEqual(self.pair(bad)[0], 403)
        other = self.pair(new())[1]
        self.assertEqual(
            [self.ask("/api/state", None, Cookie=c)[0] for c in (phone, other, phone + "x")],
            [200, 200, 403],
        )
        self.assertNotIn(
            phone.split("=")[1],
            (self.dir / "state/devices.json").read_text(),
            "tokens are not kept",
        )
        start = self.ask("/app.webmanifest", None, Cookie=phone)[1]
        start = json.loads(start)["start_url"] if isinstance(start, bytes) else start["start_url"]
        self.assertEqual((self.ask(start)[0], self.ask("/home?d=nope")[0]), (302, 403))
        mine = next(d for d in self.ask("/api/sites", None, Cookie=phone)[1]["devices"] if d["me"])
        self.assertEqual(mine["name"], "iPhone, Safari")
        self.ask("/api/devices", {"remove": mine["id"]}, Cookie=other, X_TV="1")
        self.assertEqual(
            [self.ask("/api/state", None, Cookie=c)[0] for c in (phone, other)], [403, 200]
        )
        self.assertEqual(self.ask(start)[0], 403, "its home-screen icon stops too")

    def test_codes_run_out(self):
        d = doors.Doors()
        c = d.code()
        d.codes[c] = 1
        self.assertIsNone(d.let_in(c, "x"))

    def test_the_macs_key_does_not_travel(self):
        self.assertEqual(self.ask("/api/state", X_Key=self.key)[0], 200)
        self.assertEqual(
            self.ask("/api/state", X_Key=self.key, X_Forwarded_For="10.0.0.9")[0],
            403,
            "not through Tailscale's door either",
        )

    def test_guessing_and_forgetting(self):
        d = doors.Doors()
        for _ in range(10):
            self.assertIsNone(d.let_in("guess", "x"))
        good = d.code()
        with self.assertRaises(refusals.Refusal):
            d.let_in(good, "x")
        d.wrong = [time.time() - 400] * 10
        token = d.let_in(good, "iPhone, Safari")
        self.assertTrue(d.known(token))
        self.assertEqual(d.news["name"], "iPhone, Safari")
        self.assertEqual(
            self.ask("/api/state", X_Key=self.key)[1]["joined"], None, "that was another door"
        )

        store.update(
            "devices.json",
            {},
            lambda all_: {k: {**v, "seen": time.time() - 91 * 86400} for k, v in all_.items()},
        )
        self.assertIsNone(d.known(token))
        self.assertEqual(d.listed(), [])

    def test_sign_out_everyone_else(self):
        new = lambda: self.pair(self.ask("/api/pair/new", {}, X_Key=self.key, X_TV="1")[1]["code"])[
            1
        ]
        a, b = new(), new()
        self.assertEqual(
            len(self.ask("/api/devices", {"everyone": True}, Cookie=a, X_TV="1")[1]["devices"]), 1
        )
        self.assertEqual([self.ask("/api/state", None, Cookie=c)[0] for c in (a, b)], [200, 403])

    def test_opening_the_app_again_adds_no_device(self):
        new = lambda: self.ask("/api/pair/new", {}, X_Key=self.key, X_TV="1")[1]["code"]
        phone = self.pair(new())[1]
        self.assertEqual(
            (self.ask("/pair?c=" + new(), None, Cookie=phone)[0], self.ask("/pair?c=" + new())[0]),
            (302, 200),
        )

    def test_a_guest_can_vote_and_nothing_else(self):
        self.ask("/api/party", {"begin": True}, X_Key=self.key, X_TV="1")
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        party = self.sofa.party
        for code, want in (("nope", 403), (party.code, 200)):
            c.request(
                "POST", "/api/party/join", json.dumps({"code": code, "name": "Ann"}), {"X-TV": "1"}
            )
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, want)
        guest = r.getheader("Set-Cookie").split(";")[0]
        self.assertEqual(self.ask("/api/party", None, Cookie=guest)[1]["me"], "Ann")
        for path, body in (
            ("/", None),
            ("/api/state", None),
            ("/api/sites", None),
            ("/api/chat", None),
            ("/shot/1-a.jpg", None),
            ("/api/keys", {"keys": ["ok"]}),
            ("/api/ask", {"text": "x"}),
            ("/api/volume", {"level": 9}),
            ("/api/pair/new", {}),
            ("/api/party/../keys", {"keys": ["ok"]}),
        ):
            self.assertEqual(self.ask(path, body, Cookie=guest, X_TV="1")[0], 403, path)
        self.ask("/api/party", {"end": True, "begin": True}, Cookie=guest, X_TV="1")
        self.assertTrue(party.on, "a guest cannot end it")
        self.ask("/api/party", {"end": True}, X_Key=self.key, X_TV="1")
        self.assertEqual(
            self.ask("/api/party", None, Cookie=guest)[0], 403, "out when the night ends"
        )
