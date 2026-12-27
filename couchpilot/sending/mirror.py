# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The Mac's whole screen on the TV, by macOS's own Screen Mirroring."""

import os
import subprocess

from .. import settings
from ..refusals import Refusal


def screen(want: str) -> str:
    """ "on", "off", "toggle", or "state" to only ask. The app does it (mac/app.m), since macOS lets only an app that
    the person has allowed press the button for it."""
    app = os.environ.get("COUCH_APP")
    if not app:
        problem = "Open CouchPilot from Applications to show your whole screen"
        raise Refusal("app_failed", problem)
    tv = settings.env("TV_NAME")
    if not tv:
        raise Refusal("no_tv_chosen", "No TV selected", "Choose your TV in Settings.")
    try:
        r = subprocess.run(
            [app, "--mirror", want, tv],
            capture_output=True,
            text=True,
            timeout=90,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        problem = "Your Mac took too long to start Screen Mirroring"
        raise Refusal("app_failed", problem, "Try again.") from e
    if r.returncode:
        said = r.stderr.strip().splitlines() or ["Couldn't show your screen on TV"]
        raise Refusal("not_confirmed", said[-1])
    return r.stdout.strip()


def make_room() -> None:
    """Something better is on its way: the mirrored screen lets go of the TV first."""
    if os.environ.get("COUCH_APP") and screen("state") != "off":
        screen("off")
