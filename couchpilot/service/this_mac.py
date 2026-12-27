# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""This Mac itself: what it is called, and what can only be done in front of it."""

import subprocess

from ..settings import ROOT


def local_name() -> str:
    """Its name on the home network, which phones can find without knowing its number."""
    ask = ["scutil", "--get", "LocalHostName"]
    return subprocess.run(ask, capture_output=True, text=True).stdout.strip() + ".local"


def open_app() -> None:
    subprocess.run(["/usr/bin/open", "-b", "app.couchpilot"], capture_output=True)


def show_extension() -> None:
    """The two windows between which the extension is dragged or chosen: only a person can add it to Chrome."""
    folder = str(ROOT / "extension/manifest.json")
    subprocess.run(["/usr/bin/open", "-R", folder], capture_output=True)
    chrome = ["/usr/bin/open", "-a", "Google Chrome", "chrome://extensions"]
    subprocess.run(chrome, capture_output=True)
