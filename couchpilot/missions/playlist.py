# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The playlist: what plays, and what comes after it. Files, pages, library titles and YouTube, in one row.

There is always exactly one, and it stays where it is through a restart. While it is `on` it goes on by itself. When
someone puts on something else, theirs plays and the playlist waits. Copies of it can be kept under a name.
"""

import json
import random
import re
import secrets
import threading
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from .. import store
from ..browser.sites import add_site, saved_site
from ..cast.player import WATCHING, State
from ..catalogue import covers, titles, web
from ..control.apps import youtube
from ..libraries.common import is_ref
from ..refusals import Refusal
from ..videos import files, progress
from ..words import UNSAFE

FILE, SAVED = "playlist.json", "playlists.json"
CHOSEN = 40  # seconds before its end at which YouTube does not go on by itself
UNDOS = 12
SETTLING = 12  # seconds in which what the TV says may still be about the one before
EARLY = 180  # seconds before its turn that the next one's video is looked up
MOST, LISTS = 200, 50
FIELDS = ("title", "about", "video", "url", "file", "art")
NOT_ITS_FAULT = ("tv_unreachable", "no_tv_chosen", "stopped", "busy", "locked", "unknown_outcome")
EPISODE = re.compile(r"\b(?:tập|episode|ep\.?)\s*\d+\b|\bS\d+\s?E\d+\b|^[\s–:|-]+|[\s–:|-]+$", re.I)
LIST = "https://www.youtube.com/playlist?list="
ABOUT = "https://www.youtube.com/oembed?format=json&url="


class Playlist:
    def __init__(self, couch):
        self.couch, self.lock = couch, threading.RLock()
        kept = store.read(FILE, {})
        self.name: str = kept.get("name", "")
        self.items: list[dict] = kept.get("items", [])
        self.at: str | None = kept.get("at")  # the one that is on, or was last
        self.on: bool = kept.get("on", False)
        self.again: bool = kept.get("again", False)
        self.where: str | None = kept.get("where")  # what the TV says it plays, when it is that one
        self.undos: dict[str, dict] = {}  # by its name: a change, and what was there before
        self.run = 0  # counts the jumps, so that an earlier one still under way sees it is over
        self.rev = int(
            time.time()
        )  # changes with the playlist, so a phone knows when to ask for it
        self.began = 0.0
        self.opening: int | None = None  # the jump that is still under way
        self.left: float | None = None  # seconds a YouTube video had to go when last seen
        self.seen: str | None = None  # the title YouTube gave
        self.fetched: set[str] = set()

    # --- what is in it ---
    def place(self, id_: str | None = None) -> int:
        wanted = id_ or self.at
        return next((n for n, i in enumerate(self.items) if i["id"] == wanted), -1)

    def coming(self) -> dict | None:
        after = self.items[self.place() + 1 :]
        return after[0] if after else self.items[0] if self.again and self.items else None

    def keep(self) -> None:
        self.rev += 1
        held = ("name", "items", "at", "on", "again", "where")
        store.write(FILE, {k: getattr(self, k) for k in held})

    def undoable(self, was: list[dict], name: str, at: str | None) -> str:
        """Notes what a change has taken out and put in. Undo turns round that change, and nobody's after it."""
        old, now = {i["id"] for i in was}, {i["id"] for i in self.items}
        token = new_id()
        self.undos[token] = {"was": was, "name": name, "at": at, "out": old - now, "in": now - old}
        for oldest in list(self.undos)[:-UNDOS]:
            self.undos.pop(oldest)
        return token

    def undo(self, token: str) -> None:
        with self.lock:
            change = self.undos.pop(token, None)
            if not change:
                raise Refusal("nothing", "That can't be undone any more")
            on = self.at if self.is_playing() else None
            now = {i["id"]: i for i in self.items}
            known = {i["id"] for i in change["was"]}
            back = [
                now.get(i["id"], i)
                for i in change["was"]
                if i["id"] in now or i["id"] in change["out"]
            ]
            since = [
                i
                for i in self.items
                if i["id"] not in known and (i["id"] not in change["in"] or i["id"] == on)
            ]
            self.items, self.name = back + since, change["name"]
            if self.place() < 0:
                self.at = change["at"]
            if self.place() < 0:
                self.at = None
            self.keep()

    # --- changing it ---
    def add(self, items: list[dict], soon: bool = False) -> int:
        """Puts these at the end, or right after what is on (`soon`). What is on already becomes the first of them, so
        that they follow it."""
        good = [fit(i) for i in items]
        if not good:
            raise Refusal("nothing", "There is nothing to add")
        with self.lock:
            if len(self.items) + len(good) >= MOST:
                raise Refusal("invalid_value", f"A playlist holds up to {MOST} videos")
            if not self.on:
                self.take_in_what_is_on()
            place = self.place() + 1 if soon else len(self.items)
            self.items[place:place] = good
            self.keep()
        threading.Thread(target=self.find_covers, args=(good,), daemon=True).start()
        return len(good)

    def take_in_what_is_on(self) -> None:
        try:
            s = self.couch.state()
        except Refusal:
            return  # the TV is off
        where = s.get("page") or s.get("file")
        if s["state"] not in WATCHING or not where or not (s.get("file") or saved_site(where)):
            return
        now = next((i for i in self.items if where in (i.get("url"), i.get("file"))), None)
        if not now:
            kind = "file" if s.get("file") else "url"
            now = {"id": new_id(), "title": s["title"] or "Video", kind: where}
            self.items.insert(self.place() + 1, now)
        self.at, self.on, self.where, self.began = now["id"], True, where, time.time()

    def drop(self, id_: str) -> str:
        with self.lock:
            n = self.find(id_)
            if id_ == self.at and self.is_playing():
                raise Refusal("invalid_value", "That one is playing. Skip it instead.")
            was, at = list(self.items), self.at
            self.items.pop(n)
            if id_ == self.at:
                self.call_off()
                self.at = self.items[n - 1]["id"] if n else None
            token = self.undoable(was, self.name, at)
            self.keep()
            return token

    def call_off(self) -> None:
        """The one that is being opened is not wanted any more."""
        self.run += 1
        self.opening, self.on = None, False

    def move(self, id_: str, after: str | None) -> None:
        """Puts it behind another one, or first. By name, since other phones may be moving things too."""
        with self.lock:
            place = self.find(after) if after else -1
            item = self.items.pop(self.find(id_))
            self.items.insert(self.place(after) + 1 if after and place >= 0 else 0, item)
            self.keep()

    def shuffle(self) -> str:
        """Mixes what is still to come."""
        with self.lock:
            was, n = list(self.items), self.place() + 1
            rest = self.items[n:]
            random.shuffle(rest)
            self.items = self.items[:n] + rest
            token = self.undoable(was, self.name, self.at)
            self.keep()
            return token

    def repeat(self, on: bool) -> None:
        self.again = on
        self.keep()

    def clear(self) -> str:
        """All but the one that is on."""
        with self.lock:
            was, name, at = list(self.items), self.name, self.at
            stays = self.at if self.is_playing() else None
            self.items = [i for i in self.items if i["id"] == stays]
            self.name = ""
            if not self.items:
                self.call_off()
                self.at = None
            token = self.undoable(was, name, at)
            self.keep()
            return token

    def is_playing(self) -> bool:
        """Is one of these on the TV at this moment? It can also have been stopped, and then nothing is."""
        try:
            return self.on and self.place() >= 0 and self.couch.state()["state"] in WATCHING
        except Refusal:
            return False

    def find(self, id_: str) -> int:
        n = self.place(id_)
        if n < 0:
            raise Refusal("not_found", "That video isn't in the playlist any more")
        return n

    def find_covers(self, items: list[dict]) -> None:
        found = False
        for i in items:
            if i.get("art"):
                continue
            art = cover(i)
            if art:
                i["art"], found = art, True
        if found:
            self.keep()

    # --- playing it ---
    def set(self, name: str, items: list[dict]) -> str:
        """A new playlist in the place of this one, from its beginning."""
        fresh = [fit(i) for i in items[:MOST]]
        with self.lock:
            was, before, at = self.items, self.name, self.at
            self.name, self.items, self.at = UNSAFE.sub("", name)[:60], fresh, None
            token = self.undoable(was, before, at)
        threading.Thread(target=self.find_covers, args=(fresh,), daemon=True).start()
        self.go(fresh[0]["id"], onward=True)
        return token

    def resume(self) -> None:
        """Goes on where it was: with the one it was at, or from the top."""
        if not self.items:
            raise Refusal("nothing", "The playlist is empty")
        self.go(self.items[max(0, self.place())]["id"], onward=True)

    def step(self, by: int = 1) -> None:
        after = self.coming() if by > 0 else self.items[max(0, self.place() - 1)]
        if not after:
            raise Refusal("nothing", "That was the last one in the playlist")
        self.go(after["id"], onward=by > 0)

    def go(self, id_: str, onward: bool = False) -> None:
        """Puts this one on. `onward`: and if it will not play, the first one after it that does."""
        with self.lock:
            n = self.find(id_)
            self.run += 1
            mine = self.opening = self.run
            was = (self.at, self.on, self.where)
        try:
            while True:
                with self.lock:
                    if mine != self.run:
                        return
                    item = self.items[n]
                    self.at, self.on, self.began = item["id"], True, time.time()
                    self.seen = self.left = None
                    item.pop("trouble", None)
                    self.keep()
                try:
                    where = self.open(item, mine)
                    with self.lock:
                        if mine == self.run:
                            self.where, self.began = where, time.time()
                            self.keep()
                    return
                except Refusal as r:
                    with self.lock:
                        if mine != self.run:
                            return
                        if r.code not in NOT_ITS_FAULT:
                            item["trouble"] = r.message
                        n = self.place(item["id"]) + 1  # others may have moved it meanwhile
                        if not onward or r.code in NOT_ITS_FAULT or n >= len(self.items):
                            self.at, self.on, self.where = (self.at, False, None) if onward else was
                            self.keep()
                            raise
        finally:
            with self.lock:
                if self.opening == mine:
                    self.opening = None

    def open(self, item: dict, mine: int) -> str:
        if item.get("video"):
            self.couch.launch("youtube", item["video"])
            return "youtube"
        title = None if item.get("series") else item["title"]
        done = self.couch.playback.start(
            title, item.get("url"), item.get("file"), wanted=lambda: mine == self.run
        )
        tv = (done or {}).get("tv") or {}
        return tv.get("page") or tv.get("file") or item.get("url") or item["file"]

    def pause(self) -> None:
        """What is on plays on, and nothing follows it."""
        self.run += 1
        self.on = False
        self.keep()

    def tick(self, s: State, finished: bool) -> bool:
        """Called every two seconds. True when it has seen to what comes next, even if that is nothing."""
        if not self.on or self.opening is not None or time.time() - self.began < SETTLING:
            return False
        n = self.place()
        if n < 0:
            self.pause()
            return False
        item = self.items[n]
        if s["state"] in WATCHING:
            if not self.is_ours(item, s):
                self.pause()  # someone put on something else, here or on the TV itself
                return False
            self.note_length(item, s)
            self.fetch_next(s)
        if not (self.youtube_is_over(s) if item.get("video") else finished):
            return False
        asleep = self.couch.timer.at
        after = self.coming()
        if not after or (asleep is not None and time.time() >= asleep):
            self.pause()
            return True
        try:
            self.go(after["id"], onward=True)
        except Refusal:
            pass  # each says in the playlist what was wrong with it
        return True

    def is_ours(self, item: dict, s: State) -> bool:
        if item.get("video"):
            return s.get("app") == "YouTube"
        where = s.get("file") or s.get("page")
        return bool(where) and where in (self.where, item.get("url"), item.get("file"))

    def note_length(self, item: dict, s: State) -> None:
        if s["duration"] and item.get("length") != s["duration"] and not item.get("video"):
            item["length"] = s["duration"]
            self.keep()

    def fetch_next(self, s: State) -> None:
        """Looks up the next one's video while this one still plays, so that it starts at once."""
        after = self.coming()
        left = (s["duration"] or 0) - (s["position"] or 0)
        url = after and after.get("url")
        if not url or not s["duration"] or left > EARLY or is_ref(url) or url in self.fetched:
            return
        playback = self.couch.playback
        if playback.keeps_to_itself(url) or url in playback.streams:
            return
        self.fetched.add(url)

        def fetch() -> None:
            try:
                playback.find_stream(url, quiet=True)
            except Refusal:
                pass  # it is asked again when its turn has come

        threading.Thread(target=fetch, daemon=True).start()

    def youtube_is_over(self, s: State) -> bool:
        """YouTube never says it is done, but it moves on to a video of its own choosing, or stops at the end. Another
        title long before the end is a video somebody chose: then the playlist waits."""
        at, length = s["position"], s["duration"]
        if s["state"] == "playing" and s["title"] and self.seen is None:
            self.seen = s["title"]
        if self.seen and s["title"] and s["title"] != self.seen:
            if self.left is not None and self.left > CHOSEN:
                self.pause()
                return False
            return True
        self.left = length - at if length and length > 20 and at is not None else None
        return self.left is not None and self.left <= 3

    # --- the ones that are kept ---
    def save(self, name: str) -> None:
        name = UNSAFE.sub("", name).strip()[:60]
        if not name:
            raise Refusal("missing_argument", "Give it a name")
        if not self.items:
            raise Refusal("nothing", "The playlist is empty")
        items = [{k: v for k, v in i.items() if k != "trouble"} for i in self.items]

        def change(every: list[dict]) -> list[dict]:
            others = [p for p in every if p["name"].lower() != name.lower()]
            if len(others) >= LISTS:
                raise Refusal("invalid_value", f"You can keep up to {LISTS} playlists")
            return [{"id": new_id(), "name": name, "items": items}, *others]

        store.update(SAVED, [], change)
        self.name = name
        self.keep()

    def load(self, id_: str) -> str:
        kept = next((p for p in store.read(SAVED, []) if p["id"] == id_), None)
        if not kept:
            raise Refusal("not_found", "That playlist is gone")
        return self.set(kept["name"], kept["items"])

    def forget(self, id_: str) -> None:
        store.update(SAVED, [], lambda every: [p for p in every if p["id"] != id_])
        self.rev += 1

    # --- for the phones ---
    def brief(self) -> dict:
        """What every phone hears once a second."""
        after = self.coming()
        return {
            "on": self.on,
            "at": self.place(),
            "count": len(self.items),
            "name": self.name,
            "next": after and after["title"],
            "rev": self.rev,
        }

    def view(self) -> dict:
        left = progress.positions()

        def shown(i: dict) -> dict:
            there = left.get(i.get("file") or i.get("url") or "", {})
            told = ("id", "title", "about", "art", "length", "trouble")
            return {
                **{k: i[k] for k in told if i.get(k)},
                "from": origin(i),
                "position": there.get("position"),
                "length": i.get("length") or there.get("duration"),
            }

        kept = [
            {
                "id": p["id"],
                "name": p["name"],
                "count": len(p["items"]),
                "art": list(dict.fromkeys(i["art"] for i in p["items"] if i.get("art")))[:4],
            }
            for p in store.read(SAVED, [])
        ]
        items = [shown(i) for i in self.items]
        return {
            **self.brief(),
            "again": self.again,
            "items": items,
            "saved": kept,
        }

    def in_words(self) -> str:
        """For Spudnik."""
        if not self.items:
            return ""
        n, after = self.place(), self.coming()
        how = f"at {n + 1} of {len(self.items)}" if self.on else f"waiting, {len(self.items)} in it"
        return f" Playlist: {how}" + (f', next "{after["title"]}".' if after else ".")


def new_id() -> str:
    return secrets.token_hex(4)


def fit(item: dict) -> dict[str, Any]:
    """An entry of the playlist, from what a phone, Chrome or Spudnik says. Refuses what could not be played."""
    out: dict[str, Any] = {
        k: UNSAFE.sub("", str(item[k]))[: 2000 if k == "url" else 300]
        for k in FIELDS
        if item.get(k)
    }
    if not re.fullmatch(r"[0-9a-f]{16}", out.get("art", "")):
        out.pop("art", None)
    out["video"] = youtube(out.get("video")) or youtube_in(out.get("video"))
    if not out["video"]:
        out.pop("video")
    if not can_play(out):
        hint = "Each needs a YouTube video, a page on one of your websites, or a file on the Mac."
        raise Refusal("invalid_value", f"Can't add {out.get('title') or 'that'}", hint)
    if item.get("series") is True:
        out["series"] = True
    if isinstance(item.get("length"), (int, float)):
        out["length"] = int(item["length"])
    out["title"] = out.get("title") or origin(out)
    return {"id": new_id(), **out}


def youtube_in(address: str | None) -> str | None:
    """The one video of a YouTube address as it stands in a browser, with whatever else is in it."""
    u = urlsplit(address or "")
    host = (u.hostname or "").removeprefix("www.").removeprefix("m.").removeprefix("music.")
    if host not in ("youtube.com", "youtu.be"):
        return None
    one = parse_qs(u.query).get("v", [""])[0] or u.path.rstrip("/").rsplit("/", 1)[-1]
    return youtube(f"https://www.youtube.com/watch?v={one}")


def can_play(item: dict) -> bool:
    if item.get("video") or (item.get("url") and saved_site(item["url"])):
        return True
    return bool(item.get("file")) and item["file"] in {v["file"] for v in files.videos()}


def origin(item: dict) -> str:
    if item.get("video"):
        return "YouTube"
    if item.get("file"):
        return "Your Mac"
    url = item.get("url", "")
    if is_ref(url):
        return url.split(":")[0].capitalize()
    return (urlsplit(url).hostname or "").removeprefix("www.")


def cover(item: dict) -> str | None:
    if item.get("video"):
        id_ = item["video"].rsplit("=", 1)[-1]
        name = covers.name_for(f"https://i.ytimg.com/vi/{id_}/mqdefault.jpg")
        return name if covers.art(name) else None
    if item.get("file"):
        return None
    work = item["title"]
    if work == origin(item) or "://" in work:
        return None  # not a name, and an address is nobody's business
    for _ in range(2):
        work = EPISODE.sub(" ", work).strip()
    try:
        return titles.poster(work, item.get("about", "")) if work else None
    except (Refusal, OSError, ValueError, KeyError, TypeError):
        return None


# ---------- from a link ----------


def from_link(couch, link: str) -> list[dict]:
    """What a pasted address holds: a YouTube video or a whole playlist of them, or a page. Its site is added when it
    is new, since it was the person who pasted it."""
    link = link.strip()
    u = urlsplit(link)
    host = (u.hostname or "").removeprefix("www.").removeprefix("m.").removeprefix("music.")
    if host in ("youtube.com", "youtu.be"):
        many = parse_qs(u.query).get("list", [""])[0]
        if re.fullmatch(r"(PL|UU|OL|FL)[\w-]{10,80}", many):
            return from_youtube_playlist(many)
        video = youtube_in(link)
        if not video:
            raise Refusal("invalid_value", "That YouTube link isn't a video or a playlist")
        return [{"video": video, "title": youtube_title(video)}]
    if u.scheme not in ("http", "https") or not host:
        raise Refusal("invalid_value", "That isn't a link")
    if not saved_site(link):
        add_site(link)
    try:
        title = couch.playback.read(link).get("title")
    except Refusal:
        title = None  # it may want a sign-in, which is asked for when it plays
    return [{"url": link, "title": title or origin({"url": link})}]


def youtube_title(video: str) -> str:
    try:
        return str(web.answer(ABOUT + quote(video, safe="")).get("title") or "YouTube video")
    except (OSError, ValueError, AttributeError):
        return "YouTube video"


def from_youtube_playlist(id_: str) -> list[dict]:
    """A public playlist, as its own page lists it: the first hundred."""
    hint = "It may be private. Set it to Public or Unlisted on YouTube, then paste it again."
    try:
        with web.visit(LIST + id_) as r:
            page = r.read(8_000_000).decode("utf-8", "replace")
        data = re.search(r"ytInitialData\s*=\s*(\{.*?\});</script>", page, re.S)
        found = [v for row in rows_in(json.loads(data[1])) if (v := from_row(row))] if data else []
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Refusal("not_found", "Couldn't open that YouTube playlist", hint) from e
    if not found:
        raise Refusal("not_found", "Couldn't open that YouTube playlist", hint)
    return found


def rows_in(data: Any) -> Iterator[dict]:
    for value in (
        data.values() if isinstance(data, dict) else data if isinstance(data, list) else ()
    ):
        if isinstance(value, dict) and value.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
            yield value
        else:
            yield from rows_in(value)


def from_row(row: dict) -> dict | None:
    video = youtube(f"https://www.youtube.com/watch?v={row.get('contentId')}")
    if not video:
        return None
    title = row["metadata"]["lockupMetadataViewModel"]["title"]["content"]
    length = re.search(r'"text": "((?:\d+:)?\d{1,2}:\d\d)"', json.dumps(row["contentImage"]))
    seconds = 0
    for part in length[1].split(":") if length else ():
        seconds = seconds * 60 + int(part)
    return {"video": video, "title": title, **({"length": seconds} if seconds else {})}
