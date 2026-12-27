# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Text that goes to or comes from people: times, titles, and what to take out of them."""

import re
import sys

# Control characters, and invisible ones that can hide or reorder what a person reads.
UNSAFE = re.compile(
    "[\x00-\x1f\x7f-\x9f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]"
)
TIME = re.compile(r"\d{1,6}|\d{1,3}:[0-5]\d|\d{1,2}:[0-5]\d:[0-5]\d", re.ASCII)


def clock(at: float | None) -> str:
    """3725 as 1:02:05. Nothing yet is the beginning."""
    s = int(at or 0)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


def seconds(text: str) -> int | None:
    """1:02:05 as 3725, or None when it is not a time."""
    if not TIME.fullmatch(text):
        return None
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(part)
    return total


def plain(title: str | None) -> str:
    """A page chose this title; it may not look like the app's own brackets and tags."""
    return re.sub(r"[\[\]<>\"\n]+", " ", title or "")[:150]


def note(text: str) -> None:
    """Something for the person at the terminal, kept out of what a program would read."""
    print(text, file=sys.stderr)


def complain(who: str, problem: object) -> None:
    """A fault that nobody asked about, for the app's log."""
    print(f"{who}: {problem}", file=sys.stderr, flush=True)
