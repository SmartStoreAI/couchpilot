# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The player's commands: play, pause, seek and the rest, the same for the shell, the phone and Spudnik.

`change` runs one command in three steps that do not know of each other: check it against what the TV is doing, work out
a Plan (what it will be like, and what would undo it), and carry that out. So a dry run is the first two.
"""

import fcntl
import os
import shlex
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import urlsplit

from .. import journal, settings, store
from ..refusals import Refusal
from ..videos import files, probe, progress, subtitles, tracks
from ..videos.episodes import next_episode
from ..words import UNSAFE, clock, note
from . import devices, streams
from .tv import PLAYER, TV, Source, Stream

WATCHING = ("playing", "paused", "buffering")
NEEDS_VIDEO = ("pause", "resume", "seek", "next", "subs")
CONFIRMED = 10  # seconds the TV gets to do as it was told
TURN = 10  # and another command to finish


class State(TypedDict):
    """What a caller sees: the TV's state, with the Mac's file or the web page in place of the private address."""

    state: str
    title: str | None
    file: str | None
    page: str | None
    position: int | None
    duration: int | None
    volume: int
    subs: bool
    tracks: list[str]  # the languages its subtitles come in
    track: str | None  # the one that is shown
    app: str | None
    rev: str


def current() -> dict:
    """What was started from here last: {url, file, page, title, subs, subs_text, tracks, track}, and `stopped` once it
    was."""
    return store.read("current.json", {})


def view(tv: TV) -> State:
    s = tv.snapshot()
    ours = current()
    if not s["url"] or s["url"] != ours.get("url"):
        ours = {}
    return {
        "state": s["state"],
        "title": UNSAFE.sub("", s["title"]) if s["title"] else None,
        "file": ours.get("file"),
        "page": ours.get("page"),
        "position": s["position"],
        "duration": s["duration"],
        "volume": s["volume"],
        "subs": bool(ours.get("subs")),
        "tracks": [t["label"] for t in ours.get("tracks") or []],
        "track": shown_of(ours),
        "app": s["app"],
        "rev": s["rev"],
    }


def shown_of(ours: dict) -> str | None:
    at = ours.get("track")
    return ours["tracks"][at]["label"] if at is not None and ours.get("tracks") else None


def which_track(said: str, ours: dict) -> int | None:
    """on, off or a language, as the track's place."""
    if said == "off":
        return None
    if said == "on":
        return ours["track"] if ours.get("track") is not None else ours.get("last_track", 0)
    labels = [t["label"].lower() for t in ours["tracks"]]
    want = (tracks.CODES.get(said.lower()) or said).lower()
    for fits in (lambda label: label == said.lower(), lambda label: label.startswith(want)):
        if (at := next((n for n, label in enumerate(labels) if fits(label)), None)) is not None:
            return at
    there = ", ".join(t["label"] for t in ours["tracks"])
    problem = f"no subtitles in {UNSAFE.sub('', said)[:40]}"
    raise Refusal("invalid_value", problem, f"There is: {there}.", ["tv subs on", "tv subs off"])


class Turn:
    """One command at a time changes the TV, whichever process it comes from."""

    def __enter__(self) -> None:
        self.lock = open(settings.state_dir() / "lock", "a")
        deadline = time.time() + TURN
        while True:
            try:
                return fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                if time.time() > deadline:
                    problem = "another tv command is still changing the TV"
                    raise Refusal("locked", problem, "Wait a moment.", ["tv status"]) from e
                time.sleep(0.1)

    def __exit__(self, *_) -> None:
        self.lock.close()  # the system also frees it if this process dies


# ---------- what to play ----------


def prepare(what: Path | str, opts: dict, stream: Stream | None = None) -> Source:
    """Everything `play` can check before it touches the TV: the source the keeper will serve."""
    stream = stream or {}
    left = progress.positions()
    if isinstance(what, Path):
        files.must_exist(what)
        info = probe.probe(what)
        for warning in info["warnings"]:
            note(warning)
        src: Source = {"file": str(what), "title": what.stem, "duration": info["duration"]}
        place = str(what)
    else:
        headers, place = stream.get("headers", {}), stream.get("page") or what
        src = {
            "file": None,
            "url": what,
            "headers": headers,
            "page": place,
            "title": stream.get("title") or urlsplit(what).hostname,
            **(stream.get("found") or streams.inspect_stream(what, headers)),
        }
        src["duration"] = src["duration"] or stream.get("duration")
    src["at"] = opts.get("at", left.get(place, {}).get("position", 0))
    if src["duration"] and src["at"] >= src["duration"]:
        raise Refusal(
            "invalid_value",
            f"--at is past the end; the video is {clock(src['duration'])} long",
            next=[f"tv play {shlex.quote(str(what))} --at 0"],
        )
    video = what if isinstance(what, Path) else None
    src["subs"] = stream.get("words") or subtitles.find_subs(opts.get("subs", "auto"), video)
    if src["subs"]:
        src["tracks"] = [{"label": "Subtitles", "lang": None, "file": src["subs"]}]
    elif video or opts.get("subs") == "off":
        src["tracks"] = []
    else:  # what the page had, or else the stream's own
        kept = [t for t in stream.get("tracks") or [] if Path(t["file"]).is_file()]
        src["tracks"] = kept or tracks.ready(src.get("captions") or [], src["headers"])
        src["subs"] = src["tracks"][0]["file"] if src["tracks"] else None
    src["once"] = bool(opts.get("once"))
    return src


# ---------- what a command would do ----------


@dataclass
class Plan:
    after: Any  # the State it leads to
    action: (
        str  # what to tell the TV; `next` becomes play, and playing a paused video becomes resume
    )
    value: Any = None
    undo: str | None = None
    same: bool = False  # the TV is like that already


def replay(before: State) -> str | None:
    """The command that puts back what is on now."""
    if not before["file"]:
        return None
    return f"tv play {shlex.quote(before['file'])} --at {before['position'] or 0}"


def plan(name: str, opts: dict, arg: Any, before: State, src: Source | None) -> Plan:
    after: Any = dict(before)
    match name:
        case "play" | "next":
            assert src
            return plan_play(name, opts, before, src)
        case "pause":
            after["state"] = "paused"
            return Plan(after, name, undo="tv resume", same=before["state"] == "paused")
        case "resume":
            after["state"] = "playing"
            return Plan(after, name, undo="tv pause", same=before["state"] != "paused")
        case "volume":
            after["volume"] = arg
            back = f"tv volume {before['volume']}"
            return Plan(after, name, arg, back, same=before["volume"] == arg)
        case "subs":
            ours = current()
            at, was = which_track(arg, ours), shown_of(ours)
            after["track"] = shown_of({**ours, "track": at})
            back = f"tv subs {shlex.quote(was) if was else 'off'}"
            return Plan(after, name, at, back, same=at == ours.get("track"))
        case "seek":
            return plan_seek(arg, before)
        case _:
            return plan_stop(before)


def plan_play(name: str, opts: dict, before: State, src: Source) -> Plan:
    already = before["file"] and before["file"] == src["file"]
    if name == "play" and already and "at" not in opts and "subs" not in opts:
        if before["state"] == "paused":
            return Plan({**before, "state": "playing"}, "resume", undo="tv pause")
        return Plan(before, "play", same=True)
    after = {
        **before,
        "state": "playing",
        "title": src["title"],
        "file": src["file"],
        "page": src.get("page"),
        "position": src["at"],
        "duration": src["duration"],
        "app": PLAYER,
    }
    return Plan(after, "play", undo=replay(before) or "tv stop")


def plan_seek(arg: tuple[str, int], before: State) -> Plan:
    sign, n = arg
    here, length = before["position"] or 0, before["duration"]
    to = {"": n, "+": here + n, "-": max(0, here - n)}[sign]
    if length and to >= length:
        problem = f"{clock(to)} is past the end; the video is {clock(length)} long"
        raise Refusal("invalid_value", problem, next=["tv status"])
    back = f"tv seek {before['position']}"
    return Plan({**before, "position": to}, "seek", to, back, same=to == before["position"])


def plan_stop(before: State) -> Plan:
    if before["state"] == "idle":
        return Plan(before, "stop", undo=replay(before), same=True)
    nothing = dict.fromkeys(("title", "file", "page", "position", "duration", "app"))
    after = {**before, **nothing, "state": "idle", "rev": "idle"}
    return Plan(after, "stop", undo=replay(before))


# ---------- doing it ----------


def change(
    name: str,
    opts: dict,
    arg: Any = None,
    shared_tv: TV | None = None,
    stream: Stream | None = None,
) -> dict:
    """Run one changing command and return its result. The remote service passes the TV it keeps open."""
    src = None
    if name == "play":  # before the lock, since it can take a while and touches nothing
        src = (stream or {}).get("prepared") or prepare(arg, opts, stream)
    with Turn():
        tv = shared_tv or devices.connect()
        before = view(tv)
        check(name, opts, before)
        if name == "next":
            src = prepare(following(before), {})
        todo = plan(name, opts, arg, before, src)
        if name == "stop" and not opts.get("dry-run"):
            keep_place(before)
        if not todo.same and not opts.get("dry-run"):
            if todo.action == "play":
                start(tv, src or {}, (stream or {}).get("keeper"))
            else:
                carry_out(tv, name, todo)
            todo.after = view(tv)
        if not shared_tv:
            tv.close()
    result = {"effect": "unchanged" if todo.same else "updated", "tv": todo.after}
    if opts.get("dry-run"):
        result["dry_run"] = True
    elif todo.undo and not todo.same:
        result["undo"] = todo.undo
    if todo.action == "play" and not todo.same and src and src["at"] and "at" not in opts:
        result["continued"] = True
    return result


def check(name: str, opts: dict, before: State) -> None:
    """Is the TV in a state this command can act on?"""
    if "if-rev" in opts and opts["if-rev"] != before["rev"]:
        raise Refusal(
            "stale_revision",
            f"the TV is at rev {before['rev']}, not {opts['if-rev']}",
            "Something else was started or stopped since you looked.",
            ["tv status"],
        )
    if name in NEEDS_VIDEO and before["state"] not in WATCHING:
        other = "Another app is on the TV; tv can stop it but not control it."
        raise Refusal(
            "nothing_playing",
            f"no video is playing on the TV, so `tv {name}` has nothing to act on",
            other if before["state"] == "other_app" else None,
            ["tv list", "tv status"],
        )
    if name == "subs" and not current().get("subs"):
        again = "tv status"
        if before["file"]:
            file = shlex.quote(before["file"])
            again = f"tv play {file} --at {before['position']} --subs embedded"
        problem = "This video was started without subtitles"
        raise Refusal("no_subtitles", problem, next=[again])


def following(before: State) -> Path:
    follow = next_episode(Path(before["file"])) if before["file"] else None
    if not follow:
        raise Refusal("not_found", "No next episode found in this folder", next=["tv list"])
    return follow


def keep_place(before: State) -> None:
    place = before["file"] or before["page"]
    if place and before["position"] is not None:
        progress.remember(place, before["position"], before["duration"])


def start(tv: TV, src: Source, keeper: Any = None) -> None:
    url = tv.load(src, keeper) if keeper else tv.load(src)
    text = None
    if src["subs"]:  # as text, so what was said can be looked up
        kept = settings.state_dir() / "current.vtt"
        kept.write_bytes(subtitles.to_vtt(src["subs"], src["file"]))
        text = str(kept)
    journal.event("start", f"{src['title']} at {clock(src['at'])}")
    store.write(
        "current.json",
        {
            "url": url,
            "file": src["file"],
            "page": src.get("page"),
            "title": src["title"],
            "subs": src["subs"],
            "subs_text": text,
            "tracks": src["tracks"],
            "track": 0 if src["tracks"] else None,
        },
    )


def carry_out(tv: TV, name: str, todo: Plan) -> None:
    """Tell the TV, and wait until it is so."""
    if name == "subs":
        return show_track(tv, todo.value)
    if name == "stop":  # so that nobody takes this for a fault
        journal.event("player", "stopped by request")
        if current():
            store.write("current.json", {**current(), "stopped": True})
    try:
        tv.do(todo.action, todo.value)
        deadline = time.time() + CONFIRMED
        while not settled(view(tv), todo):
            if time.time() > deadline:
                raise TimeoutError
            time.sleep(0.2)
            tv.refresh()
    except Exception as e:
        if os.environ.get("TV_DEBUG"):
            traceback.print_exc()
        raise Refusal(
            "unknown_outcome",
            f"the TV did not confirm the {name}",
            "It may have happened anyway.",
            ["tv status"],
            changed="unknown",
        ) from e


def show_track(tv: TV, at: int | None) -> None:
    """The TV does not say which it shows, so that is kept here."""
    tv.do("subs", at)
    ours = current()
    last = ours.get("track") if ours.get("track") is not None else ours.get("last_track", 0)
    ours |= {"track": at, "last_track": last if at is None else at}
    if at is not None and len(ours["tracks"]) > 1:
        ours["subs_text"] = ours["tracks"][at]["file"]
        if lang := ours["tracks"][at]["lang"]:
            store.write("words.json", {"lang": lang})  # from now on this one first
    store.write("current.json", ours)


def settled(now: State, todo: Plan) -> bool:
    if todo.action == "volume":
        return now["volume"] == todo.value
    there = todo.action != "seek" or abs((now["position"] or 0) - todo.value) < 6
    return now["state"] == todo.after["state"] and there
