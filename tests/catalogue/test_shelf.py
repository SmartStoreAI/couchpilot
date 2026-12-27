# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What to carry on with."""

from couchpilot import store
from couchpilot.videos import progress
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Shelf(LivingRoom):
    def test_what_to_carry_on_with(self):
        for at, long, over in (
            (1394, 1503, True),
            (260, 1503, False),
            (600, 720, False),
            (700, 720, True),
            (5000, 5400, False),
            (5300, 5400, True),
            (50, None, False),
        ):
            self.assertEqual(progress.all_but_over(at, long), over, (at, long))
        page = "https://shows.example/x/tap-{}".format
        store.write(
            "positions.json",
            {
                page(4): {"position": 1392, "duration": 1503},
                page(5): {"position": 260, "duration": 1503},
                page(2): {"position": 300, "duration": 1503},
                page(9): {"position": 400, "duration": 1500},
            },
        )
        store.write(
            "history.json",
            [
                {"when": "", "title": t, "from": u}
                for t, u in (
                    ("Other", page(9)),
                    ("Another \u2013 Episode 2", page(2)),
                    ("Another \u2013 Episode 4", page(4)),
                    ("Another \u2013 Episode 5", page(5)),
                )
            ],
        )
        store.write("covers.json", {"Another": "a", "Other": "b"})
        self.assertEqual(
            [i["title"] for i in self.couch.shelf.items()],
            ["Another \u2013 Episode 5", "Other"],
            "one for each show, and none with only the credits left",
        )
