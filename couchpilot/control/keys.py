# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The names of the remote's keys, ours and the TV's."""

from ..refusals import Refusal

KEYS = {
    "up": "DPAD_UP",
    "down": "DPAD_DOWN",
    "left": "DPAD_LEFT",
    "right": "DPAD_RIGHT",
    "ok": "DPAD_CENTER",
    "back": "BACK",
    "home": "HOME",
    "play_pause": "MEDIA_PLAY_PAUSE",
    "rewind": "MEDIA_REWIND",
    "forward": "MEDIA_FAST_FORWARD",
    "volume_up": "VOLUME_UP",
    "volume_down": "VOLUME_DOWN",
    "mute": "VOLUME_MUTE",
    "power": "POWER",
    "sleep": "SLEEP",
    "wake": "WAKEUP",
    "settings": "SETTINGS",
    "input": "TV_INPUT",
    "search": "SEARCH",
    "channel_up": "CHANNEL_UP",
    "channel_down": "CHANNEL_DOWN",
}
# The ones Spudnik may press: finding his way in an app, and nothing that switches or gets louder.
FOR_SPUDNIK = ("up", "down", "left", "right", "ok", "back", "home", "play_pause")


def refuse(code: str, message: str, hint: str | None = None) -> Refusal:
    return Refusal(code, message, hint, ["tv remote"])


def not_paired() -> Refusal:
    hint = "Pair it once, with the code the TV shows."
    return refuse("not_paired", "This Mac is not paired with the TV yet", hint)


def named(key: object) -> str:
    """The TV's name for one of our keys."""
    if key not in KEYS:
        problem = f"no key called {str(key)[:40]}"
        raise refuse("invalid_value", problem, "Keys: " + " ".join(KEYS))
    return KEYS[str(key)]
