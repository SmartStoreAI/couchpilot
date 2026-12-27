# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What is inside a video file, asked of ffprobe."""

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from ..refusals import Refusal
from ..settings import ROOT
from .files import MIME

# The installer's own copy comes first: it is only there when the Mac had none that works. An app opened from Finder
# does not have Homebrew on its PATH.
OURS, ALSO_IN = f"{ROOT}/tools:", ":/opt/homebrew/bin:/usr/local/bin"
AGAIN = "Install CouchPilot again. Your settings are kept."
ASKED = (
    "format=duration:"
    "stream=codec_type,codec_name,height,width,avg_frame_rate:"
    "stream_disposition=attached_pic"
)


def tool(name: str) -> str:
    path = shutil.which(name, path=OURS + os.environ.get("PATH", "") + ALSO_IN)
    if not path:
        raise Refusal("missing_tool", f"{name} isn't installed", AGAIN, ["brew install ffmpeg"])
    return path


def works(program: str) -> bool:
    """A Homebrew update can leave a program without a library it needs. Then no file is to blame."""
    return not subprocess.run([program, "-version"], capture_output=True, timeout=20).returncode


def convert_command(file: Path | str) -> str:
    """What makes a file the TV can play out of one it cannot."""
    made = Path(file).with_name(Path(file).stem + ".tv.mp4")
    return (
        f"ffmpeg -n -i {shlex.quote(str(file))} -c:v hevc_videotoolbox -q:v 65 -tag:v hvc1 -c:a aac "
        f"{shlex.quote(str(made))}"
    )


def probe(file: Path) -> dict:
    """{duration, warnings}. The warnings are what may go wrong on the TV, with the command that prevents it."""
    if file.suffix.lower() not in MIME:
        raise Refusal(
            "not_a_video",
            f"{file.name} is not a video file tv knows",
            "Known types: " + " ".join(MIME),
            ["tv list"],
        )
    ask = [tool("ffprobe"), "-v", "error", "-protocol_whitelist", "file", "-show_entries", ASKED]
    try:
        r = subprocess.run(
            [*ask, "-of", "json", str(file)],
            capture_output=True,
            text=True,
            timeout=20,
            stdin=subprocess.DEVNULL,
        )
        if not r.stdout and not works(ask[0]):
            raise Refusal("missing_tool", "ffprobe on this Mac doesn't start", AGAIN)
        info = json.loads(r.stdout or "{}")
    except (subprocess.TimeoutExpired, ValueError):
        info = {}
    streams = info.get("streams", [])
    pictures = [s for s in streams if s.get("codec_type") == "video"]
    # A cover inside the file is a video stream too.
    moving = [s for s in pictures if not s.get("disposition", {}).get("attached_pic")]
    if not moving:
        raise Refusal(
            "not_a_video",
            f"{file.name} doesn't contain a playable video",
            "The file may be incomplete or corrupted.",
            ["tv list"],
        )
    sounds = [
        s["codec_name"] for s in streams if s.get("codec_type") == "audio" and "codec_name" in s
    ]
    length = float(info.get("format", {}).get("duration") or 0)
    return {
        "duration": int(length) or None,
        "warnings": warnings(file, moving[0], sounds[0] if sounds else ""),
    }


def warnings(file: Path, video: dict, audio: str) -> list[str]:
    out = []
    frames, _, seconds = video.get("avg_frame_rate", "0/1").partition("/")
    fps = int(frames) / int(seconds or 1) if int(seconds or 1) else 0
    tall = min(video.get("height", 0), video.get("width", 0)) > 1080
    if video.get("codec_name") == "h264" and tall and fps > 31:
        out.append(
            "4K above 30 fps in H.264 is past what Google lists for Cast. If it stutters, convert it: "
            + convert_command(file)
        )
    if audio in ("dts", "truehd") or audio.startswith("pcm_"):
        out.append(
            f"The TV may play this without sound ({audio} audio). If it does, convert it: "
            + convert_command(file)
        )
    return out
