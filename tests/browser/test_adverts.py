# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The lists' lines, as rules that WebKit takes."""

import re
import unittest

from couchpilot.browser import adverts


def one(line):
    return adverts.rules([line])[:-1]  # the last one always lets a check for a person through


class Lines(unittest.TestCase):
    def test_addresses(self):
        for line, yes, no in (
            ("||ads.example^", "https://x.ads.example/a.js", "https://bads.example/a.js"),
            ("0.0.0.0 ads.example", "http://ads.example/", "https://ads.example.org/"),
            (
                "/banner/*/pop.",
                "https://a.example/banner/1/pop.js",
                "https://a.example/banner/1.js",
            ),
            ("|https://a.example/x|", "https://a.example/x", "https://a.example/x1"),
            (
                "||a.example/ads/$script",
                "https://www.a.example/ads/1.js",
                "https://a.example/roads/1.js",
            ),
        ):
            [rule] = one(line)
            wanted = re.compile(rule["trigger"]["url-filter"])
            self.assertEqual(
                (bool(wanted.search(yes)), bool(wanted.search(no))), (True, False), line
            )
            self.assertNotRegex(
                rule["trigger"]["url-filter"], r"\\[dbw]|\||\{", "WebKit refuses these"
            )

    def test_where_and_what(self):
        [rule] = one("||a.example^$script,xmlhttprequest,third-party,domain=b.example|c.example")
        self.assertEqual(rule["trigger"]["resource-type"], ["raw", "script"])
        self.assertEqual(rule["trigger"]["load-type"], ["third-party"])
        self.assertEqual(rule["trigger"]["if-domain"], ["*b.example", "*c.example"])
        [rule] = one("film.example##.pop, .over")
        self.assertEqual(rule["trigger"]["if-domain"], ["*film.example"])
        self.assertEqual(rule["action"], {"type": "css-display-none", "selector": ".pop, .over"})
        self.assertEqual(
            one("@@||a.example/player.js")[0]["action"]["type"], "ignore-previous-rules"
        )

    def test_what_cannot_be_said_is_left_out(self):
        for line in (
            "! a note",
            "[Adblock Plus 2.0]",
            "a.example##+js(nowoif)",
            "a.example#%#window.x = 1",
            "a.example##.x:contains(advert)",
            "||a.example^$redirect=noop.js",
            "||a.example^$removeparam=utm",
            "/ads[0-9]+/",
            "||quảngcáo.example^",
            "",
        ):
            self.assertEqual(one(line), [], line)

    def test_a_spared_selector(self):
        rules = one("##.ad\n##.box\nshop.example#@#.box")
        self.assertEqual([r["action"]["selector"] for r in rules], [".ad", ".box"])
        self.assertEqual(rules[1]["trigger"]["unless-domain"], ["*shop.example"])
