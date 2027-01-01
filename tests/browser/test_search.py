# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""One title on every website: found where it is, and never called missing where nobody could look."""

import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from couchpilot.browser import hands, search
from couchpilot.browser.sites import add_site, sites
from couchpilot.catalogue import titles
from couchpilot.refusals import Refusal
from tests.support import LivingRoom, make_films

setUpModule = make_films
IN_TAB = hands.in_tab
SHOWS = [
    "Metropolis",
    "Nosferatu Returns Again",
    "Night Train",
    "Rashoumon Gate",
    "Silent Harbor",
    "Paper Moonlight",
]
FORM = '<form action="/find" method="get"><input type="search" name="kw"><input type="hidden" name="l" value="en"></form>'


def link(show):
    return f'<li><a href="/show/{show.lower().replace(" ", "-")}-77"><img alt="{show}"></a></li>'


class Shop(BaseHTTPRequestHandler):
    """A site with a form. `broken`: its search shows the same to everybody."""

    broken, menu, asked = (
        False,
        "".join(f'<a href="/genre/{g}">{g}</a>' for g in ("action", "drama", "fantasy")),
        [],
    )

    def do_GET(self):
        u = urlsplit(self.path)
        found = SHOWS
        if u.path == "/find":
            words = parse_qs(u.query).get("kw", [""])[0].lower()
            self.asked.append(words)
            found = [s for s in SHOWS if words[:3] in s.lower()] if not self.broken else SHOWS[:5]
            if words.startswith("waiting"):
                found = ["Chuyến Tàu Cuối Cùng"]
        popular = link("Night Train")  # on every page
        body = (
            f"<html><title>x</title>{FORM}{self.menu}{popular}{''.join(map(link, found))}".encode()
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class Everywhere(LivingRoom):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.finder = self.couch.finder
        Shop.broken, Shop.asked = False, []
        for patch in (
            mock.patch.object(titles, "other_names", lambda words: []),
            mock.patch.object(hands, "in_tab", self.no_browser),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        from couchpilot.browser.sites import remove_site

        remove_site("shows.example")

    def no_browser(self, *_, **__):
        raise Refusal("human_check", "x is checking that a person is visiting")

    def shop(self):
        add_site(f"http://127.0.0.1:{self.server.server_port}")

    def find(self, words, patience=8):
        self.finder.under_way.clear()
        return search.find(self.finder, words, patience)

    def test_its_search_is_found_out_once(self):
        self.shop()
        answers, slow = self.find("Metropolis")
        self.assertEqual((answers[0].hits[0][0], answers[0].why, slow), ("Metropolis", "", []))
        self.assertTrue(sites()[0]["search"]["url"].endswith("/find?kw={words}&l=en"))
        Shop.asked.clear()
        self.assertEqual(
            self.find("Rashomon")[0][0].hits[0][0], "Rashoumon Gate", "however it is spelled"
        )
        self.assertEqual(Shop.asked, ["rashomon"], "and asked once from then on")

    def test_not_there_is_said_only_after_looking(self):
        self.shop()
        answers, _ = self.find("Casablanca")
        self.assertEqual((answers[0].hits, answers[0].why), ([], ""))
        self.assertIn("nothing by that name: 127.0.0.1", search.in_words(answers, []))

    def test_the_same_under_another_name_is_offered(self):
        self.shop()
        answers, _ = self.find("Waiting for the Last Train")
        self.assertEqual((answers[0].hits, len(answers[0].maybe)), ([], 1))
        told = search.in_words(answers, [])
        self.assertIn(
            "perhaps the same under another name:\nChuyến Tàu Cuối Cùng | 127.0.0.1", told
        )
        self.assertNotIn("nothing by", told)

    def test_a_sign_in_in_the_place_of_the_answer_is_no_answer(self):
        asked = "https://x.example/find?q=metropolis"
        for there, fine in (
            ("/find", True),
            ("/find/metropolis.html", True),
            ("/login", False),
            ("/", False),
        ):
            self.assertEqual(search.same_place("https://x.example" + there, asked), fine, there)

    def test_a_cards_shortest_part_with_the_title_is_its_name(self):
        said = "9.4 BLURAY\u2502Thumbnail anime Metropolis\u2502Sort: newest 9.4 BLURAY Metropolis Movie"
        links = [
            (said, "https://x.example/phim/metropolis"),
            ("8.1", "https://x.example/phim/night-train/tap-1"),
        ]
        self.assertEqual(
            search.fitting(links, "Metropolis", "x.example"), [("Metropolis", links[0][1])]
        )
        self.assertEqual(
            search.fitting(links, "Night Train", "x.example")[0][0], "Night Train (8.1)"
        )

    def test_a_search_that_shows_the_same_to_everybody_is_none(self):
        Shop.broken = True
        self.shop()
        answers, _ = self.find("Metropolis")
        self.assertTrue(answers[0].why)
        self.assertNotIn("nothing by", search.in_words(answers, []))
        self.assertIn("NOT searched", search.in_words(answers, []))
        self.assertNotIn(
            "tried", sites()[0].get("search", {}), "a person can pass that check at any time"
        )

    def test_another_name_finds_it(self):
        self.shop()
        with mock.patch.object(
            titles, "other_names", lambda words: ["Nosferatu Kaiki", "Nosferatu Returns Again"]
        ):
            answers, _ = self.find("The Tall Shadow")
        self.assertEqual(answers[0].hits[0][0], "Nosferatu Returns Again")

    def test_a_hundred_sites_take_little_longer_than_one(self):
        for n in range(100):
            add_site(f"https://site{n}.example")
        search.store.update(
            search.FILE,
            [],
            lambda every: [
                {**s, "search": {"url": s["url"] + "find?q={words}", "plain": True}} for s in every
            ],
        )

        def answered(url, least=6):
            host = urlsplit(url).hostname
            time.sleep(6 if host == "site7.example" and "metropolis" in url else 0.4)
            has = host in ("site3.example", "site99.example")
            page = search.Page(
                url,
                "<a href='/show/metropolis'>Metropolis</a>"
                if has
                else "<a href='/show/other'>Other</a>",
            )
            return None if host == "site50.example" else page

        with mock.patch.object(search, "plain", answered):
            began = time.time()
            answers, slow = self.find("Metropolis", patience=4)
            took = time.time() - began
            told = search.in_words(answers, slow)
            self.assertLess(took, 5)
            self.assertEqual(
                [a.host for a in answers if a.hits], ["site3.example", "site99.example"]
            )
            self.assertEqual(slow, ["site7.example"])
            for words in (
                "and 84 more",
                "person first): site50.example",
                "Still being searched: site7.example",
            ):
                self.assertIn(words, told)
            self.assertLess(len(told), 1200, "he reads a few lines, not a hundred")
            answers, slow = search.find(self.finder, "Metropolis", 9)
            self.assertEqual((len(answers), slow), (100, []), "the slow one has answered meanwhile")

    def test_spudnik_gets_it_in_one_step(self):
        self.shop()
        failed, said = self.call("find", words="Metropolis")
        self.assertFalse(failed)
        self.assertIn(
            f"Metropolis | 127.0.0.1 | http://127.0.0.1:{self.server.server_port}/show/metropolis-77",
            said,
        )

    def test_with_many_sites_their_notes_come_with_their_pages(self):
        import json

        from couchpilot.agent.chat import household
        from couchpilot.browser.sites import set_note

        for n in range(3):
            add_site(f"https://site{n}.example")
        set_note("site1.example", "Server 2 is best")
        self.assertIn("Server 2", household(None))
        for n in range(3, 60):
            add_site(f"https://site{n}.example")
        known = json.loads(household(None))
        self.assertEqual(
            (known["how_many_sites"], known["saved_sites"][59]), (60, "site59.example")
        )
        self.assertNotIn("Server 2", household(None))
        self.browser()
        self.enterContext(mock.patch.object(hands, "in_tab", IN_TAB))
        self.assertIn(
            "Your note on this site: Server 2 is best",
            self.call("browse", url="https://site1.example/a")[1],
        )


if __name__ == "__main__":
    unittest.main()
