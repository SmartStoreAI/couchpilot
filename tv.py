#!/usr/bin/env -S uv run --quiet --script
# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
# /// script
# requires-python = "==3.11.*"
# dependencies = ["pychromecast==14.1.1", "segno==1.6.6", "certifi", "androidtvremote2==0.3.3"]
# ///
"""The `tv` command, and the one door into the package.

Free from couchpilot.smartfront.ai. Not open source. Its maker does not allow anyone else to sell it, republish it or
change its license. A copy that is sold, or has no notices, is unauthorized.

The app, its login item and the shell's `tv` all start this file by its path, and uv reads the lines above to run it.
"""

from couchpilot.cli.main import entry

if __name__ == "__main__":
    entry()
