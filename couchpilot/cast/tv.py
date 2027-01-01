# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What every TV is to the rest of the program, whether it is the real one or the stand-in."""

from typing import Any, Protocol, TypedDict

# What the keeper needs to serve one video, as player.prepare makes it. A file of this Mac's has `file`; web video has
# `url`, `headers`, `page`, and what streams.inspect_stream found. Both have title, duration, at, subs (a file), tracks
# (every language there is, subs the first) and once.
Source = dict[str, Any]
# A video found on a web page or in a library: url, headers, title and page, and sometimes duration, and words (a
# library's subtitles) or tracks (a website's, see videos/tracks.py).
Stream = dict[str, Any]

PLAYER = "Default Media Receiver"  # the app on the TV that plays what is sent to it


class Snapshot(TypedDict):
    """What the TV says it is doing. `url` is the keeper's private address, so callers get player.State instead."""

    state: str  # idle, playing, paused, buffering or other_app
    title: str | None
    url: str | None
    position: int | None
    duration: int | None
    volume: int
    app: str | None
    rev: str  # changes with every video, so a command can say which one it means


class TV(Protocol):
    host: str

    def snapshot(self) -> Snapshot: ...
    def refresh(self) -> None: ...
    def load(self, src: Source, kept: Any = None) -> str: ...
    def show(self, url: str, title: str) -> None: ...
    def do(self, action: str, value: Any = None) -> None: ...
    def muted(self) -> bool: ...
    def lan_ip(self) -> str: ...
    def close(self) -> None: ...


def rejected(src: Source) -> tuple[str, list[str]]:
    """What to try when the TV will not play it: a hint, and the commands."""
    from ..videos.probe import convert_command

    if src.get("file"):
        return "It needs converting to a format the TV decodes.", [convert_command(src["file"])]
    hint = "The site may use a format or protection the TV's Cast player cannot open."
    return hint, ["tv status"]


def container(src: Source) -> dict[str, str] | None:
    """The Cast player assumes MPEG-TS inside HLS unless it is told otherwise."""
    if not src.get("fmp4"):
        return None
    return {"hlsSegmentFormat": "fmp4", "hlsVideoSegmentFormat": "fmp4"}


def open_on(
    mc: Any, src: Source, offer: dict, at: float | None, on: list[int] | None = None
) -> None:
    """Asks the TV's player for the video, with all its subtitles: the first is shown, or the tracks `on`."""
    kind, subs = stream_type(src), offer["subs"]
    media: dict[str, Any] = dict(container(src) or {})
    if not subs:
        return mc.play_media(
            offer["video"],
            offer["type"],
            title=src["title"],
            current_time=at or None,
            stream_type=kind,
            media_info=media,
        )
    # The library's own way knows one track only.
    media |= {
        "contentId": offer["video"],
        "contentType": offer["type"],
        "streamType": kind,
        "metadata": {"metadataType": 0, "title": src["title"]},
        "textTrackStyle": {
            "backgroundColor": "#FFFFFF00",
            "edgeType": "OUTLINE",
            "edgeColor": "#000000FF",
        },
        "tracks": [
            {
                "trackId": n,
                "type": "TEXT",
                "subtype": "SUBTITLES",
                "trackContentId": sub["url"],
                "trackContentType": "text/vtt",
                "name": sub["label"],
                "language": sub["lang"],
            }
            for n, sub in enumerate(subs, 1)
        ],
    }
    ask = {"type": "LOAD", "media": media, "autoplay": True, "customData": {}}
    if at:
        ask["currentTime"] = at
    mc.send_message({**ask, "activeTrackIds": [1] if on is None else on}, inc_session_id=True)


def stream_type(src: Source) -> str:
    return "LIVE" if src.get("live") else "BUFFERED"
