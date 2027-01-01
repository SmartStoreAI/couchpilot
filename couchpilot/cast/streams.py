# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What a web address holds, and whether the TV could play it."""

import re
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .. import net
from ..refusals import Refusal
from ..videos import tracks
from ..videos.files import MIME

PLAYLIST_LIMIT = 3_000_000
GLANCE = 64  # bytes, enough to tell a playlist from a page
HELP = ["tv play --help"]
PROTECTED = re.compile(r"METHOD=SAMPLE-AES|KEYFORMAT=\"(?!identity)")


def tag_uri(line: str) -> str | None:
    m = re.search(r'URI="([^"]*)"', line)
    return m[1] if m else None


def lines_in(playlist: str) -> list[str]:
    """The addresses in a playlist, which are its lines that are not tags."""
    return re.findall(r"^(?!#)\S+", playlist, re.M)


class Playlist:
    """A playlist's text and where it was found, which its relative addresses count from."""

    def __init__(self, url: str, headers: dict, origin: str | None, sure: bool = False):
        with net.fetch(url, headers, origin) as r:
            self.url = r.geturl()
            self.type = r.headers.get_content_type()
            named = ".m3u8" in url or "mpegurl" in (self.type or "").lower()
            body = r.read(PLAYLIST_LIMIT if named else GLANCE)
        self.found = body.startswith((b"#EXTM3U", b"\xef\xbb\xbf#EXTM3U"))
        self.is_page = body.startswith((b"<", b"\n<"))
        if (self.found or sure) and len(body) <= GLANCE:  # one that neither name nor type gave away
            body = net.fetch(url, headers, origin).read(PLAYLIST_LIMIT)
        self.text = body.decode("utf-8", "replace")


def parts_of(master: Playlist) -> list[str]:
    """The playlists a master playlist leads to: one for each quality, and for sound of its own."""
    if "#EXT-X-STREAM-INF" not in master.text:
        return []
    tags = r'^#EXT-X-(?:MEDIA|I-FRAME-STREAM-INF):.*URI="([^"]+)"'
    found = lines_in(master.text) + re.findall(tags, master.text, re.M)
    return [urljoin(master.url, address) for address in found]


def first_quality(master: Playlist) -> str:
    lines = [line.strip() for line in master.text.splitlines() if line.strip()]
    for tag, address in pairwise(lines):
        if tag.startswith("#EXT-X-STREAM-INF"):
            return urljoin(master.url, address)
    raise ValueError("a master playlist that leads nowhere")


def only_its_own_player(playlist: str, text: str, headers: dict, site: str | None) -> None:
    """Refuses when the site gives out the list of a video's pieces but not the pieces: some sign every request in
    their own player and turn everybody else away. That is their lock, and it is left alone."""
    first = next(iter(lines_in(text)), None)
    if not first:
        return
    for span in ("bytes=0-1023", None):  # some refuse only to give a part
        try:
            with net.fetch(urljoin(playlist, first), headers, site, span, timeout=6) as piece:
                piece.read(1)
                return
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403):
                return
            no = e
        except OSError:
            return  # a stumble: the relay asks again
    hint = "Ask Spudnik to put the page on, or press the CouchPilot TV button on it in Chrome."
    raise Refusal(
        "own_player", "This site lets only its own player have the video", hint, HELP
    ) from no


def inspect_stream(url: str, headers: dict) -> dict:
    """What a web address holds. Raises a refusal when the TV could not play it."""
    site = urlsplit(url).hostname
    try:
        top = Playlist(url, headers, site)
        if not top.found:
            return a_file(url, top)
        heads = text = top.text
        parts = parts_of(top)
        if parts:
            text = Playlist(first_quality(top), headers, site, sure=True).text
    except urllib.error.HTTPError as e:
        raise Refusal(
            "site_unreachable",
            f"{site} rejected the stream (HTTP {e.code})",
            "The video link may have expired. Reload the page in Chrome, start the video, and "
            "click CouchPilot TV again.",
            HELP,
        ) from e
    except (OSError, ValueError) as e:
        problem = f"{site} didn't return a playable stream"
        raise Refusal("site_unreachable", problem, type(e).__name__, HELP) from e
    if PROTECTED.search(heads + text):
        raise Refusal(
            "not_a_video",
            "This video is copy-protected and can only play in the site's own app",
            "Use the site's built-in Cast button or its TV app instead.",
            HELP,
        )
    only_its_own_player(first_quality(top) if parts else url, text, headers, site)
    live = "#EXT-X-ENDLIST" not in text and "PLAYLIST-TYPE:VOD" not in text
    length = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text))
    heights = [int(x) for x in re.findall(r"RESOLUTION=\d+x(\d+)", heads)]
    return {
        "kind": "hls",
        "type": "application/x-mpegURL",
        "duration": None if live else int(length) or None,
        "height": max(heights, default=None),
        "live": live,
        "fmp4": "#EXT-X-MAP" in text,
        "parts": parts,
        "captions": tracks.in_playlist(heads, top.url),
    }


def a_file(url: str, found: Playlist) -> dict:
    is_video = found.type.startswith("video/")
    if found.is_page or not (is_video or Path(urlsplit(url).path).suffix.lower() in MIME):
        raise Refusal(
            "not_a_video",
            "That link isn't a direct video stream",
            "To cast a video from a webpage, use the CouchPilot TV extension in Chrome.",
            HELP,
        )
    kind = found.type if is_video else "video/mp4"
    return {"kind": "file", "type": kind, "duration": None, "height": None, "live": False}


def inspect_all(streams: list[dict]) -> dict:
    """What each of these is, or why it cannot be played."""

    def one(s: dict) -> dict:
        try:
            return {**inspect_stream(s["url"], s.get("headers") or {}), "url": s["url"]}
        except Refusal as r:
            # The page's player has it at this moment, so a No to us is about who asks.
            ours = getattr(r.__cause__, "code", None) in (401, 403)
            return {"url": s.get("url"), "error": r.message, "hint": r.hint, "refused": ours}
        except Exception as e:
            return {"url": s.get("url"), "error": type(e).__name__}

    with ThreadPoolExecutor(6) as pool:
        return {"items": list(pool.map(one, streams[:12]))}
