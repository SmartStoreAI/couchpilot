# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""How the service starts."""

import subprocess
import sys
import unittest

from tests.support import ROOT


class Start(unittest.TestCase):
    def test_nothing_heavy_is_loaded_before_it_is_wanted(self):
        """These are large. Loaded at the start, one of them once kept the page of a fresh install away for longer than
        install.sh waits: it opened a file on an external disk, and macOS held it there to ask."""
        ask = (
            "import sys, couchpilot.service.server; "
            "print([m for m in ('cryptography', 'androidtvremote2', 'pychromecast') if m in sys.modules])"
        )
        r = subprocess.run([sys.executable, "-c", ask], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual((r.stdout.strip(), r.stderr), ("[]", ""))
