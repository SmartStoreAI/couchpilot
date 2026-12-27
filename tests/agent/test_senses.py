# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Hearing what was said in a video."""

from unittest import mock

from couchpilot.agent import hear, senses
from tests.support import LivingRoom, make_films

setUpModule = make_films


class Hearing(LivingRoom):
    def test_hearing_is_kept_in_pieces(self):
        heard = []
        with mock.patch.object(
            senses, "hear", lambda src, a, b: heard.append((a, b)) or [(a, "x")]
        ):
            self.assertEqual(
                senses.ear("f", "f", 700, 700), ["0:00:00 x", "0:05:00 x", "0:10:00 x"]
            )
            heard.clear()
            senses.ear("f", "f", 900, 900)
            self.assertEqual(heard, [(600, 900)], "finished pieces are not done twice")

    def test_speech_becomes_lines(self):
        import array

        self.assertEqual(
            hear.lines(
                "Fine. I'm here, you go.",
                [
                    (1, 1.4, "Fine."),
                    (1.5, 1.7, "I'm"),
                    (1.7, 2, "here,"),
                    (3, 3.2, "you"),
                    (3.2, 3.5, "go."),
                ],
            ),
            [[1, "Fine."], [1.5, "I'm here,"], [3, "you go."]],
        )
        self.assertEqual(
            hear.lines("so be it", [(0, 0.2, "so"), (1, 1.2, "be"), (1.3, 1.5, "it")]),
            [[0, "so be it"]],
            "a short pause early in a line does not cut it",
        )
        self.assertEqual(
            hear.lines(
                "\u62f7\u554f\u3084\u3002\u548c\u7530\u3055\u3093",
                [
                    (0, 1, "\u554f"),
                    (1, 1.2, "\u3084"),
                    (2.5, 3, "\u548c"),
                    (3, 3.3, "\u3055\u3093"),
                ],
            ),
            [[0, "\u62f7\u554f\u3084\u3002"], [2.5, "\u548c\u7530\u3055\u3093"]],
            "characters the word list leaves out are kept",
        )
        self.assertEqual(hear.lines("", []), [])
        quiet = 13 * hear.RATE
        cuts = list(
            hear.pieces(
                array.array(
                    "f", (0 if quiet < i < quiet + 8000 else 0.5 for i in range(30 * hear.RATE))
                )
            )
        )
        self.assertEqual((cuts[0][0], cuts[-1][1], cuts[0][1]), (0, 30 * hear.RATE, cuts[1][0]))
        self.assertTrue(quiet < cuts[0][1] < quiet + 8000, "cut where it is quiet")
