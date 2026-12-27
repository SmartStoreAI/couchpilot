# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""PRIVACY.md tells everything."""

import re
import subprocess
import unittest

from tests.support import ROOT


class Privacy(unittest.TestCase):
    def test_the_privacy_page_tells_everything(self):
        """Every internet address in the code is named in PRIVACY.md, and nothing counts or reports on people."""
        said = (ROOT / "PRIVACY.md").read_text()
        listed = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()
        code = (".py", ".html", ".css", ".js", ".sh", ".m", ".json")
        ours = [
            ROOT / f
            for f in listed
            if f.endswith(code) and not f.startswith("tests/") and not f.endswith("share.sh")
        ]
        self.assertGreater(len(ours), 100)
        # Opened on the TV or in a browser by the person, or only names of formats.
        shown = {
            "www.netflix.com",
            "www.youtube.com",
            "tailscale.com",
            "www.w3.org",
            "www.apple.com",
            "developer.android.com",
        }
        for p in ours:
            text = p.read_text()
            for host in re.findall(r"https?://((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w.-])", text):
                if (
                    host in shown
                    or host.endswith((".example", ".local"))
                    or host in ("example.com",)
                ):
                    continue
                self.assertTrue(
                    any(
                        host == h or host.endswith("." + h)
                        for h in re.findall(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", said)
                    ),
                    f"{p.name} talks to {host}, which PRIVACY.md does not mention",
                )
            self.assertIsNone(
                re.search(
                    r"google-analytics|googletagmanager|sentry|posthog|mixpanel|amplitude|segment\.io|telemetry|sendBeacon",
                    text,
                    re.I,
                ),
                p.name,
            )
