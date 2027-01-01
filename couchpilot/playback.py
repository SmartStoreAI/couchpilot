# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Web video: finding the player's stream on a page or in a library, putting it on, and going on to the next episode.

A stream found once is kept (only in memory, since a login can be in its headers), and the next episodes are looked up
while this one plays. So by the time they are wanted nothing needs Chrome, or an unlocked Mac.
"""

import re
import shutil
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

from . import doctor, journal, store
from .browser import hands
from .browser.showing import Showing, folder
from .browser.sites import next_page, saved_site, sites
from .cast import player
from .cast.tv import Source, Stream
from .libraries import connected
from .libraries.common import is_ref
from .refusals import Refusal
from .videos import tracks
from .videos.episodes import next_episode
from .words import UNSAFE, complain

T = TypeVar("T")

GOOD_FOR = 6 * 3600  # seconds a found stream is tried again without asking the page
STREAMS_KEPT = 40
REST = 60  # episodes that "the rest of this show" adds at most
AHEAD = 3  # episodes looked up before they are wanted
SIGNING_IN = 240  # seconds a person gets for it
WARM = 100  # seconds before its start that the next one's keeper may be started
EXPIRED = ("site_unreachable", "own_player", "not_a_video", "tv_rejected")
SHOWABLE = (
    "own_player",
    "no_stream",
    "signed_out",
)  # what may still play in Chrome, for the TV to see
NUMBER = re.compile(r"(\d+)\D*$")  # the last one in an address
EPISODE = re.compile(r"(?:tập|episode|ep\.?)\s*0*(\d+)", re.I)  # in a page's title
LINKED = re.compile(
    r"(?:(?:tập|episode|ep\.?)\s*)?0*(\d+)", re.I
)  # all there is to an episode's link


def always() -> bool:
    return True


class Playback:
    def __init__(self, couch, inspect: Callable[[list[dict]], dict]):
        self.couch, self.inspect = couch, inspect
        self.streams: dict[
            str, tuple[Stream, float]
        ] = {}  # by page: what was found there, and when
        self.linked: set[str] = set()  # next pages that the site itself has been seen to link to
        self.warm: dict[str, dict | None] = {}  # by page: a keeper that has fetched the opening
        self.browsing = threading.Lock()  # one page at a time in Chrome
        self.own_player: dict[
            str | None, float
        ] = {}  # hosts that give it to nobody else, and when they last did so
        self.showing: Showing | None = None  # what plays in Chrome for the TV
        self.coming: Showing | None = None  # and what is to take its place
        self.shown: list[Showing] = []  # these, the next one, and what was on just before
        self.following: dict[str, str] = {}  # by page: the next one, which is being made ready
        shutil.rmtree(folder(), ignore_errors=True)  # what a restart left

    def allowed(self, url: str) -> dict:
        site = saved_site(url)
        if not site:
            saved = ", ".join(s["host"] for s in sites()) or "none"
            hint = f"Saved: {saved}. propose_site asks them to add it; then go on."
            raise Refusal("not_saved", "That site isn't in your saved websites", hint)
        return site

    def read(self, url: str, find: str | None = None) -> dict:
        page = hands.read(self.couch.bridge, url, find)
        self.allowed(page["url"])  # it may have moved on while it was being read
        return page

    def past_check(self, url: str, work: Callable[[], T]) -> T:
        """Does it, and when the site wants to see a person first, asks for them: a window opens on the Mac, every phone
        says so, and this goes on by itself once they have passed the check there."""
        try:
            return work()
        except Refusal as r:
            if r.code == "signed_out" and not self.couch.guest():
                return self.past_sign_in(url, work)
            if r.code != "human_check" or self.couch.guest():
                raise
            host = urlsplit(url).hostname
            locked = "Unlock your Mac, then tick" if doctor.mac_locked() else "On your Mac: tick"
            self.couch.on_mac = {
                "host": host,
                "label": f"{locked} the box in the window for {host}",
            }
            self.couch.chat.attach(doing="human")
            try:
                passed = hands.let_person_pass(self.couch.bridge, url)
            finally:
                self.couch.on_mac = None
            if passed:
                self.couch.chat.attach(doing="browse")
                return work()
            if passed is None:
                hint = "The window is still open on the Mac. Tick the box there, then try again."
            else:
                hint = "The window was closed before the site was satisfied. Try again to open it."
            raise Refusal(r.code, r.message, hint) from r

    def past_sign_in(self, url: str, work: Callable[[], T]) -> T:
        """The same for a site that wants a sign-in: after a Yes its window opens on the Mac, and once the person has
        closed it this goes on."""
        site = self.allowed(url)
        self.couch.must_agree(f"Sign in to {site['host']}? It opens on your Mac.")
        if self.couch.bridge.wait_for_person(site["host"], SIGNING_IN, url=site["url"]) is None:
            hint = "The window is still open on the Mac. Sign in there, then ask again."
            raise Refusal("signed_out", f"{site['host']} waits for your sign-in", hint)
        return work()

    # --- putting something on ---
    def start(
        self,
        title: str | None = None,
        url: str | None = None,
        file: str | None = None,
        at: float | None = None,
        if_rev: str | None = None,
        choose: Iterable[str] | None = None,
        wanted: Callable[[], bool] = always,
    ) -> dict:
        """A file, a page on a saved site, or something in a library. Without `at` it goes on where it was left.
        `wanted` is asked once more just before it goes on, since finding a stream can take a while."""
        if file:
            place = ["--at", str(int(at))] if at is not None else []
            return self.couch.do(["play", *place, "--", file])
        if not url:
            raise Refusal("missing_argument", "play needs a url or a file")
        self.allowed(url)
        if at is None and is_ref(url):
            stream = self.find_stream(url)
            # The library knows where they are, on whatever they watched last.
            return self.put_on(stream, title, stream.get("at") or None, if_rev, wanted)
        kept = None if choose else self.streams.get(url)
        if kept and time.time() - kept[1] < GOOD_FOR:
            try:
                return self.put_on(kept[0], title, at, if_rev, wanted)
            except Refusal as r:
                if r.code not in EXPIRED:
                    raise
                self.streams.pop(url, None)
                why = f"a kept address no longer works ({r.message}); asking the page again"
                journal.event("stream", why)
        try:
            if if_rev == "idle":  # nobody asked for this, so nobody is sent to the Mac for it
                stream = self.find_stream(url, choose)
            else:
                stream = self.past_check(url, lambda: self.find_stream(url, choose))
            return self.put_on(stream, title, at, if_rev, wanted)
        except Refusal as r:
            locked = " (the Mac is locked)" if doctor.mac_locked() else ""
            what = title or url.split("?")[0]
            journal.event("start", f"{what} did not start: {r.message}{locked}")
            raise

    def play_seen(self, url: str, title: str | None, at: float | None) -> dict:
        """A page that the person has playing in Chrome in front of them, where no address of the video is to be had."""
        self.allowed(url)
        return self.put_on(self.show(url), title, at)

    def find_stream(
        self, url: str, choose: Iterable[str] | None = None, quiet: bool = False
    ) -> Stream:
        """The video of a page, found by opening it in a browser; kept, so that it can be put on again without one."""
        if is_ref(url):
            stream = connected.stream(url)
            self.streams[stream["page"]] = (stream, time.time())
            return stream
        if self.keeps_to_itself(url) and not quiet:
            return self.show(url, choose or ())
        try:
            with self.browsing:
                page = hands.play(
                    self.couch.bridge, url, choose or (), self.couch.still_wanted, quiet
                )
            at = page.get("url") or url
            self.allowed(at)
            best = self.best(page.get("streams") or [])
        except Refusal as r:
            there = r.code == "own_player" or self.couch.bridge.chrome.answers(45)
            if quiet or r.code not in SHOWABLE or not there:
                raise
            try:
                return self.show(url, choose or ())
            except Refusal as why:
                raise (why if r.code == "own_player" else r) from why
        words = tracks.ready(page.get("words") or [])
        stream = {**best, "title": page.get("title"), "page": at, "tracks": words}
        self.keep_stream(url, stream)
        return stream

    def keeps_to_itself(self, page: str | None) -> bool:
        """Is this on a site that gave its video to nobody but its own player lately?"""
        since = self.own_player.get(urlsplit(page).hostname) if page else None
        return since is not None and time.time() - since < GOOD_FOR

    def show(self, url: str, choose: Iterable[str] = ()) -> Stream:
        """The page's own player, in the person's Chrome, with what it shows on its way to the TV. What is on stays on
        until this has taken its place."""
        self.coming = self.showing_of(url, choose)
        return self.coming.stream

    def showing_of(self, url: str, choose: Iterable[str] = ()) -> Showing:
        """One that is still here from a little while ago, or was made ready. Who starts what is on already wants it
        afresh."""

        def page_on() -> str | None:
            return self.couch.state()["page"]

        def wanted() -> bool:
            page = page_on()
            return page is not None and url in (page, self.following.get(page))

        with self.browsing:
            self.shown = [s for s in self.shown if not s.over]
            try:
                again = self.showing if page_on() == url else None
            except Refusal:
                again = None
            for s in self.shown:
                if s.url == url and s.choose == list(choose) and s is not again:
                    s.asked = time.time()
                    return s
            showing = Showing(self.couch.bridge, url, wanted, choose)
            showing.stream = showing.open()
            self.shown.append(showing)
            spare = [s for s in self.shown[:-1] if s not in (self.showing, self.coming)]
            for s in spare[:-2]:  # each may hold a gigabyte or two
                s.over = True
        return showing

    def best(self, streams: list[dict]) -> Stream:
        """The film among a page's streams: not an advert, a preview or one quality of it."""
        if not streams:
            hint = "You may need to pick a server or episode first, or the video is protected."
            raise Refusal("no_stream", "No video started on that page", hint)
        found = self.inspect(streams)["items"]
        looked = [{**s, **what} for s, what in zip(streams, found, strict=False)]
        parts = {part for s in looked for part in s.get("parts") or []}
        good = [s for s in looked if not s.get("error") and s["url"] not in parts]
        good = [s for s in good if s["kind"] == "hls"] or good
        if not good:
            own = next((s for s in looked if s.get("refused")), None)
            first = own or looked[0]
            problem = first.get("error") or "That page's video cannot be played"
            raise Refusal("own_player" if own else "no_stream", problem, first.get("hint"))
        return max(good, key=lambda s: (s.get("duration") or 0, s.get("height") or 0))

    def keep_stream(self, url: str, stream: Stream) -> None:
        self.streams[url] = self.streams[stream["page"]] = (stream, time.time())
        for old in list(self.streams)[:-STREAMS_KEPT]:
            self.streams.pop(old, None)

    def put_on(self, stream: Stream, *args: Any, **more: Any) -> dict:
        coming, self.coming = self.coming, None
        try:
            done = self.load(stream, *args, **more)
        except BaseException:
            if coming and self.showing and coming is not self.showing:
                coming.over |= coming.url == self.showing.url
            raise
        if coming:
            if self.showing and coming is not self.showing:
                self.showing.over |= coming.url == self.showing.url
            self.showing = coming
            self.own_player[urlsplit(coming.url).hostname] = time.time()
        return done

    def load(
        self,
        stream: Stream,
        title: str | None,
        at: float | None,
        if_rev: str | None = None,
        wanted: Callable[[], bool] = always,
    ) -> dict:
        self.couch.still_wanted()
        if not wanted():
            raise Refusal("stopped", "Canceled before it reached the TV")
        if if_rev and self.couch.elsewhere():
            raise Refusal("nothing_playing", "Something else is playing on the TV now")
        title = UNSAFE.sub("", title or stream["title"] or "")[:200]
        known = ("headers", "page", "duration", "words", "tracks", "found")
        going_on = {"title": title, **{k: stream[k] for k in known if k in stream}}
        warm = self.warm.pop(stream["page"], None)
        if warm and warm["keeper"][0].poll() is None and at == 0:
            going_on["prepared"] = {**warm["src"], "title": title}
            going_on["keeper"] = warm["keeper"]
        opts: dict[str, Any] = {} if at is None else {"at": int(at)}
        if if_rev:
            opts["if-rev"] = if_rev
        done = player.change("play", opts, stream["url"], self.couch.link.get(), going_on)
        self.couch.broke = None
        return done

    # --- the episodes to come ---
    def follow(self, page: str, on_its_own: bool = False) -> dict:
        """Puts on the episode after this one. `on_its_own`: nobody asked, so only when nobody has started anything
        else; then what comes back is empty."""
        title = self.couch.state()["title"] or store.read("current.json", {}).get("title") or ""
        if on_its_own and self.couch.elsewhere():
            return {}
        after = self.neighbour(page)
        if_rev = "idle" if on_its_own else None
        if is_ref(after):
            return self.start(None, after, at=0, if_rev=if_rev)
        named = counted_up(title, page, after) if after == next_page(page) else None
        return self.start(named, after, at=0, if_rev=if_rev)

    def neighbour(self, page: str) -> str:
        """The next episode's page, once the site itself has been seen to link to it."""
        after = next_page(page)
        if self.keeps_to_itself(page):
            after = self.next_linked(page) or after
        if not after or not saved_site(after):
            hint = "Next Episode works on saved websites with numbered episode URLs."
            raise Refusal("not_found", "No next episode found", hint)
        if is_ref(after):
            self.linked.add(after)
        if after not in self.linked:
            # A number in an address can as well be the film's own; the page must link to it as its neighbour.
            find = urlsplit(after)._replace(query="", fragment="").geturl().rstrip("/")
            show = page.split("?")[0].rstrip("/").rsplit("/", 1)[0] + "/"
            with self.browsing:  # the episode's page, or else the show's page just above it
                pages = [p for p in (page, show) if saved_site(p)]
                if not any(self.read(p, find).get("linked") for p in pages):
                    raise Refusal("not_found", "No next episode found on this page")
            self.linked.add(after)
        return after

    def next_linked(self, page: str) -> str | None:
        """The next episode by the page's own list, for sites whose addresses do not count up."""
        episodes, now, _ = self.episodes(page)
        after = episodes.get(now + 1) if now is not None else None
        if after:
            self.linked.add(after)
        return after

    def episodes(self, page: str) -> tuple[dict[int, str], int | None, str]:
        """The show's episodes as the page lists them, by number; the number of this one; and the page's title."""
        with self.browsing:
            seen = self.read(page)
        folder_ = page.split("?")[0].rsplit("/", 1)[0] + "/"
        numbered = {
            int(m[1]): url
            for name, url in reversed(seen["links"])
            if url.startswith(folder_) and (m := LINKED.fullmatch(name.strip()))
        }
        now = next((n for n, url in numbered.items() if url == page), None)
        if now is None and (m := EPISODE.search(seen["title"] or "")):
            now = int(m[1])
        return numbered, now, seen["title"] or ""

    def rest_of_show(self) -> list[dict]:
        """The episodes after the one that is on, for the playlist."""
        s = self.couch.state()
        title, page = s["title"] or "", s["page"]
        found: list[dict] = []
        if s["file"]:
            after = next_episode(Path(s["file"]))
            while after and len(found) < REST:
                found.append({"file": str(after), "title": after.stem})
                after = next_episode(after)
        elif page and is_ref(page):
            before, ref = title, next_page(page)
            while ref and len(found) < REST:
                before = counted(before) or before
                found.append({"url": ref, "title": before})
                ref = next_page(ref)
        elif page and saved_site(page):
            episodes, now, _ = self.episodes(page)
            later = [n for n in sorted(episodes) if now is not None and n > now][:REST]
            found = [{"url": episodes[n], "title": numbered_title(title, now, n)} for n in later]
        if not found:
            hint = "Play an episode first. Its page has to list the others."
            raise Refusal("not_found", "No more episodes found", hint)
        return found

    def prepared(self, page: str | None) -> int:
        """How many of the next episodes can start without Chrome."""
        count, after = 0, page and next_page(page)
        while after and after in self.linked and after in self.streams and count < 20:
            count, after = count + 1, next_page(after)
        return count

    def prepare(self, page: str, want: int = AHEAD) -> bool:
        """Find the next episode's video early, while Chrome is there to do it: later the Mac may be locked. False when
        enough are ready."""
        if self.keeps_to_itself(page):
            after = self.following[page] = self.neighbour(page)
            self.showing_of(after).get_ahead()
            journal.event("next", f"getting {after.rstrip('/').rsplit('/', 1)[-1]} ready in Chrome")
            return False
        ready = self.prepared(page)
        if ready >= want:
            return False
        for _ in range(ready):
            page = next_page(page) or page
        after = self.neighbour(page)
        if after not in self.streams:
            self.find_stream(after, quiet=True)
        journal.event("next", f"prepared {after.rstrip('/').rsplit('/', 1)[-1]}")
        return True

    def warm_next(self, page: str) -> None:
        """A minute before the end, the next episode's own server starts and fetches its opening: then only the TV has
        to change over."""
        after = next_page(page)
        if after not in self.linked or after not in self.streams or after in self.warm:
            return
        self.warm[after] = None  # once is enough
        stream = self.streams[after][0]
        try:
            src: Source = {**player.prepare(stream["url"], {"at": 0}, stream), "early": WARM}
            self.warm = {after: {"src": src, "keeper": self.couch.link.get().keeper(src)}}
        except (Refusal, OSError, ValueError, AttributeError) as e:
            why = getattr(e, "message", type(e).__name__)
            journal.event("next", f"could not warm up the next episode: {why}")

    def look_ahead(self) -> None:
        """For as long as the service runs: prepares what comes after whatever is on."""
        rest: dict[str, float] = {}  # a page, and until when to leave it alone
        while True:
            time.sleep(15)
            try:
                page = self.page_to_prepare()
                if not page or time.time() < rest.get(page, 0):
                    continue
                rest = {page: time.time() + 600}
                while self.prepare(page):
                    pass
                rest = {page: time.time() + 3600}
            except Refusal as r:
                if r.code in ("tv_unreachable", "no_tv_chosen"):
                    continue  # it is off
                if r.code == "not_found":  # that was the last one
                    rest = dict.fromkeys(rest, time.time() + 6 * 3600)
                    continue
                journal.event("next", f"could not prepare an episode: {r.message}")
            except Exception as e:
                complain("ahead", f"{type(e).__name__}: {e}")

    def page_to_prepare(self) -> str | None:
        """What is on, if this is a good moment: it has begun, he is not using Chrome himself, and Chrome is there."""
        s = self.couch.state()
        page = s["page"]
        if s["state"] != "playing" or not page or not saved_site(page):
            return None
        if (s["position"] or 0) < 45 or self.couch.chat.busy:
            return None
        if self.keeps_to_itself(page):  # one at a time: first the rest of what is on
            on = self.showing
            here = on and on.url == page and not on.over and on.missing() is None
            return page if here and self.couch.bridge.chrome.answers(45) else None
        return page if is_ref(page) or self.couch.bridge.answers(45) else None


def numbered_title(title: str, now: int | None, n: int) -> str:
    """The title of another episode: the same with its number changed, or with the number after it."""
    named, count = re.subn(rf"(?<!\d)0*{now}(?!\d)", str(n), title, count=1)
    return named if count else f"{title} – Episode {n}"


def counted(title: str) -> str | None:
    """The title one episode on, where its last number is the episode's."""
    m = NUMBER.search(title)
    return title[: m.start(1)] + str(int(m[1]) + 1) + title[m.end(1) :] if m else None


def counted_up(title: str, page: str, after: str) -> str | None:
    """Keeps the show's name and counts its episode up, where the title carries the number."""
    old, new = NUMBER.search(urlsplit(page).path), NUMBER.search(urlsplit(after).path)
    if not old or not new:
        return title or None
    return re.sub(rf"(?<!\d)0*{int(old[1])}(?!\d)", str(int(new[1])), title, count=1) or None
