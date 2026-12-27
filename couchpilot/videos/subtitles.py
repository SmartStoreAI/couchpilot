# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Subtitles: found beside a video, turned into what the TV reads, and looked up as text."""

import re
import subprocess
from pathlib import Path

from .. import store
from ..refusals import Refusal
from ..words import clock
from .probe import tool

KINDS = (".srt", ".vtt", ".ass")
CUE = re.compile(r"(?:(\d+):)?(\d\d):(\d\d)\.\d+ --> .*\n((?:.+\n?)+)")
HELP = ["tv play --help"]


def to_vtt(subs: Path | str, video: Path | str | None = None) -> bytes:
    """A subtitle file, or the track "embedded" in the video, as WebVTT."""
    source = str(video if subs == "embedded" else subs)
    read = [tool("ffmpeg"), "-v", "error", "-protocol_whitelist", "file,pipe", "-i", source]
    r = subprocess.run(
        [*read, "-map", "0:s:0", "-f", "webvtt", "-"],
        capture_output=True,
        timeout=100,
        stdin=subprocess.DEVNULL,
    )
    if r.returncode or b"-->" not in r.stdout:
        raise Refusal(
            "invalid_value",
            f"{Path(source).name} has no subtitles tv can read",
            "Use an .srt, .vtt or .ass file; picture subtitles do not work.",
            HELP,
        )
    return r.stdout


def find_subs(choice: Path | str, video: Path | None) -> str | None:
    """The --subs value as a path, "embedded", or None."""
    if choice == "off" or (choice == "auto" and not video):
        return None
    if choice == "auto":
        assert video
        return beside(video)
    if choice == "embedded" and not video:
        problem = "--subs embedded needs a video file on this Mac"
        raise Refusal("invalid_value", problem, next=HELP)
    if isinstance(choice, Path) and not choice.is_file():
        raise Refusal("not_found", f"no subtitle file at {choice}", next=HELP)
    to_vtt(choice, video)  # refused now, and not once the TV is waiting for it
    return str(choice)


def beside(video: Path) -> str | None:
    """film.srt or film.en.srt next to film.mkv, if it can be read."""
    for file in sorted(video.parent.iterdir()):
        ours = file.stem == video.stem or file.stem.startswith(video.stem + ".")
        if ours and file.suffix.lower() in KINDS:
            try:
                to_vtt(file)
            except Refusal:
                continue
            return str(file)
    return None


def spoken() -> list[tuple[int, str]]:
    """The track the video on the TV was started with, as (second, words)."""
    kept = store.read("current.json", {}).get("subs_text")
    try:
        text = Path(kept).read_text() if kept else ""
    except OSError:
        text = ""
    return [
        (
            int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3]),
            re.sub("<[^>]+>", "", m[4]).strip(),
        )
        for m in CUE.finditer(text)
    ]


def track() -> list[tuple[int, str]]:
    """The same, each on one line."""
    return [(at, words.replace("\n", " ")) for at, words in spoken()]


def cues(near: float, before: float = 90, after: float = 1) -> list[str]:
    """Subtitle lines around a moment, each with its time."""
    lines = [
        f"{clock(at)} {words}" for at, words in spoken() if near - before <= at <= near + after
    ]
    return lines[-40:]
