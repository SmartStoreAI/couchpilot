# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Turning the TV on."""

from couchpilot import store
from couchpilot.control import power
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Power(LivingRoom):
    def test_turning_the_tv_on(self):
        class Remote:
            up = on = False
            pressed = []

            def status(self):
                return {"connected": self.up, "on": self.on}

            def keys(self, names):
                self.pressed.append(names)
                self.on = True

        r, calls = Remote(), []
        real, power.call = (
            power.call,
            lambda mac: calls.append(mac) or (len(calls) > 1 and setattr(r, "up", True)),
        )
        try:
            self.assertFalse(power.wake(r, 1), "it says so when the TV cannot be reached")
            self.assertEqual(calls, [])
            store.write("tvaddress.json", {"mac": "2c:1b:3a:00:00:01", "host": "h"})
            self.assertTrue(power.wake(r, 8))
            self.assertEqual(
                (calls, r.pressed),
                (["2c:1b:3a:00:00:01"] * 2, [["wake"]]),
                "called over the network, then by its remote",
            )
            calls.clear()
            self.assertTrue(power.wake(r, 2))
            self.assertEqual(calls, [], "it is on already")
        finally:
            power.call = real
        import socket

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        s.settimeout(2)
        sent = []

        class Sock(socket.socket):
            def sendto(self, data, to):
                sent.append((data, to))

        real, socket.socket = socket.socket, Sock
        try:
            power.call("2c:1b:3a:00:00:01", ["10.0.0.255"])
        finally:
            socket.socket = real
            s.close()
        self.assertEqual(
            (sent[0][0], [t for _, t in sent]),
            (
                b"\xff" * 6 + bytes.fromhex("2c1b3a000001") * 16,
                [("10.0.0.255", 9), ("10.0.0.255", 7)],
            ),
        )
        self.assertIn("255.255.255.255", power.nets())
