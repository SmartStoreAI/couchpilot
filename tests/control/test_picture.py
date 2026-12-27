# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's picture, on a stand-in TCL set."""

import io
import re
import struct
import zipfile

from couchpilot.agent import outside
from couchpilot.control import picture
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Picture(LivingRoom):
    CALLS = {
        "setPictureMode": 26,
        "getPictureMode": 27,
        "setBacklight": 100,
        "getBacklight": 101,
        "setMotionClarity": 76,
        "getMotionClarity": 77,
        "setColorTemperature": 53,
        "getColorTemperature": 54,
        "setFacPMode": 153,
    }

    def dex(self, calls, name="Lcom/tcl/tv/display/ITvDisplayManagerService$Stub;"):
        """The smallest library that names its calls the way a TCL set's does."""
        words = [name, *(f"TRANSACTION_{c}" for c in calls)]
        n = len(calls)
        u = struct.pack
        ids = 0x70
        types = ids + 4 * len(words)
        fields = types + 4
        classes = fields + 8 * n
        tail = classes + 32
        blob, at = b"", []
        for w in words:
            at.append(tail + len(blob))
            blob += bytes([len(w)]) + w.encode() + b"\0"
        data = tail + len(blob)
        blob += bytes([n, 0, 0, 0]) + b"".join(bytes([int(i > 0), 0x19]) for i in range(n))
        values = tail + len(blob)
        blob += bytes([n]) + b"".join(bytes([0x24]) + u("<h", v) for v in calls.values())
        head = bytearray(0x70)
        for o, v in (
            (0x38, len(words)),
            (0x3C, ids),
            (0x40, 1),
            (0x44, types),
            (0x50, n),
            (0x54, fields),
            (0x60, 1),
            (0x64, classes),
        ):
            head[o : o + 4] = u("<I", v)
        d = (
            bytes(head)
            + u(f"<{len(at)}I", *at)
            + u("<I", 0)
            + b"".join(u("<HHI", 0, 0, i + 1) for i in range(n))
            + u("<8I", 0, 1, 0, 0, 0, 0, data, values)
            + blob
        )
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("classes.dex", d)
        return z.getvalue()

    def tcl(self, mode=10, stuck=(), calls=None):
        """A stand-in TCL set: every mode keeps its own brightness, smoothing and warmth, as the real one does."""
        stub = self.CALLS if calls is None else calls
        by = {v: k for k, v in stub.items()}
        sent, was = [], {"mode": mode, "store": {}}

        def shell(line):
            if line.startswith("getprop"):
                return "tcl/one:14\n"
            m = re.fullmatch(r"service call tcl_tv_display (\d+)((?: i32 -?\d+)*)", line)
            name, args = by[int(m[1])], [int(x) for x in m[2].split()[1::2]]
            mine = was["store"].setdefault(
                was["mode"],
                {
                    "Backlight": 30 if was["mode"] in (3, 60) else 75,
                    "MotionClarity": 1,
                    "ColorTemperature": 1,
                },
            )
            if name.startswith("get"):
                v = was["mode"] if name == "getPictureMode" else mine[name[3:]]
            else:
                sent.append((name, args))
                v = 1
                if name == "setPictureMode":
                    was["mode"] = args[1]
                elif name[3:] not in stuck:
                    mine[name[3:]] = args[-2]
            return f"Result: Parcel(\t00000000 {v & 0xFFFFFFFF:08x}   '........')\n"

        self.couch.picture = picture.Picture(shell, lambda path: self.dex(stub))
        return sent, was

    def test_the_numbers_come_from_the_sets_own_library(self):
        self.assertEqual(picture.numbers(self.dex(self.CALLS)), self.CALLS)
        self.assertEqual(picture.numbers(self.dex(self.CALLS, "Lsome/other/Thing;")), {})
        sent, _ = self.tcl(calls={**{k: v for k, v in self.CALLS.items() if k != "setBacklight"}})
        self.couch.confirm = lambda q: self.fail("asked about a set that cannot do it")
        bad, why = self.call("picture", mode="movie")
        self.assertTrue(bad and "only be changed on TCL" in why, why)
        self.assertEqual(sent, [])

    def test_one_yes_changes_the_whole_list_and_undo_puts_it_back(self):
        _, was = self.tcl()
        asked = []
        self.couch.confirm = lambda q: asked.append(q) or True
        bad, out = self.call("picture", mode="filmmaker", brightness=45, smoothing="off")
        self.assertFalse(bad, out)
        self.assertEqual(
            asked,
            [
                "Change the TV's picture? Picture mode: filmmaker, brightness: 45, motion smoothing: off"
            ],
        )
        self.assertEqual(
            (was["mode"], was["store"][60]),
            (60, {"Backlight": 45, "MotionClarity": 0, "ColorTemperature": 1}),
        )
        was["mode"] = 1  # changed by hand since
        bad, out = self.call("picture", undo=True)
        self.assertFalse(bad, out)
        self.assertEqual(
            (was["mode"], was["store"][60]["Backlight"], was["store"][60]["MotionClarity"]),
            (10, 30, 1),
        )
        self.assertEqual(len(asked), 1)
        self.assertTrue(self.call("picture", undo=True)[0], "nothing left to undo")

    def test_without_a_yes_the_picture_stays(self):
        sent, _ = self.tcl()
        self.couch.confirm = lambda q: False
        bad, why = self.call("picture", mode="vivid")
        self.assertTrue(bad and "declined" in why, why)
        self.couch.confirm = lambda q: self.fail("asked for nonsense")
        for wrong in (
            {"mode": "factory"},
            {"brightness": 400},
            {"brightness": "9; reboot"},
            {"smoothing": "max"},
        ):
            self.assertTrue(self.call("picture", **wrong)[0], wrong)
        self.assertFalse(self.call("picture")[0])
        self.assertEqual(sent, [], "reading changes nothing")

    def test_the_picture_is_all_or_nothing(self):
        _, was = self.tcl(stuck=("MotionClarity",))
        self.couch.confirm = lambda q: True
        self.assertTrue(self.call("picture", mode="movie", brightness=70, smoothing="off")[0])
        self.assertEqual((was["mode"], was["store"][3]["Backlight"]), (10, 30))
        self.assertTrue(self.call("picture", undo=True)[0])

    def test_hdr_keeps_its_own_numbers_and_unknown_modes_are_left_alone(self):
        sent, was = self.tcl(mode=26)
        self.couch.confirm = lambda q: True
        self.assertFalse(self.call("picture", mode="filmmaker")[0])
        self.assertEqual(was["mode"], 29)
        was["mode"] = 10
        self.assertTrue(
            self.call("picture", undo=True)[0], "made for HDR, and ordinary video is on"
        )

        def film_starts(q):
            was["mode"] = 26
            return True

        self.couch.confirm = film_starts
        sent.clear()
        self.assertTrue(self.call("picture", mode="movie")[0])
        self.assertEqual(sent, [])
        was["mode"] = 41
        self.assertTrue(self.call("picture", mode="movie")[0])
        self.assertEqual(sent, [])

    def test_other_agents_never_get_the_picture(self):
        for see in (True, False):
            self.assertNotIn("picture", outside.may({"see": see}))
