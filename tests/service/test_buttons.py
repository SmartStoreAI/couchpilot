# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The buttons on the phone."""

import os
import shutil

from couchpilot.service import doors
from tests.support import FILM, Phone, make_films

setUpModule = make_films


class Buttons(Phone):
    def test_buttons(self):
        press = lambda *a: self.ask("/api/do", {"args": list(a)}, X_Key=self.key, X_TV="1")
        self.assertEqual(press("play", "--", str(FILM))[1]["tv"]["state"], "playing")
        self.assertEqual(press("seek", "+30")[1]["tv"]["position"], 30)
        self.assertEqual(press("seek", "-30")[1]["tv"]["position"], 0)
        self.assertEqual(press("volume", "33")[1]["tv"]["volume"], 33)
        self.assertEqual(press("volume", "999")[0], 409)
        vol = lambda **b: (
            self.ask("/api/volume", b, X_Key=self.key, X_TV="1")[0],
            self.ask("/api/state", X_Key=self.key)[1]["tv"],
        )
        self.assertEqual(vol(level=5)[1]["volume"], 5, "down is at once")
        self.assertEqual(vol(level=100)[1]["volume"], 15)
        for _ in range(12):
            loudest = vol(level=100)[1]["volume"]
        self.assertLessEqual(loudest, 40, "however often it is asked, a slide ends at 40")
        self.assertTrue(vol(mute=True)[1]["muted"])
        self.assertEqual(
            (vol(level=8, mute=False)[1]["muted"], vol(level=8)[1]["volume"]), (False, 8)
        )
        self.assertEqual(vol(level="x")[0], 409)
        outside = self.dir / "outside.mp4"
        shutil.copy(FILM, outside)
        self.assertEqual(press("play", str(outside))[1]["error"]["code"], "not_found")
        for body in ({"keys": ["volume_up"]}, {"keys": ["left", "volume_up"]}):
            self.assertEqual(
                self.ask("/api/keys", body, X_Key=self.key, X_TV="1")[0],
                409,
                "no way round the volume rule",
            )
        self.assertEqual(
            self.ask("/api/hold", {"key": "volume_up", "down": True}, X_Key=self.key, X_TV="1")[0],
            409,
        )
        self.assertEqual(press("remote")[0], 409)
        self.assertEqual(self.ask("/api/do", {"args": "stop"}, X_Key=self.key, X_TV="1")[0], 409)
        self.assertEqual(self.ask("/api/videos?match=other", X_Key=self.key)[1]["total"], 1)
        self.assertEqual(
            self.ask("/api/videos?match=film", X_Key=self.key)[1]["total"], 0, "scraps are left out"
        )

    def test_a_friend_chooses_their_tv(self):
        os.environ.pop("TV_NAME", None)
        self.assertIsNone(self.ask("/api/state", X_Key=self.key)[1]["name"])
        self.assertEqual(
            [t["name"] for t in self.ask("/api/tvs", X_Key=self.key)[1]["tvs"]],
            ["Bedroom TV", "Den TV"],
        )
        self.assertEqual(
            self.ask("/api/tvs", {"name": "Neighbour's TV"}, X_Key=self.key, X_TV="1")[0], 409
        )
        self.assertEqual(self.ask("/api/tvs", {"name": "Den TV"}, X_Key=self.key, X_TV="1")[0], 200)
        self.assertEqual(self.ask("/api/state", X_Key=self.key)[1]["name"], "Den TV")

    def test_what_the_mac_sends(self):
        good = {"X_Key": self.key, "X_TV": "1"}
        for page in (
            "https://www.youtube.com/feed/you",
            "https://mail.example/inbox",
            "file:///etc/passwd",
            "javascript:alert(1)",
        ):
            code, said = self.ask("/api/send", {"url": page, "at": 5}, **good)
            self.assertEqual((code, said["error"]["code"]), (409, "not_found"), page)

        self.assertEqual(
            doors.device_name("Mozilla/5.0 (Macintosh) AppleWebKit/605 CouchPilotMac/1.0"),
            "Mac, CouchPilot",
        )
