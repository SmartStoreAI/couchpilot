# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Films and shows by name."""

import unittest

from couchpilot.catalogue import titles


class Covers(unittest.TestCase):
    def test_a_cover_is_the_right_one_or_none(self):
        fits = lambda title, about, name, year=None, whole=True: titles.same_work(
            {"title": title, "about": about}, name, year, whole
        )
        for wrong in (
            ("Sing It!", "2016, series", "Wing It!", "2023"),
            ("Home Alone", "2017, series", "Home Alone", "1990"),
            ("Home Alone", "anime film", "Home Alone", "1990"),
            ("Dune", "1984, film", "Dune", None, False),
            ("The Grinch", "2018, film", "The Grinch", "1966"),
            ("\u6e29\u6696", "2021, series", "!!", "2021"),
        ):
            self.assertFalse(fits(*wrong), wrong)
        for right in (
            ("Am\u00e9lie", "2001, film", "Amelie", "2001"),
            ("Grinch", "2018, film", "The Grinch", "2018"),
            ("Severance", "2022, series", "Severance", "2025"),
            ("Prep & Landing", "2009, series", "Prep and Landing"),
            ("Demon Slayer", "2019, anime", "Demon Slayer", None, False),
            ("Klaus", "2019, film", "Klaus", "2020"),
        ):
            self.assertTrue(fits(*right), right)
