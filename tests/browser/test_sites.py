# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Which pages Spudnik's browser opens."""

from couchpilot.browser import sites
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Sites(LivingRoom):
    def test_only_saved_sites(self):
        for url in (
            "https://mail.example",
            "https://shows.example.evil.com/",
            "https://notshows.example/",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "https://user@evil.example/shows.example",
        ):
            for name in ("browse", "play"):
                bad, why = self.call(name, url=url, **({"title": "x"} if name == "play" else {}))
                self.assertTrue(bad and "isn't in your saved" in why, (name, url, why))
        self.assertTrue(sites.saved_site("https://www.shows.example/a"))
        b = self.couch.bridge
        self.assertTrue(b.own.jobs.empty() and b.chrome.jobs.empty(), "nothing reached a browser")

    def test_a_site_added_again_is_the_same_site(self):
        sites.set_note("shows.example", "press Server 2")
        sites.set_signed_in("shows.example", True)
        sites.add_site("https://www.shows.example/")
        site = sites.saved_site("https://shows.example/")
        self.assertEqual((site["note"], site["signed_in"]), ("press Server 2", True))

    def test_next_page(self):
        n = sites.next_page
        self.assertEqual(
            n("https://s.example/phim/a-2/tap-09"), "https://s.example/phim/a-2/tap-10"
        )
        self.assertEqual(n("https://s.example/a/ep-3/"), "https://s.example/a/ep-4/")
        for url in (
            "https://s.example/film/2026",
            "https://s.example/a",
            "https://s.example/a-2/watch/now",
        ):
            self.assertIsNone(n(url), url)

    def test_a_page_that_moved_while_it_was_read(self):
        self.browser({"url": "https://bank.example/account", "text": "secret"})
        bad, why = self.call("browse", url="https://shows.example/")
        self.assertTrue(bad and "secret" not in why)
