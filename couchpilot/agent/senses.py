# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What Spudnik sees and hears of a video. Both come from the file, or from the stream the keeper relays, and not from
the TV: so it is the exact frame, and any moment of it."""

import base64
import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from .. import store
from ..cast.player import State
from ..refusals import Refusal
from ..videos.probe import tool
from ..words import clock

Lines = list[tuple[float, str]]  # (second, words)
PIECE = 300  # seconds of sound that are written down at a time, and kept
SHORT = 180  # up to this many are done in one go, and not kept
VIDEOS_KEPT = 10
LISTENER = Path(__file__).with_name("hear.py")


def source(state: State) -> str | None:
    """Where the Mac can read the playing video from: the file, or the keeper that relays the stream."""
    if state["file"]:
        return state["file"]
    url = store.read("current.json", {}).get("url", "")
    return url if state["page"] and url.startswith("http") else None


def media(args: list[str], src: str, at: float, timeout: float = 40) -> bytes:
    """What ffmpeg makes of the video from a moment on."""
    if not src.startswith("http"):
        may_open = ["-protocol_whitelist", "file"]
    elif ".m3u8" in src:
        may_open = ["-protocol_whitelist", "http,tcp,crypto,data", "-allowed_extensions", "ALL"]
    else:
        may_open = []
    command = [tool("ffmpeg"), "-v", "error", *may_open, "-ss", str(max(0, at)), "-i", src, *args]
    r = subprocess.run(command, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if r.returncode or not r.stdout:
        said = r.stderr.decode("utf-8", "replace").splitlines() or [""]
        raise Refusal("no_picture", "Couldn't read that part of the video", said[-1][:200])
    return r.stdout


def frame(src: str, at: float) -> bytes:
    size = ["-vf", "scale='min(1280,iw)':-2", "-q:v", "4"]
    return media(["-frames:v", "1", *size, "-f", "mjpeg", "-"], src, at)


def image(jpeg: bytes) -> dict:
    """A picture as MCP sends it."""
    return {
        "type": "image",
        "data": base64.b64encode(jpeg).decode(),
        "mimeType": "image/jpeg",
    }


def ear(
    src: str,
    video: str,
    at: float,
    length: float,
    going: Callable[[int, int], bool] = lambda done, of: True,
) -> list[str]:
    """What was said, as lines. Long stretches are done in five-minute pieces and kept, so a second question about the
    episode is free. `going` is told how far it is, and says whether to go on."""
    if length <= SHORT:
        return spelled(hear(src, max(0, at - length), at))
    first, last = int(max(0, at - length) // PIECE), int(max(0, at - 1) // PIECE)
    known = store.read("heard.json", {}).get(video) or {"pieces": {}}
    pieces = known["pieces"]
    for n in range(first, last + 1):
        if str(n) in pieces:
            continue
        if not going(n - first + 1, last - first + 1):
            raise Refusal("stopped", "Stopped")
        whole = (n + 1) * PIECE
        end = min(whole, at) if n == last else whole
        pieces[str(n)] = spelled(hear(src, n * PIECE, end))
        if end == whole:
            keep_heard(video, known)
    return [line for n in range(first, last + 1) for line in pieces[str(n)]]


def keep_heard(video: str, known: dict) -> None:
    def change(heard: dict) -> dict:
        others = [(v, kept) for v, kept in heard.items() if v != video]
        return dict([*others[-(VIDEOS_KEPT - 1) :], (video, known)])

    store.update("heard.json", {}, change)


def hear(src: str, start: float, end: float) -> Lines:
    """The speech between two moments, written down by hear.py on this Mac."""
    sound = ["-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]
    with tempfile.NamedTemporaryFile(suffix=".raw") as f:
        f.write(media(["-t", str(max(3, end - start)), *sound], src, start, 240))
        f.flush()
        try:  # the first time, it fetches the model
            r = subprocess.run(
                [str(LISTENER), f.name],
                capture_output=True,
                text=True,
                timeout=900,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as e:
            problem = "Downloading the speech model timed out. It will resume next time."
            raise Refusal("no_sound", problem) from e
    try:
        lines = json.loads(r.stdout.strip().splitlines()[-1])
        return [(round(start + at, 1), words) for at, words in lines]
    except (IndexError, ValueError) as e:
        raise Refusal("no_sound", "Couldn't transcribe the audio", r.stderr[-200:]) from e


def spelled(lines: Lines) -> list[str]:
    return [f"{clock(at)} {words}" for at, words in lines]
