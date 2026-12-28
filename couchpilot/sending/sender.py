# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""One button for "put this on the TV": looks at what is in front on the Mac and sends it the best way there is.

A video goes as the video itself, a streaming title to that service's own app, pictures and pages one by one, turned
from the phone. For anything else the whole screen is shown, by macOS's own Screen Mirroring; asked again, that stops.
Only a person can start this, since it reads whatever is on the screen: other people's agents have no tool for it, and
the couch agent can only ask to show the whole screen, which waits for a Yes on the phone.
"""

import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ..browser.sites import saved_site
from ..cast import player
from ..refusals import Refusal
from ..videos.files import MIME, is_typescript
from ..words import UNSAFE, clock
from . import front, mirror

STILLS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".heif",
    ".gif",
    ".tif",
    ".tiff",
    ".webp",
    ".bmp",
}
SERVICES = {
    "netflix.com": "Netflix",
    "disneyplus.com": "Disney+",
    "hulu.com": "Hulu",
    "primevideo.com": "Prime Video",
    "max.com": "Max",
    "hbomax.com": "Max",
    "tubitv.com": "Tubi",
    "crunchyroll.com": "Crunchyroll",
}
NO_TITLE = re.compile(r"/(browse|search|login|account|home|profiles?|hub)\b")
LOCKED = ("com.apple.loginwindow", "com.apple.ScreenSaver.Engine")
CHROME, SAFARI = "com.google.Chrome", "com.apple.Safari"
BARELY = 5  # seconds into a video that count as its beginning
MOST = 400  # files at once


def send(couch) -> str:
    """Puts what is in front of the person on the TV, and says in a few words what happened."""
    app, _ = front.front()
    if not app or app in LOCKED:
        raise Refusal("not_found", "Unlock your Mac first")
    if app == CHROME:
        return send_from_chrome(couch)
    if app == SAFARI:
        url = front.script("Safari", "return URL of front document")
        return send_address(couch, url) or mirror.screen("toggle")
    paths, at = front.files_in_front(app)
    return send_files(couch, paths, at) if paths else mirror.screen("toggle")


def send_from_chrome(couch) -> str:
    try:
        page = couch.bridge.call("front")
    except Refusal:
        page = {"elsewhere": True}  # no button in this Chrome, or it is not running
    if page.get("url"):
        return send_page(couch, page)
    said = None
    if page.get("elsewhere"):  # another profile: its address is enough for the TV's own apps
        url = front.script("Google Chrome", "return URL of active tab of front window")
        said = send_address(couch, url)
    return said or mirror.screen("toggle")


def send_address(couch, url: str | None, at: float | None = 0) -> str | None:
    """Sends an address to the app on the TV that is made for it. None when there is none."""
    video = youtube(url)
    if video:
        id_, its_own = video
        start = int(at or its_own)
        mirror.make_room()
        later = start > BARELY
        address = f"https://www.youtube.com/watch?v={id_}"
        couch.clicker.launch(address + (f"&t={start}s" if later else ""))
        return "Opened in YouTube on TV" + (f", at {clock(start)}" if later else "")
    name = service(url)
    if name:
        mirror.make_room()
        couch.clicker.launch(url)
        return f"Opened in {name} on TV"
    return None


def send_page(couch, page: dict) -> str:
    """A page of Chrome's: its video, or to the TV's own app for it. It is paused here once it is on there."""
    url, video = page.get("url") or "", page.get("video") or {}
    said = send_address(couch, url, video.get("at"))
    if not said:
        stream = the_video(couch, page.get("streams") or [])
        if not stream:
            return mirror.screen("toggle")
        stream |= {"title": page.get("title"), "page": url}
        if saved_site(url):
            couch.playback.keep_stream(url, stream)
        mirror.make_room()
        at = video.get("at") or 0
        couch.playback.put_on(stream, None, at if at > BARELY else 0)
        said = f"Playing {UNSAFE.sub('', page.get('title') or 'the video')[:60]}"
    try:
        couch.bridge.call("pause", tab=page.get("tab"))
    except Refusal:
        pass
    return said


def the_video(couch, streams: list[dict]) -> dict | None:
    try:
        return dict(couch.playback.best(streams)) if streams else None
    except Refusal:
        return None


def send_files(couch, paths: list[str], at: float | None = None) -> str:
    found: list[Path] = []
    for path in map(Path, paths[:MOST]):
        if path.is_dir() and not path.suffix:
            found += sorted(p for p in path.iterdir() if not p.name.startswith("."))
        else:
            found.append(path)
    stills = [p for p in found if p.suffix.lower() in STILLS]
    pages = [p for p in found if p.suffix.lower() == ".pdf"]
    films = (p for p in found if p.suffix.lower() in MIME and not is_typescript(p))
    film = None if stills else next(films, None)
    if film:
        mirror.make_room()
        player.change("play", {"at": at} if at else {}, film, couch.link.get())
        return f"Playing {film.stem[:60]}"
    if not pages and not stills:
        hint = "Videos, photos, and PDFs are supported."
        raise Refusal("not_a_video", "Unsupported file type", hint)
    mirror.make_room()
    couch.deck.open(pages[0] if pages else stills)
    return f"Showing {couch.deck.title} · Control slides from your phone"


def youtube(url: str | None) -> tuple[str, int] | None:
    """(video, seconds) of a YouTube address, or None."""
    u = urlsplit(url or "")
    host = (u.hostname or "").removeprefix("www.").removeprefix("m.")
    query = parse_qs(u.query)
    id_ = ""
    if host == "youtu.be":
        id_ = u.path[1:]
    elif host == "youtube.com" and u.path.startswith("/shorts/"):
        id_ = u.path.split("/")[2]
    elif host in ("youtube.com", "music.youtube.com"):
        id_ = query.get("v", [""])[0]
    if not re.fullmatch(r"[\w-]{11}", id_):
        return None
    seconds = re.match(r"\d+", query.get("t", ["0"])[0])
    return id_, int(seconds[0]) if seconds else 0


def service(url: str | None) -> str | None:
    """The streaming service whose own app should open this, when the address names a title."""
    u = urlsplit(url or "")
    host = u.hostname or ""
    if host.endswith("amazon.com") and "/video/" in u.path:
        return "Prime Video"
    if len(u.path) <= 5 or NO_TITLE.search(u.path):
        return None
    return next((n for h, n in SERVICES.items() if host == h or host.endswith("." + h)), None)
