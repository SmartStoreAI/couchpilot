# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What each of Spudnik's tools does. Their descriptions, which are what he reads, are in tools.py.

He reads strangers' web pages, so what he can reach is limited here in code, not by asking him nicely. In particular his
browser opens only the sites its owner has saved, and he never sees a password or a cookie; and what cannot be taken
back waits for a tap on a phone.
"""

import base64
import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar
from urllib.parse import quote, urlsplit

from .. import doctor, journal, store
from ..browser import hands
from ..browser.sites import saved_site, set_note
from ..catalogue import titles
from ..control.apps import APPS, open_command, search_command, view_command, youtube
from ..control.picture import NAMES
from ..libraries import connected
from ..refusals import Refusal
from ..videos import files, subtitles
from ..words import UNSAFE, clock, complain, plain
from . import senses
from .outside import QUIET, may
from .tools import TOOLS

T = TypeVar("T")

Blocks = str | list[str | dict]  # what a tool gives back: text, or text and pictures
LOUD = 40  # the volume needs the very number said by a person to go past this
TASTES_KEPT = 60
# The players, where OK can only play something. Anywhere else a person presses it.
PLAYERS = ("netflix", "disney", "hulu", "max", "tubi", "youtube")
STREAMING = re.compile(
    r"(^|\.)(netflix|youtube|disneyplus|primevideo|amazon|hulu|max|hbomax|tubitv)\.com$"
)
CARD = ("title", "why", "about", "where", "url", "file", "app", "video")
STOP = ("title", "about", "video", "url", "file")  # one stop of a lineup


class Toolbox:
    def __init__(self, couch):
        self.couch = couch
        self.by_name: dict[str, Callable[..., Blocks]] = {
            "status": self.status,
            "look": self.look,
            "listen": self.listen,
            "control": self.control,
            "find": self.find,
            "library": self.library,
            "browse": self.browse,
            "site_note": self.site_note,
            "play": self.play,
            "open_app": self.open_app,
            "press": self.press,
            "picture": self.picture,
            "suggest": self.suggest,
            "lineup": self.lineup,
            "mission": self.mission,
            "propose_site": self.propose_site,
            "history": self.history,
            "remember": self.remember,
            "checkup": lambda: doctor.checkup(couch),
            "repair": lambda what: doctor.repair(couch, what),
            "report": lambda problem: doctor.report(couch, problem),
            "sleep_timer": self.sleep_timer,
        }

    def offered(self, agent: dict | None) -> list[dict]:
        return [t for t in TOOLS if not agent or t["name"] in may(agent)]

    def call(self, name: Any, args: dict, agent: dict | None = None) -> dict:
        """Runs one tool and gives its answer as MCP wants it. A refusal is an answer too, for him to act on."""
        couch = self.couch
        couch.errand.agent = agent
        try:
            self.check(name, args, agent)
            couch.errand.turn = None if agent else couch.chat.turn
            out = self.by_name[name](**args)
            blocks = out if isinstance(out, list) else [out]
            return {"content": [self.block(b, agent) for b in blocks]}
        except Refusal as r:
            why = ". ".join(filter(None, [r.message, r.hint]))
        except Exception as e:
            complain(f"tool {name}", f"{type(e).__name__}: {e}")
            why = f"{name} failed: {type(e).__name__}"
        finally:
            couch.errand.turn = couch.errand.agent = None
        return {"content": [{"type": "text", "text": why}], "isError": True}

    def check(self, name: Any, args: dict, agent: dict | None) -> None:
        spec = next((t for t in self.offered(agent) if t["name"] == name), None)
        if not spec:
            raise Refusal("unknown_command", f"no tool {name}")
        if agent:
            self.couch.agents.slow_down(agent)
            if name not in QUIET:
                said = " ".join(str(v) for v in args.values())
                journal.event("agent", f"{agent['name']}: {name} {said}"[:160])
        only = self.couch.chat.only
        if not agent and only and name not in only:
            problem = "Not in this turn: guests wrote part of it"
            raise Refusal("not_confirmed", problem, "Only look things up and suggest.")
        takes, needs = spec["inputSchema"]["properties"], spec["inputSchema"]["required"]
        stray, missing = set(args) - set(takes), set(needs) - set(args)
        if stray or missing:
            problem = f"unknown: {sorted(stray)}; missing: {sorted(missing)}"
            raise Refusal("invalid_value", problem)

    def block(self, block: str | dict, agent: dict | None) -> dict:
        if isinstance(block, str):
            return {"type": "text", "text": block}
        # One of the AIs sees only pictures it opens itself, so it is told where the picture is.
        as_file = None if agent else getattr(self.couch.chat.mind, "picture", None)
        if as_file and block.get("type") == "image":
            return {"type": "text", "text": as_file(base64.b64decode(block["data"]))}
        return block

    def ask_to_replace(self, what: str) -> None:
        """Another agent does not take the screen from people who are watching, unless they say so."""
        s = self.couch.state() if self.couch.guest() else None
        if not s or s["state"] not in ("playing", "buffering"):
            return
        now = plain(s["title"] or "what is on")
        if not self.couch.confirm(f"Play {plain(what)} instead of {now}?"):
            problem = "The viewer declined that action"
            raise Refusal("not_confirmed", problem, "Suggest it for later instead.")

    # --- seeing and hearing ---
    def status(self) -> str:
        s = self.couch.state()
        muted = ", muted" if self.couch.link.get().muted() else ""
        out = f"{self.couch.context(s)}. Volume {s['volume']}{muted}."
        if s["state"] in ("idle", "other_app"):
            try:
                name, title = self.couch.app_on_screen()
                out += f" App in front: {name}" + (f", playing {title}" if title else "") + "."
            except Refusal:
                pass
        ready = self.couch.playback.prepared(s["page"]) if s["page"] else 0
        return out + (f" The next {ready} episodes are ready." if ready else "")

    def look(self, at: float | None = None, spread: float | None = None) -> Blocks:
        s = self.couch.state()
        src = senses.source(s) if s["position"] is not None else None
        if not src:
            return self.look_at_screen()
        moment = min(at if at is not None else s["position"], (s["duration"] or 1e9) - 1)
        moments = [moment]
        if spread:
            moments = sorted({max(0, moment - spread * i / 3) for i in range(4)})
        out: list[str | dict] = []
        for m in moments:
            out += [f"At {clock(m)}:", senses.image(senses.frame(src, m))]
        said = subtitles.cues(moment, max(90, spread or 0))
        words = (
            "Subtitles just before:\n" + "\n".join(said)
            if said
            else "No subtitle track to read; subtitles may be part of the picture. "
            "`listen` gives the speech."
        )
        return [*out, f"{self.couch.context(s)}.", words]

    def look_at_screen(self) -> Blocks:
        app, title = self.couch.app_on_screen()
        playing = f" It says it is playing: {title}." if title else ""
        about = f"App in front on the TV: {app}.{playing}"
        try:
            shot = senses.image(self.couch.screen())
        except Refusal as r:
            if r.code in ("missing_tool", "tv_unreachable"):
                return about + (
                    " The TV's screen cannot be read, because Screen Access is not set up. Tell the person: "
                    "in CouchPilot, open Settings, Screen Access. Until then go by the app's name and what they see."
                )
            return about + (
                " This app does not allow pictures of its screen, so go by its name and ask the "
                "person what they see."
            )
        return [shot, about + " Protected video shows as black."]

    def listen(self, seconds: float = 60, at: float | None = None) -> str:
        couch = self.couch
        s = couch.state()
        src = senses.source(s) if s["position"] is not None else None
        if not src:
            problem = "Audio listening only works for videos cast from your Mac or Chrome"
            raise Refusal("no_sound", problem)
        turn = couch.errand.turn

        def going(done: int, of: int) -> bool:
            if turn is not None:
                if turn != couch.chat.turn:
                    return False
                couch.chat.attach(doing=f"listen {done} of {of}")
            return True

        until = min(at if at is not None else s["position"], s["duration"] or 1e9)
        long = min(3600, max(5, seconds))
        lines = senses.ear(src, str(s["file"] or s["page"]), until, long, going)
        said = "\n".join(lines) or "No speech in that stretch."
        return "Written down by a machine, so names may be misspelt.\n" + said

    # --- the player ---
    def control(self, action: str, value: Any = None) -> str:
        takes_value = action in ("seek", "volume", "subs")
        if takes_value and not value:
            raise Refusal("missing_argument", f"{action} needs a value")
        if action == "volume" and str(value).isdigit():
            value = self.how_loud(int(value))
        r = self.couch.do([action, *([str(value)] if takes_value else [])])
        return f"{r['effect']}: {self.couch.context(r['tv'])}, volume {r['tv']['volume']}"

    def how_loud(self, wanted: int) -> int:
        """Loud only when they said that very number; and never past the neighbours' ceiling."""
        said = "" if self.couch.guest() else self.couch.chat.last_asked()
        very_number = re.search(rf"(?<!\d){wanted}(?!\d)", said)
        ceiling = self.couch.night.ceiling()
        return min(wanted, 100 if very_number else LOUD, 100 if ceiling is None else ceiling)

    def play(
        self,
        title: str,
        url: str | None = None,
        file: str | None = None,
        at: float | None = None,
        choose: list[str] | None = None,
    ) -> str:
        self.ask_to_replace(title)
        done = self.past_check(
            url, lambda: self.couch.playback.start(title, url, file, at, choose=choose)
        )
        return self.couch.context(done["tv"]) + ". Now on the TV."

    def sleep_timer(self, minutes: float) -> str:
        self.couch.timer.set(minutes)
        return f"The TV will pause in {minutes:g} minutes." if minutes > 0 else "No timer."

    # --- finding something ---
    def find(self, words: str) -> str:
        """Everything of theirs by that name: libraries first, then the files on the Mac."""
        rows = [
            f"{i['title']} ({i['about']}) | {i['from']} | {i['ref']}"
            for i in connected.search(words)
        ]
        rows += [
            f"{v['name']} | a file on the Mac | {v['file']}"
            for v in files.library(words)["items"][:10]
        ]
        if not rows:
            return "Nothing by that name in their libraries or on the Mac."
        how = (
            "Give `play` the last part as `url`, or as `file` for a file on the Mac. "
            "A series starts at their next episode.\n"
        )
        return how + "\n".join(rows)

    def library(self, match: str = "") -> str:
        found = files.library(match)
        rows = [
            v["file"] + (f"  (watched to {clock(v['position'])})" if v["position"] else "")
            for v in found["items"][:40]
        ]
        newest = ", newest 40" if found["total"] > 40 else ""
        return f"{found['total']} files{newest}\n" + "\n".join(rows)

    def browse(self, url: str) -> str:
        self.couch.playback.allowed(url)
        page = self.past_check(url, lambda: self.couch.playback.read(url))
        links = "\n".join(f"- {text} | {to}" for text, to in page.get("links", [])[:120])
        text = f"{page.get('title')}\n{page.get('desc', '')}\n\n{page.get('text', '')[:4000]}"
        # A page cannot close the tag that marks its words as a page's.
        inside = f"{text}\n\nLinks:\n{links}".replace("<", "\u2039")
        address = quote(str(page.get("url")), safe=":/?&=%#")
        return f'<page url="{address}">\n{inside}\n</page>'

    def past_check(self, url: str | None, work: Callable[[], T]) -> T:
        """Does it, and when the site wants to see a person first, asks for them: a window opens on the Mac, and this
        goes on by itself once they have passed the check there."""
        try:
            return work()
        except Refusal as r:
            if r.code != "human_check" or not url or self.couch.guest():
                raise
            self.couch.chat.attach(doing="human")
            if hands.let_person_pass(self.couch.bridge, url):
                self.couch.chat.attach(doing="browse")
                return work()
            hint = (
                "A window with that site is open on their Mac. Ask them to tick the box there and then say done. "
                "Never offer to tick it."
            )
            raise Refusal(r.code, r.message, hint) from r

    def history(self) -> str:
        rows = [
            f"{h['when'][:16].replace('T', ' ')}  {h['title']}  {h['from']}"
            for h in store.read("history.json", [])[-40:]
        ]
        return "\n".join(reversed(rows)) or "Nothing yet."

    # --- what he keeps ---
    def site_note(self, site: str, note: str) -> str:
        saved = self.couch.playback.allowed("https://" + site)
        set_note(saved["host"], UNSAFE.sub(" ", note)[:300])
        return "kept"

    def remember(self, note: str) -> str:
        kept = UNSAFE.sub(" ", note)[:200]
        store.update("taste.json", [], lambda tastes: [*tastes, kept][-TASTES_KEPT:])
        return "kept"

    def propose_site(self, url: str) -> str:
        if saved_site(url):
            return "It is saved already."
        host = urlsplit(url if "://" in url else "https://" + url).hostname
        self.couch.show(site=host)
        return "The person now sees an Add button."

    # --- the TV's own apps ---
    def open_app(self, app: str, query: str | None = None, url: str | None = None) -> Blocks:
        couch = self.couch
        self.ask_to_replace(query or app)
        if app == "settings":
            couch.clicker.keys(["settings"])
            time.sleep(3)
            return self.look()
        by_remote = app != "search" and couch.clicker.status()["connected"]
        if not by_remote:
            couch.host()  # refuses here when there is no TV, before anything is worked out
        if app == "search":
            target, command = None, search_command(query or "")
        else:
            package, search = APPS[app]
            if url and not is_streaming(url):
                raise Refusal("invalid_value", "That link doesn't match any app on your TV")
            target = url or (search.format(quote(query)) if search and query else None)
            command = open_command(package)
            if target:
                command = view_command(target, package)
            target = target or package
        if url and app == "youtube" and youtube(url):
            couch.still_wanted()
        if by_remote:
            couch.clicker.launch(target)
        else:
            said = couch.shell(command)
            if "Error" in said:
                problem = "Your TV couldn't open that"
                raise Refusal("app_failed", problem, said.strip().splitlines()[-1][:160])
        time.sleep(4)
        try:
            return "opened" if couch.state()["file"] else self.look()
        except Refusal:
            return "Sent to the TV. Its screen cannot be seen from here, so ask the person whether it is on."

    def press(self, keys: list[str]) -> str:
        couch = self.couch
        for key in keys:  # one at a time: the keys before an OK can change what it lands on
            if key == "ok":
                time.sleep(0.6)
                app = couch.front()[1]
                # Shops, settings and anything unknown: a person presses OK there, not a page the agent has read.
                if app not in PLAYERS and not couch.confirm(f"Press OK on the TV, in {app}?"):
                    raise Refusal("not_confirmed", "The viewer declined pressing OK")
            couch.still_wanted()
            couch.press_key(key)
        time.sleep(1.2)
        return "pressed; look to see the result"

    def picture(
        self,
        mode: str | None = None,
        brightness: float | None = None,
        smoothing: str | None = None,
        warmth: str | None = None,
        undo: bool = False,
    ) -> str:
        picture = self.couch.picture
        wanted = {
            "mode": mode,
            "brightness": brightness,
            "smoothing": smoothing,
            "warmth": warmth,
        }
        if undo:
            self.couch.still_wanted()
            picture.undo()
            return "Put back. The picture is now " + json.dumps(picture.now())
        if all(value is None for value in wanted.values()):
            return json.dumps(picture.now())
        plan = picture.plan(wanted)
        picture.ready()
        hdr = picture.kind()
        # One yes covers this list and nothing else: what is done afterwards is `plan`, and no key is pressed on the TV.
        changes = ", ".join(f"{NAMES[what]}: {value}" for what, value in plan.items())
        if not self.couch.confirm("Change the TV's picture? " + changes.capitalize()):
            raise Refusal("not_confirmed", "The viewer declined the picture change")
        self.couch.still_wanted()
        done = "Done. " if picture.apply(plan, hdr) else "It was already set that way. "
        return f"{done}The picture is now {json.dumps(picture.now())} `undo` puts it back."

    # --- things on the phone ---
    def suggest(self, items: list[dict]) -> str:
        cards = [card(item) for item in items[:6]]
        with ThreadPoolExecutor(6) as pool:
            found = pool.map(lambda c: titles.poster(c["title"], c.get("about", "")), cards)
            for one, poster in zip(cards, found, strict=True):
                if poster:
                    one["poster"] = poster
        self.couch.show(cards=cards)
        self.couch.party.dealt(cards)
        return "The cards are on the phone. Do not repeat them in words."

    def lineup(self, name: str, items: list[dict]) -> str:
        self.ask_to_replace(name)
        good: list[dict] = []
        bad: list[dict] = []
        for item in items:
            stop = clean(item, STOP)
            stop["video"] = youtube(stop.get("video"))
            (good if can_play(stop) else bad).append(stop)
        if len(good) < 2:
            raise Refusal(
                "invalid_value",
                "At least two playable items are required",
                "Each item needs a YouTube URL, a saved website page, or a library path.",
            )
        self.couch.still_wanted()
        self.couch.lineup.set(name, good)
        left_out = f" Left out: {', '.join(b['title'] for b in bad)}." if bad else ""
        return f"Playing. {len(good)} in the lineup.{left_out}"

    def mission(
        self,
        name: str,
        on: bool,
        language: str | None = None,
        ceiling: int | None = None,
        start: int | None = None,
        end: int | None = None,
    ) -> str:
        couch = self.couch
        couch.still_wanted()
        if name == "night":
            hours = {"from": start, "to": end}
            if couch.night.loosened_by(on, ceiling, hours) and not couch.confirm(
                "Loosen Neighbor Mode?"
            ):
                raise Refusal("not_confirmed", "The viewer declined that action")
            couch.night.set(on=on, ceiling=ceiling, **hours)
            return json.dumps(couch.night.view())
        if name == "party":
            couch.party.begin() if on else couch.party.end()
        elif name == "captions":
            couch.captions.start(language) if on else couch.captions.stop()
        else:
            couch.gallery.start() if on else couch.gallery.stop()
        return "on; it shows under Missions on the phone" if on else "off"


def is_streaming(url: str) -> bool:
    u = urlsplit(url)
    return u.scheme == "https" and bool(STREAMING.search(u.hostname or ""))


def clean(item: dict, kept: tuple[str, ...]) -> dict[str, Any]:
    return {k: UNSAFE.sub("", str(item[k]))[:300] for k in kept if item.get(k)}


def card(item: dict) -> dict[str, Any]:
    """A suggestion as the page draws it, without any address he may not give. `ready`: a tap plays it."""
    out = clean(item, CARD)
    if out.get("url") and not saved_site(out["url"]):
        out.pop("url")
    if out.get("app") != "youtube" or not youtube(out.get("video")):
        out.pop("video", None)
    page = out.get("url") and item.get("ready") is True
    out["ready"] = bool(out.get("file") or out.get("video") or page)
    return out


def can_play(stop: dict) -> bool:
    if stop["video"] or (stop.get("url") and saved_site(stop["url"])):
        return True
    return bool(stop.get("file")) and stop["file"] in {v["file"] for v in files.videos()}
