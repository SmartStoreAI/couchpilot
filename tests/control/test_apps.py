# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Words on their way to the TV's own shell."""

import unittest

from couchpilot.control import apps


class Shell(unittest.TestCase):
    def test_words_for_the_tvs_shell(self):
        import shlex

        for nasty in ("a'; reboot; '", "$(reboot)", "`x`", "a\nb", 'q" && x'):
            self.assertEqual(len(shlex.split("cmd " + apps.quoted(nasty))), 2)
