# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Where each video was left, so that it can go on from there. A video is known by its path or its page's address."""

from .. import store

KEPT = 500


def positions() -> dict[str, dict]:
    """{video: {position, duration}}"""
    return store.read("positions.json", {})


def all_but_over(position: float, duration: float | None) -> bool:
    """Only the credits are left: in the last twentieth, or the last two minutes of an episode or a film."""
    if not duration:
        return False
    return position > duration * 0.95 or (duration > 900 and duration - position < 120)


def remember(video: str, position: float | None, duration: float | None) -> None:
    """Keep where a video stopped, unless it has barely started or is all but over."""
    # Last writer wins: two videos ending in the same second could lose one position.
    left = positions()
    left.pop(str(video), None)
    if position and position > 30 and not all_but_over(position, duration):
        left[str(video)] = {"position": position, "duration": int(duration or 0)}
    store.write("positions.json", dict(list(left.items())[-KEPT:]))
