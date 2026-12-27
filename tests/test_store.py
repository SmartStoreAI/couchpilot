# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Small stores that many threads write to."""

import threading

from couchpilot import settings, store
from tests.support import Phone, make_films

setUpModule = make_films


class Stores(Phone):
    def test_two_threads_can_write_the_same_store(self):
        """Stop and the end of an answer both save the talk; one of them used to lose its file to the other."""
        failed = []

        def write():
            try:
                for n in range(200):
                    store.write("both.json", {"n": n})
            except OSError as e:
                failed.append(e)

        both = [threading.Thread(target=write) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual((failed, store.read("both.json", {})), ([], {"n": 199}))

    def test_a_damaged_store_is_an_empty_one(self):
        folder = settings.state_dir()
        for text in ("", "{", "5", "[]"):
            (folder / "odd.json").write_text(text)
            self.assertEqual(store.read("odd.json", {}), {}, text)
        kept = (folder / "remote.key").read_text()
        (folder / "remote.key").write_text("")
        self.assertGreater(len(settings.key()), 20, "a key that was never written is made again")
        (folder / "remote.key").write_text(kept)
