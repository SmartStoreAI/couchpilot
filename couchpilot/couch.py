# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The living room: one TV, everything that works it, and what is going on there.

The page's buttons, Spudnik's tools, the missions and the loops that watch over a film all act on this one object, so
that a rule made here (how loud a slide may get, what needs a yes) holds for all of them. What belongs together has a
part of its own: `playback` finds web video and puts it on, `watcher` notices what happens on its own, `tools` is what
Spudnik can do, and `chat` is the talk with him.
"""

import re
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from . import settings
from .agent.chat import Chat
from .agent.outside import OutsideAgents
from .agent.toolbox import Toolbox
from .backdrop import Backdrop
from .browser.bridge import Bridge
from .browser.search import Finder
from .cast import player
from .cast.player import State
from .catalogue.shelf import Shelf
from .cli import parsing
from .control.adb import adb
from .control.apps import (
    APPS,
    USUAL,
    open_command,
    search_command,
    short_name,
    view_command,
    youtube,
)
from .control.clicker import make_clicker
from .control.keys import KEYS
from .control.picture import Picture
from .control.screen_access import ScreenAccess
from .missions.captions import Captions
from .missions.gallery import Gallery
from .missions.night import Night
from .missions.party import Party
from .missions.playlist import Playlist
from .playback import Playback
from .questions import Question, Questions
from .refusals import Refusal
from .sending.deck import Deck
from .videos import files
from .videos.probe import tool
from .watcher import Watcher
from .words import clock, plain

# What may be in front while a film is on or the TV idles: the player itself, the home screen and the screen saver.
NOBODYS = (
    "com.google.android.apps.mediashell",
    "com.google.android.apps.tv.launcherx",
    "com.google.android.apps.tv.dreamx",
)
APPS_KNOWN = 600  # seconds the list of installed apps is believed
SHOTS_KEPT = 200
SLIDE_ENDS = 40  # as loud as a slide goes; only presses of + go past it
CLIMB = 15  # the most the volume rises in a second


class Couch:
    def __init__(self, link, inspect: Callable[[list[dict]], dict], clicker: Any = None):
        """`link` holds the TV connection; `inspect` says what each of a page's streams is."""
        self.link = link
        self.clicker = clicker or make_clicker(link)
        self.bridge, self.questions = Bridge(), Questions()
        self.finder = Finder(self.bridge)
        self.agents, self.errand = OutsideAgents(), threading.local()
        self.picture = Picture(self.shell, self.fetch)
        self.deck, self.timer = Deck(self), SleepTimer(lambda: self.do(["pause"]))
        self.volume_lock, self.rise, self.rose = threading.Lock(), 10.0, time.monotonic()
        self.installed: tuple[float, list[str]] = (0, [])  # when the TV was asked, and its apps
        self.broke: dict | None = None  # the video that stopped by itself, until it is on again
        self.playback, self.watcher = Playback(self, inspect), Watcher(self)
        self.captions, self.lineup, self.gallery = Captions(self), Playlist(self), Gallery(self)
        self.night, self.party = Night(), Party(self)
        self.shelf, self.backdrop, self.tools = Shelf(), Backdrop(), Toolbox(self)
        self.chat = Chat(self)
        self.access = ScreenAccess(self.host)
        # {host, label}: a site's check that waits for the person, for every phone to show
        self.on_mac: dict | None = None
        (settings.state_dir() / "shots").mkdir(exist_ok=True)

    def host(self) -> str:
        return self.link.get().host

    def shell(self, line: str) -> str:
        return adb("shell", line, host=self.host())

    def fetch(self, path: str) -> bytes:
        return adb("exec-out", "cat", path, host=self.host(), binary=True)

    # --- what is on ---
    def state(self) -> State:
        return player.view(self.link.get())

    def context(self, s: State | None = None) -> str:
        """What is on, as one line for Spudnik."""
        s = s or self.state()
        if s["state"] not in player.WATCHING:
            return "nothing cast; the TV may be showing one of its own apps"
        length = f" of {clock(s['duration'])}" if s["duration"] else ""
        where = f", from {s['page']}" if s["page"] else ", from the Mac" if s["file"] else ""
        return f'{s["state"]} "{plain(s["title"])}", at {clock(s["position"])}{length}{where}'

    def front(self) -> tuple[str | None, str]:
        """The app in front on the TV: (package, short name). Asked of the TV itself; what the remote last heard is
        second best."""
        heard = self.clicker.status()
        try:
            return self.front_by_adb()
        except Refusal:
            if not (heard["connected"] and heard["app"]):
                raise
            return heard["app"], short_name(heard["app"])

    def front_by_adb(self) -> tuple[str | None, str]:
        # Android 9 says mResumedActivity, later ones topResumedActivity; the user is 0 on a TV with one profile.
        said = self.shell("dumpsys activity activities | grep -m1 -E '(top|m)ResumedActivity'")
        m = re.search(r"ResumedActivity.*? u\d+ ([\w.]+)/", said)
        return (m[1], short_name(m[1])) if m else (None, "unknown")

    def elsewhere(self) -> bool:
        """Is someone in one of the TV's own apps? Without the debugging link nobody can say, and the show goes on."""
        try:
            package = self.front()[0]
        except (Refusal, AttributeError):
            return False
        return package is not None and package not in NOBODYS

    def app_on_screen(self) -> tuple[str, str | None]:
        """The app in front, and the title it reports about itself."""
        package, name = self.front()
        if not package:
            return name, None
        reports = r"package=" + re.escape(package) + r"\n(?:.*\n){0,25}?.*description=([^\n]+)"
        try:
            playing = re.findall(reports, self.shell("dumpsys media_session"))
        except Refusal:
            playing = []
        titles = (p.strip(" ,") for p in playing if p.replace("null", "").strip(" ,"))
        return name, next(titles, None)

    def screen(self) -> bytes:
        """A picture of the TV's screen. Protected video is black in it."""
        png = adb("exec-out", "screencap", "-p", host=self.host(), binary=True)
        # Android 14 and later first writes a warning when the TV has more than one display.
        png = png[max(0, png.find(b"\x89PNG")) :]
        to_jpeg = ["-f", "png_pipe", "-i", "-", "-vf", "scale=1280:-2", "-q:v", "4", "-f", "mjpeg"]
        r = subprocess.run(
            [tool("ffmpeg"), "-v", "error", *to_jpeg, "-"],
            input=png,
            capture_output=True,
            timeout=20,
        )
        if not r.stdout:
            raise Refusal("no_picture", "Couldn't capture the TV screen")
        return r.stdout

    def keep_shot(self, jpeg: bytes) -> str:
        name = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}.jpg"
        folder = settings.state_dir() / "shots"
        (folder / name).write_bytes(jpeg)
        for old in sorted(folder.iterdir())[:-SHOTS_KEPT]:
            old.unlink(missing_ok=True)
        return name

    # --- the player ---
    def do(self, args: Any) -> dict:
        """One player command, given as its words and under the command line's own rules. `next` on a web video means
        the next episode's page."""
        if args == ["next"] and self.lineup.on and self.lineup.coming():
            self.lineup.step()
            return {"effect": "updated", "tv": self.state()}
        page = self.state()["page"] if args == ["next"] else None
        if page:
            return self.playback.follow(page)
        if not (isinstance(args, list) and args and all(isinstance(a, str) for a in args)):
            raise Refusal("invalid_value", "args is a list of words")
        cmd, opts, rest = parsing.parse(args)
        if not cmd or not cmd["mutates"] or opts.get("help"):
            raise Refusal("unknown_command", "that command does not run from here")
        arg = parsing.argument(cmd, rest)
        # A phone plays what the library shows, not any path on this Mac.
        if cmd["path"] == "play" and str(arg) not in {v["file"] for v in files.videos()}:
            raise Refusal("not_found", "Video not found in your library")
        return player.change(cmd["path"], opts, arg, self.link.get())

    def loudness(self, level: Any = None, step: Any = None, mute: Any = None) -> None:
        """The one way sound gets louder from a phone. Down is free. Up is 15 a second at most, a slide ends at 40,
        only presses of + go past that, and the neighbours' ceiling stops both."""
        with self.volume_lock:
            tv = self.link.get()
            if isinstance(mute, bool):
                tv.do("mute", mute)
            now, moment = tv.snapshot()["volume"], time.monotonic()
            self.rise = min(10, self.rise + (moment - self.rose) * CLIMB)
            self.rose = moment
            if isinstance(step, (int, float)):
                to = now + max(-10, min(5, round(step)))
            elif isinstance(level, (int, float)):
                to = min(round(level), max(SLIDE_ENDS, now))
            else:
                return
            ceiling = self.night.ceiling()
            to = min(100 if ceiling is None else ceiling, to, now + int(self.rise))
            to = max(0, min(100, to))
            if to > now:
                self.rise -= to - now
            if to != now:
                tv.do("volume", to)

    def press_key(self, key: str) -> None:
        """One key for Spudnik, by the remote or else by the debugging link."""
        if self.clicker.status()["connected"]:
            self.clicker.keys([key])
            time.sleep(0.15)
        else:
            self.shell("input keyevent KEYCODE_" + KEYS[key])

    def reboot(self) -> None:
        adb("reboot", host=self.host())

    # --- the TV's own apps ---
    def apps(self) -> list[str]:
        """Which of the apps this program knows are on the TV. Without the debugging link: the usual ones."""
        asked, known = self.installed
        if time.time() - asked < APPS_KNOWN:
            return known
        try:
            host = self.link.ready().host
            packages = adb("shell", "pm list packages", host=host, timeout=6)
            there = set(re.findall(r"^package:(\S+)", packages, re.M))
            known = [name for name, app in APPS.items() if app.package in there] or USUAL
            self.installed = (time.time(), known)
        except (Refusal, AttributeError):  # it is off, or does not say: ask again in a minute
            known = known or USUAL
            self.installed = (time.time() - APPS_KNOWN + 60, known)
        return known

    def launch(self, app: str, video: str | None = None) -> None:
        """Open an app, or one YouTube video in it, which starts by itself."""
        if app not in APPS:
            raise Refusal("invalid_value", "That app isn't available on your TV")
        address = youtube(video)
        if video and not address:
            raise Refusal("invalid_value", "Invalid YouTube video URL")
        package = APPS[app].package
        if self.clicker.status()["paired"]:
            self.clicker.launch(address or package)
        elif address:
            self.shell(view_command(address, APPS["youtube"].package))
        else:
            self.shell(open_command(package))

    def search_tv(self, words: str, where: str) -> None:
        """Shows what there is on the TV itself: all of it, or YouTube."""
        if not words:
            raise Refusal("missing_argument", "Enter something to search for")
        if where != "youtube":
            self.shell(search_command(words))
            return
        app = APPS["youtube"]
        address = str(app.search).format(quote(words))
        if self.clicker.status()["connected"]:
            self.clicker.launch(address)
        else:
            self.shell(view_command(address, app.package))

    # --- who wants this, and do they still ---
    def guest(self) -> dict | None:
        """The outside agent this thread is working for, or None: Spudnik, or a person."""
        return getattr(self.errand, "agent", None)

    def still_wanted(self) -> None:
        """Stop and New end the tools they interrupted, wherever those have got to."""
        turn = getattr(self.errand, "turn", None)
        if turn is not None and turn != self.chat.turn:
            raise Refusal("stopped", "Canceled before it reached the TV")

    def show(self, **extra: Any) -> None:
        """Puts something under Spudnik's answer. The chat is between the person and him, so not for an outside
        agent."""
        if not self.guest():
            self.still_wanted()
            self.chat.attach(**extra)

    def confirm(self, label: str) -> bool | None:
        """Ask on the phone, and wait for the tap. Reading a page can never stand in for it."""
        guest = self.guest()

        def show(question: Question | None) -> None:
            self.show(confirm=question and {"id": question.id, "label": question.label})

        return self.questions.ask(label, guest["name"] if guest else None, show)

    def must_agree(self, label: str) -> None:
        """Goes on only after a Yes. Whoever asked is told whether it was a No or no answer at all."""
        said = self.confirm(label)
        if said is None:
            problem = "Nobody answered the question on the phone"
            raise Refusal("not_confirmed", problem, "Say so, and offer to ask again.")
        if not said:
            raise Refusal("not_confirmed", "They said no")


class SleepTimer:
    """Pauses the TV after some minutes."""

    def __init__(self, pause: Callable[[], Any]):
        self.pause = pause
        self.timer: threading.Timer | None = None
        self.at: float | None = None

    def set(self, minutes: float) -> None:
        """0 cancels."""
        if self.timer:
            self.timer.cancel()
        self.timer = self.at = None
        if minutes > 0:
            wait = min(minutes, 600) * 60
            self.timer, self.at = threading.Timer(wait, self.ring), time.time() + wait
            self.timer.daemon = True
            self.timer.start()

    def ring(self) -> None:
        self.at = None
        try:
            self.pause()
        except Exception:
            pass  # nothing is playing any more

    def minutes_left(self) -> int | None:
        return max(0, round((self.at - time.time()) / 60)) if self.at else None
