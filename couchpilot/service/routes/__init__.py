# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The addresses the service answers, by subject. Importing a module here is what puts its addresses in the table."""

from . import chat, chrome, entrance, find, missions, player, playlist, remote, setup

__all__ = [
    "chat",
    "chrome",
    "entrance",
    "find",
    "missions",
    "player",
    "playlist",
    "remote",
    "setup",
]
