# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The owner's own Jellyfin server."""

import json
import re
import secrets
import socket
import time
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from ..catalogue import covers
from ..refusals import Refusal
from ..videos import progress
from ..words import UNSAFE
from .common import AFTER, fits, listing, me, numbered, save, short_id
from .request import ask

PEOPLE = "/Users"  # a part of its addresses, kept apart so that share.sh does not take it for someone's home folder
TICKS = 1e7  # to the second
KINDS = {"Movie": "film", "Series": "series"}
QUESTION, PORT = b"who is JellyfinServer?", 7359


class Jellyfin:
    def __init__(self, server: dict):
        self.server, self.name = server, server["name"]
        self.url = server["url"].rstrip("/")

    def headers(self) -> dict[str, str]:
        return {"Authorization": authorization(self.server.get("token"))}

    def get(self, path: str, **query: Any) -> Any:
        asked = urlencode({"userId": self.server["user"], **query})
        return ask(f"{self.url}{path}?{asked}", self.headers())

    def item(self, i: dict) -> dict:
        show = i.get("SeriesName")
        spot = numbered(i.get("ParentIndexNumber"), i.get("IndexNumber"))
        if show and spot:
            title = f"{show}, {spot}"
        else:
            title = re.sub(r"\s*\((19|20)\d\d\)$", "", i["Name"])
        about = [i["Name"]] if show else [i.get("ProductionYear"), KINDS.get(i["Type"])]
        art = None
        if show or (i.get("ImageTags") or {}).get("Primary"):
            of = i.get("SeriesId") if show else i["Id"]
            art = covers.name_for(f"{self.url}/Items/{of}/Images/Primary?maxHeight=450", {})
        seen = i.get("UserData") or {}
        return {
            "ref": f"jellyfin:{self.server['id']}:{i['Id']}",
            "title": title,
            "about": listing(about),
            "kind": i["Type"].lower(),
            "from": self.name,
            "position": int(seen.get("PlaybackPositionTicks", 0) / TICKS),
            "duration": int((i.get("RunTimeTicks") or 0) / TICKS),
            "art": art,
        }

    def search(self, words: str) -> list[dict]:
        kinds = {"recursive": "true", "includeItemTypes": "Movie,Series"}
        found = self.get("/Items", searchTerm=words, **kinds, limit=12)
        return [self.item(i) for i in found["Items"]]

    def shelf(self) -> tuple[list[dict], list[dict]]:
        begun = self.get("/UserItems/Resume", mediaTypes="Video", limit=8)["Items"]
        begun += self.get("/Shows/NextUp", limit=8)["Items"]
        once = {i["Id"]: i for i in begun}.values()
        new = self.get("/Items/Latest", limit=16)
        return [self.item(i) for i in once], [self.item(i) for i in new]

    def stream(self, id_: str) -> dict:
        i = self.get(f"/Items/{id_}")
        if i["Type"] in ("Series", "Season"):
            i = self.where_they_are(i)
        item, media = self.item(i), i["MediaSources"][0]
        if i.get("SeriesId"):
            AFTER[item["ref"]] = self.after(i)
        return {
            **item,
            "url": self.address(i["Id"], media),
            "headers": self.headers(),
            "words": self.subtitles(i["Id"], media),
        }

    def where_they_are(self, show: dict) -> dict:
        id_ = show.get("SeriesId") or show["Id"]
        todo = (
            self.get("/Shows/NextUp", seriesId=id_, limit=1)["Items"]
            or self.get(f"/Shows/{id_}/Episodes", limit=1)["Items"]
        )
        if not todo:
            raise Refusal("not_found", f"No episodes found for {show['Name']}")
        return self.get(f"/Items/{todo[0]['Id']}")

    def after(self, episode: dict) -> str | None:
        id_, show = episode["Id"], episode["SeriesId"]
        two = self.get(f"/Shows/{show}/Episodes", startItemId=id_, limit=2)["Items"]
        after = next((e for e in two if e["Id"] != id_), None)
        return self.item(after)["ref"] if after else None

    def address(self, id_: str, media: dict) -> str:
        """The file itself when the TV can play it, or else what the server makes of it."""
        lines = media.get("MediaStreams") or []
        video: dict = next((s for s in lines if s["Type"] == "Video"), {})
        sounds = [s for s in lines if s["Type"] == "Audio"]
        sounds.sort(key=lambda s: s.get("Index") != media.get("DefaultAudioStreamIndex"))
        box = media.get("Container")
        if fits(box, video.get("Codec"), [s.get("Codec") for s in sounds]):
            ending = re.split(r"\W+", str(box).lower())[0]
            ending = "mp4" if ending in ("mov", "m4v") else ending
            query = urlencode({"static": "true", "mediaSourceId": media["Id"]})
            return f"{self.url}/Videos/{id_}/stream.{ending}?{query}"
        convert = {
            "mediaSourceId": media["Id"],
            "videoCodec": "h264",
            "audioCodec": "aac",
            "videoBitRate": 12_000_000,
            "audioBitRate": 192_000,
            "maxAudioChannels": 2,
            "maxHeight": 1080,
            "segmentContainer": "ts",
            "deviceId": me(),
            "playSessionId": secrets.token_hex(8),
            "ApiKey": self.server["token"],
        }
        return f"{self.url}/Videos/{id_}/master.m3u8?" + urlencode(convert)

    def subtitles(self, id_: str, media: dict) -> str | None:
        for s in media.get("MediaStreams") or []:
            chosen = s.get("Index") == media.get("DefaultSubtitleStreamIndex")
            if s["Type"] == "Subtitle" and s.get("IsTextSubtitleStream") and chosen:
                track = f"{media['Id']}/Subtitles/{s['Index']}/Stream.vtt"
                return f"{self.url}/Videos/{id_}/{track}"
        return None

    def progress(
        self, id_: str, at: float, duration: float | None, paused: bool, over: bool
    ) -> None:
        now = {
            "ItemId": id_,
            "MediaSourceId": id_,
            "PositionTicks": int(at * TICKS),
            "IsPaused": paused,
        }
        ask(f"{self.url}/Sessions/Playing/{'Stopped' if over else 'Progress'}", self.headers(), now)
        if over and progress.all_but_over(at, duration):
            seen = f"{self.url}/UserPlayedItems/{id_}?userId={self.server['user']}"
            ask(seen, self.headers(), {}, "POST")


def authorization(token: str | None = None) -> str:
    """Who is asking, in the one header where Jellyfin wants all of it."""
    who = {
        "MediaBrowser Client": "CouchPilot",
        "Device": "Mac",
        "DeviceId": me(),
        "Version": "1.0",
        "Token": token,
    }
    return ", ".join(f'{name}="{quote(value)}"' for name, value in who.items() if value)


def near(wait: float = 1.5) -> list[dict]:
    """Jellyfin servers on this network: they answer a call."""
    found = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.3)
        for to in ("255.255.255.255", "127.0.0.1"):
            try:
                s.sendto(QUESTION, (to, PORT))
            except OSError:
                pass
        end = time.time() + wait
        while time.time() < end:
            try:
                server = json.loads(s.recv(4096))
                found[server["Id"]] = {
                    "id": short_id(server["Id"]),
                    "name": UNSAFE.sub("", server["Name"])[:60],
                    "url": server["Address"],
                }
            except (OSError, ValueError, KeyError):
                continue
    return list(found.values())


# ---------- signing in ----------


def address(typed: str) -> str:
    """What a person types for a server on their own network, as a whole address."""
    typed = typed.strip().rstrip("/")
    u = urlsplit(typed if "://" in typed else "http://" + typed)
    try:
        port = u.port
    except ValueError:
        port = None
    if u.scheme not in ("http", "https") or not u.hostname or u.username:
        raise Refusal("invalid_value", "Invalid server address", "Example: 10.0.0.20:8096")
    port = port or (443 if u.scheme == "https" else 8096)
    return f"{u.scheme}://{u.hostname}:{port}{u.path}"


def begin(typed: str) -> tuple[dict, str]:
    """Quick Connect: what to wait for, and the code to type on a device that is signed in."""
    url = address(typed)
    info = ask(url + "/System/Info/Public")
    if not info.get("Id") or "Version" not in info:
        raise Refusal("not_found", "No Jellyfin server found at that address")
    if ask(url + "/QuickConnect/Enabled") is not True:
        raise Refusal(
            "not_found",
            "Quick Connect is disabled on that server",
            "Enable it in Jellyfin under Dashboard → General, or sign in with a username and password.",
        )
    asked = ask(url + "/QuickConnect/Initiate", {"Authorization": authorization()}, {}, "POST")
    under_way = {"url": url, "secret": asked["Secret"], "name": name_of(info), "server": info["Id"]}
    return under_way, asked["Code"]


def agreed(under_way: dict) -> bool:
    """Has the person said yes yet? If so, the server is saved."""
    url, secret = under_way["url"], under_way["secret"]
    who = {"Authorization": authorization()}
    answer = ask(f"{url}/QuickConnect/Connect?" + urlencode({"secret": secret}), who)
    if not answer.get("Authenticated"):
        return False
    got = ask(url + PEOPLE + "/AuthenticateWithQuickConnect", who, {"Secret": secret})
    keep(url, under_way["name"], under_way["server"], got)
    return True


def with_password(typed: str, name: str, password: str) -> None:
    url = address(typed)
    info = ask(url + "/System/Info/Public")
    who = {"Authorization": authorization()}
    try:
        got = ask(url + PEOPLE + "/AuthenticateByName", who, {"Username": name, "Pw": password})
    except Refusal as r:
        if r.code == "not_confirmed":
            raise Refusal(r.code, "Incorrect username or password") from r
        raise
    keep(url, name_of(info), info["Id"], got)


def name_of(info: dict) -> str:
    return info.get("ServerName") or "Jellyfin"


def keep(url: str, name: str, server: str, got: dict) -> None:
    kept = {
        "id": short_id(server),
        "kind": "jellyfin",
        "name": UNSAFE.sub("", name)[:40],
        "url": url,
        "token": got["AccessToken"],
        "user": got["User"]["Id"],
    }
    save(lambda servers: {**servers, kept["id"]: kept})
