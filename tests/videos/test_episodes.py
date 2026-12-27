# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Which file comes next."""

import tempfile
import unittest
from pathlib import Path

from couchpilot.videos import episodes
from tests.support import BASE


class Episodes(unittest.TestCase):
    def follows(self, first, *others):
        d = Path(tempfile.mkdtemp(dir=BASE))
        for n in (first, *others):
            (d / n).touch()
        r = episodes.next_episode(d / first)
        return r and r.name

    def test_pairs(self):
        for want, first, *others in (
            (
                "Show.S01E02.The Two.mkv",
                "Show.S01E01.Pilot.mkv",
                "Show.S01E02.The Two.mkv",
                "Other.S01E02.mkv",
                "Show.S01E03.mkv",
            ),
            ("Show S02E01.mkv", "Show.S01E09.mkv", "Show S02E01.mkv", "Show.S01E08.mkv"),
            (
                "a-season-1-2.mp4",
                "a-season-1-1.mp4",
                "a-season-1-2.mp4",
                "a-season-2-1.mp4",
                "a-season-1-10.mp4",
            ),
            (
                "[G] Name - 10 [1080p].mkv",
                "[G] Name - 09 [1080p].mkv",
                "[G] Name - 10 [1080p].mkv",
                "[G] Name - 11 [1080p].mkv",
            ),
            (None, "Film 1999.mp4", "Film 2000.mp4"),
            (None, "IMG_4711.mov", "IMG_4712.mov"),
            (None, "Show.S01E02.mkv", "Show.S01E01.mkv"),
            (None, "alone.mp4", "another.mp4"),
        ):
            self.assertEqual(self.follows(first, *others), want, first)
