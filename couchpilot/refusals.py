# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""A refusal: something the program will not or cannot do, said so that a person or a program can act on it.

It is the one kind of error that is meant to be read. The command line prints it and ends with its exit code, the
service sends it to the phone, and Spudnik gets it as the answer of a tool. Anything else that is raised is a fault.
"""

from collections.abc import Iterable

# What a shell can meet. `tv --help --json` lists these, so they are a promise.
EXITS = {
    "unknown_command": 2,
    "unknown_flag": 2,
    "missing_argument": 2,
    "missing_value": 2,
    "invalid_value": 2,
    "extra_argument": 2,
    "not_a_video": 2,
    "own_player": 2,
    "not_found": 3,
    "nothing_playing": 5,
    "no_subtitles": 5,
    "no_tv_chosen": 5,
    "site_unreachable": 6,
    "stale_revision": 5,
    "locked": 6,
    "tv_unreachable": 6,
    "unknown_outcome": 7,
    "tv_rejected": 1,
    "missing_tool": 1,
    "internal": 1,
}
TRY_AGAIN = 6  # the exit code that says nothing was changed and the same command may work now

# What only the app, the remote and Spudnik's tools can meet.
APP_EXITS = {
    "app_failed": 1,
    "bad_code": 2,
    "browser_away": 1,
    "browser_failed": 1,
    "browser_slow": 1,
    "busy": 1,
    "changed": 5,
    "human_check": 1,
    "no_picture": 1,
    "no_sound": 1,
    "no_stream": 1,
    "not_applied": 1,
    "not_confirmed": 1,
    "not_paired": 5,
    "not_saved": 1,
    "nothing": 5,
    "signed_out": 1,
    "stopped": 1,
    "unsupported": 1,
}


class Refusal(Exception):
    """`next` holds commands that would help, `changed` says what became of the TV: none, partial or unknown."""

    def __init__(
        self,
        code: str,
        message: str,
        hint: str | None = None,
        next: Iterable[str] = (),
        changed: str = "none",
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.next = list(next)
        self.changed = changed
        self.exit = (EXITS | APP_EXITS)[code]
