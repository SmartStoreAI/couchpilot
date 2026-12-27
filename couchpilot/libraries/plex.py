# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The owner's own Plex server."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlencode

from ..catalogue import covers
from ..refusals import Refusal
from ..videos import progress
from ..words import UNSAFE
from .common import AFTER, fits, listing, me, numbered, save, short_id
from .request import ask

KINDS = {"movie": "film", "show": "series"}
SUBTITLES = 3  # the number of that kind of stream
# What the TV can play, in Plex's own words for it.
PROFILE = (
    "add-transcode-target(type=videoProfile&context=streaming&protocol=hls&container=mpegts"
    "&videoCodec=h264&audioCodec=aac&replace=true)"
)
PINS = "https://plex.tv/api/v2/pins"
RESOURCES = "https://clients.plex.tv/api/v2/resources?includeHttps=1&includeRelay=1"


def identity(token: str | None = None) -> dict[str, str]:
    """The headers Plex wants with every question: who is asking, and the key."""
    who = {
        "X-Plex-Client-Identifier": me(),
        "X-Plex-Product": "CouchPilot",
        "X-Plex-Version": "1.0",
        "X-Plex-Platform": "Chrome",
        "X-Plex-Device-Name": "CouchPilot",
    }
    return who | ({"X-Plex-Token": token} if token else {})


class Plex:
    def __init__(self, server: dict):
        self.server, self.name = server, server["name"]
        self.url = server["url"].rstrip("/")

    def headers(self) -> dict[str, str]:
        return identity(self.server["token"])

    def get(self, path: str, **query: Any) -> dict:
        asked = f"?{urlencode(query)}" if query else ""
        return ask(f"{self.url}{path}{asked}", self.headers()).get("MediaContainer") or {}

    def items(self, path: str, **query: Any) -> list[dict]:
        return self.get(path, **query).get("Metadata") or []

    def ref(self, id_: str) -> str:
        return f"plex:{self.server['id']}:{id_}"

    def item(self, i: dict) -> dict:
        show = i.get("grandparentTitle") if i["type"] == "episode" else None
        spot = numbered(i.get("parentIndex"), i.get("index"))
        about = [i["title"]] if show else [i.get("year"), KINDS.get(i["type"])]
        cover = i.get("grandparentThumb") or i.get("thumb")
        return {
            "ref": self.ref(i["ratingKey"]),
            "title": f"{show}, {spot}" if show and spot else i["title"],
            "about": listing(about),
            "kind": i["type"],
            "from": self.name,
            "position": int(i.get("viewOffset") or 0) // 1000,
            "duration": int(i.get("duration") or 0) // 1000,
            "art": covers.name_for(self.url + cover, self.headers()) if cover else None,
        }

    def search(self, words: str) -> list[dict]:
        hubs = self.get("/hubs/search", query=words, limit=10).get("Hub") or []
        wanted = [hub for hub in hubs if hub.get("type") in KINDS]
        return [self.item(i) for hub in wanted for i in hub.get("Metadata") or []]

    def shelf(self) -> tuple[list[dict], list[dict]]:
        begun, new = self.items("/library/onDeck")[:12], self.items("/library/recentlyAdded")[:24]
        return (
            [self.item(i) for i in begun if i["type"] in ("movie", "episode")],
            [self.item(i) for i in new if i["type"] in ("movie", "show", "episode")],
        )

    def stream(self, id_: str) -> dict:
        i = self.items(f"/library/metadata/{id_}", includeOnDeck=1)[0]
        if i["type"] in ("show", "season"):
            i = self.where_they_are(i, id_)
        item, media = self.item(i), i["Media"][0]
        part = media["Part"][0]
        if i.get("grandparentRatingKey"):
            AFTER[item["ref"]] = self.after(i)
        if fits(media.get("container"), media.get("videoCodec"), [media.get("audioCodec")]):
            url = self.url + part["key"]
        else:
            url = self.converted(i["ratingKey"])
        chosen = [
            self.url + s["key"]
            for s in part.get("Stream") or []
            if s.get("streamType") == SUBTITLES and s.get("key") and s.get("selected")
        ]
        words = chosen[0] if chosen else None
        return {**item, "url": url, "headers": self.headers(), "words": words}

    def where_they_are(self, show: dict, id_: str) -> dict:
        deck = show.get("OnDeck") or {}
        deck = deck.get("Metadata") if isinstance(deck, dict) else deck
        if deck:
            episode = deck[0] if isinstance(deck, list) else deck
        else:
            episode = next(iter(self.items(f"/library/metadata/{id_}/allLeaves")), None)
        if not episode:
            raise Refusal("not_found", f"No episodes found for {show['title']}")
        return self.items(f"/library/metadata/{episode['ratingKey']}")[0]

    def after(self, episode: dict) -> str | None:
        show = f"/library/metadata/{episode['grandparentRatingKey']}/allLeaves"
        every = [e["ratingKey"] for e in self.items(show)]
        if episode["ratingKey"] not in every:
            return None
        rest = every[every.index(episode["ratingKey"]) + 1 :]
        return self.ref(rest[0]) if rest else None

    def converted(self, id_: str) -> str:
        """Where the server makes something of it that the TV can play."""
        query = {
            "path": f"/library/metadata/{id_}",
            "mediaIndex": 0,
            "partIndex": 0,
            "protocol": "hls",
            "directPlay": 0,
            "directStream": 1,
            "subtitles": "none",
            "videoResolution": "1920x1080",
            "maxVideoBitrate": 12000,
            "transcodeSessionId": secrets.token_hex(12),
            "X-Plex-Client-Profile-Extra": PROFILE,
            **self.headers(),
        }
        return f"{self.url}/video/:/transcode/universal/start.m3u8?" + urlencode(query)

    def progress(
        self, id_: str, at: float, duration: float | None, paused: bool, over: bool
    ) -> None:
        now = {
            "ratingKey": id_,
            "key": f"/library/metadata/{id_}",
            "state": "stopped" if over else "paused" if paused else "playing",
            "time": int(at * 1000),
            "duration": int((duration or 0) * 1000),
        }
        ask(f"{self.url}/:/timeline?{urlencode(now)}", self.headers(), {}, "POST", raw=True)
        if over and progress.all_but_over(at, duration):
            seen = urlencode({"identifier": "com.plexapp.plugins.library", "key": id_})
            ask(f"{self.url}/:/scrobble?{seen}", self.headers(), {}, "PUT", raw=True)


# ---------- signing in ----------


def begin() -> tuple[dict, str]:
    """What to wait for, and the page of Plex's own where the person signs in."""
    pin = ask(PINS + "?strong=true", identity(), {}, "POST")
    who = {"clientID": me(), "code": pin["code"], "context[device][product]": "CouchPilot"}
    return {"pin": int(pin["id"])}, "https://app.plex.tv/auth#?" + urlencode(who)


def agreed(under_way: dict) -> bool:
    """Has the person said yes yet? If so, every server they can reach is saved."""
    token = ask(f"{PINS}/{under_way['pin']}", identity()).get("authToken")
    if not token:
        return False
    found = [r for r in ask(RESOURCES, identity(token)) if "server" in (r.get("provides") or "")]
    with ThreadPoolExecutor(4) as pool:
        good = [server for server in pool.map(reach, found) if server]
    if not good:
        answers = "that answers" if found else "of its own"
        problem = f"That Plex account has no server {answers}"
        raise Refusal("not_found", problem, "Make sure your Plex Media Server is online.")
    save(lambda servers: {**servers, **{server["id"]: server for server in good}})
    return True


def reach(server: dict) -> dict | None:
    """A server by the nearest way that answers: at home first, through Plex's own computers last."""
    connections = server.get("connections") or []
    connections.sort(key=lambda c: (not c.get("local"), bool(c.get("relay"))))
    ways = []
    for c in connections:
        ways.append(c["uri"])
        if c.get("local"):  # some routers block the first kind
            ways.append(f"http://{c['address']}:{c['port']}")
    for way in ways:
        try:
            ask(way + "/identity", identity(server["accessToken"]), timeout=3)
        except Refusal:
            continue
        return {
            "id": short_id(server["clientIdentifier"]),
            "kind": "plex",
            "name": UNSAFE.sub("", server["name"])[:40],
            "url": way,
            "token": server["accessToken"],
        }
    return None
