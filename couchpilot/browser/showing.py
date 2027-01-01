# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""For sites that give their video to nobody but their own player: that player plays it, and the TV gets what it shows.

The page is open in the person's Chrome, in a tab of ours. Its picture and sound are taken as they play and cut into
pieces of two seconds, which the TV reads as an ordinary video, with a length and places to skip to. When it asks for a
piece that is not there yet, the page's player is moved to that moment. The site's lock is left alone, and a
copy-protected video gives no picture. It plays
faster there than on the TV, so the rest of an episode is soon at hand. Nothing is kept once the TV is done with it.
"""

import base64
import math
import re
import secrets
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .. import journal, settings
from ..cast.tv import Stream
from ..refusals import Refusal
from ..videos import tracks
from ..videos.probe import tool
from ..words import clock, complain
from .bridge import Bridge
from .hands import Tab, click_player, press_button

PIECE = 2  # seconds
RATE = 1.5  # how much faster than life the page plays: what it gains is the reserve for when it stumbles
PACES = ((24000, 1001), (24, 1), (25, 1), (30000, 1001), (30, 1), (50, 1), (60000, 1001), (60, 1))
EARLY = 41  # milliseconds by which Chrome hands over the sound before its picture
CUSHION = 4  # pieces at hand before the first is given out
REACH = 6  # a piece this near is waited for; for one further on, the player is moved
AHEAD, REST = (
    900,
    60,
)  # pieces taken before the TV has come to them; then the page's player waits for so many
BEHIND = 900  # pieces kept once the TV has had them, for skipping back
SHORT = 0.5  # seconds left off the end: a player that comes to it may open the next page
HOLD = 18  # seconds a request waits before it is told to ask again
LOADING = 25  # seconds a page gets to show its video
AGAIN = 8  # and this long when it had been playing there, before the page is opened afresh
SHARP = 6  # seconds more, for it to know how sharp that is
LEFT = 60  # seconds the TV shows something else before the tab is closed
OFF = 3600  # the same, while the TV cannot be asked
KEPT = 1800  # seconds the pieces stay when the TV has left, so that going back is instant
LOST = 60  # seconds the page may fail, and be opened again, before this gives up
FUTILE = 5  # and this often its player may stop with nothing to show for it
A_WHILE = 60  # an unused tab is spoken to this often, or the extension takes it for a forgotten one
OLDEST = (3, 3)  # the extension that leaves a tab open for as long as it is used


def folder() -> Path:
    return settings.state_dir() / "showing"


class Showing:
    """One page's player. `wanted` says whether the TV still has this page on; it raises when the TV cannot be asked."""

    def __init__(
        self, bridge: Bridge, url: str, wanted: Callable[[], bool], choose: Iterable[str] = ()
    ):
        self.bridge, self.url, self.wanted = bridge, url, wanted
        self.choose = list(choose)  # buttons to press first, such as a server
        self.changed = threading.Condition()
        self.ready: dict[int, Path] = {}  # by place in the video
        self.empty: set[int] = set()  # asked for, but the film was over by then
        self.start = self.head = 0  # what is being taken: its first piece, and the one it is at
        self.move: int | None = None  # where the player has been asked to go
        self.jumped = (
            True  # by the TV, which then has nothing at hand; else it is only taken up again
        )
        self.taking: subprocess.Popen | None = None
        self.runs, self.over, self.ended = 0, False, False
        self.asked, self.at_tv = time.time(), 0  # when the TV last wanted a piece, and which
        self.full = False  # the reserve: the page's player rests until some of it is used
        self.futile = 0  # times the player stopped without having given a piece
        self.asleep = False  # the TV has left: the tab is closed, the pieces are still here
        self.sound = False  # the pieces so far have some
        self.silent: int | None = None  # the piece that came without, and was taken again for it
        self.pieces = folder() / secrets.token_hex(6)
        self.stream: Stream = {}  # what open() gave

    # --- the page ---
    def open(self) -> Stream:
        film = self.open_tab()
        self.length, self.sharp = film["d"] - SHORT, film["h"]
        self.count = max(1, math.ceil(self.length / PIECE))
        journal.event("stream", f"playing in Chrome for the TV, {self.sharp or '?'}p")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), door(self))
        self.server.daemon_threads = True
        self.path = f"/{secrets.token_urlsafe(16)}/"
        for work in (self.server.serve_forever, self.work):
            threading.Thread(target=work, daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}{self.path}film.m3u8"
        found = {
            "kind": "hls",
            "type": "application/x-mpegURL",
            "duration": int(self.length),
            "height": self.sharp or None,
            "live": False,
            "fmp4": False,
            "tape": True,
        }
        about = {"title": film["title"], "page": self.url, "found": found}
        about["tracks"] = tracks.ready(
            self.tab.words()
        )  # what its player draws over the film is not in the film
        return {"url": self.address, "headers": {}, **about}

    def open_tab(self) -> dict:
        self.tab = Tab(self.bridge, self.url, chrome=True).__enter__()
        try:
            film = self.find_film()
        except BaseException:
            self.close_tab()
            raise
        self.frame = film["frame"]
        return film

    def find_film(self) -> dict:
        try:
            self.tab.no_check()
        except Refusal as r:
            if not settings.stand_in():
                subprocess.run(["/usr/bin/open", "-a", "Google Chrome", self.url], check=False)
            hint = "The page is open in Chrome on your Mac. Pass the check there, then ask again."
            raise Refusal("not_confirmed", r.message, hint) from r
        self.tab.awake()
        for name in self.choose:
            press_button(self.tab, name)
        return self.wait_for_film(LOADING)

    def wait_for_film(self, seconds: float) -> dict:
        begun, tries = time.time(), 0
        while time.time() - begun < seconds:
            films = self.films()
            if films and (any(f["h"] for f in films) or time.time() - begun > SHARP):
                if tuple(map(int, films[0]["extension"].split("."))) < OLDEST:
                    hint = "Press the CouchPilot TV button in Chrome on your Mac once: it updates itself."
                    raise Refusal("browser_away", "Chrome still runs an older extension", hint)
                title = (self.tab.first("read", "") or {}).get("title")
                return {**max(films, key=lambda f: (f["d"], f["size"])), "title": title}
            frames = self.tab.run("press", everywhere=True)
            tries += 1
            if tries % 2 == 0:  # some players want a real click
                click_player(self.tab, [f for f in frames if f])
            time.sleep(1)
        hint = "Open the page in Chrome on your Mac and see whether it plays there."
        raise Refusal("no_stream", "The page's player didn't start in Chrome", hint)

    def films(self) -> list[dict]:
        return self.tab.run("film", everywhere=True)

    def still_there(self) -> bool:
        """Is our film still in the tab? A person may have closed it, and a page can go on to another by itself."""
        try:
            return any(
                f["frame"] == self.frame and abs(f["d"] - SHORT - self.length) < PIECE
                for f in self.films()
            )
        except Refusal:
            return False

    def find_again(self) -> None:
        """Some pages put a new player in the place of the old one now and then. If not, the page is opened afresh."""
        try:
            film = self.wait_for_film(AGAIN)
            if abs(film["d"] - SHORT - self.length) < PIECE:
                self.frame = film["frame"]
                return
        except Refusal:
            pass
        self.close_tab()
        self.open_tab()

    def close_tab(self) -> None:
        try:
            self.tab.do("close", timeout=8)
        except Refusal:
            pass  # it is gone already

    # --- taking what it shows ---
    def work(self) -> None:
        spoken = looked = on = time.time()
        failing: float | None = None
        while not self.over:
            with self.changed:
                move, self.move = self.move, None
            try:
                if move is not None:
                    self.begin(move)
                elif self.taking:
                    self.take()
                elif time.time() - spoken > A_WHILE and not self.asleep:
                    self.still_there()
                if move is not None or self.taking or time.time() - spoken > A_WHILE:
                    spoken = time.time()
                failing = None
            except Refusal as r:
                if failing is None:
                    failing = time.time()
                with self.changed:
                    if self.move is None and (move is not None or self.taking):
                        # Once more; and when the tab itself is gone, in a new one (begin).
                        self.move, self.jumped = (move if move is not None else self.head), False
                if self.futile > FUTILE or time.time() - failing > LOST:
                    journal.event("stream", f"lost the page in Chrome: {r.message}")
                    self.over = True
            except Exception as e:
                complain("showing", f"{type(e).__name__}: {e}")
                self.over = True
            self.forget_old()
            if time.time() - looked > 5:
                looked = time.time()
                try:
                    if self.wanted() or looked - self.asked < LEFT:
                        on = looked
                    away = looked - on
                except Refusal:
                    away = looked - on - OFF
                self.over |= away > KEPT
                if away > LEFT:
                    self.sleep()
                elif self.asleep and looked - self.asked < LEFT:
                    self.get_ahead()
            time.sleep(0.3)
        self.close()

    def missing(self) -> int | None:
        """The first piece from where the TV is that has yet to be taken. None: the rest of the film is here."""
        with self.changed:
            here = self.ready.keys() | self.empty
            return next((n for n in range(self.at_tv, self.count) if n not in here), None)

    def get_ahead(self) -> None:
        """Takes what is still missing before the TV asks for it."""
        first = self.missing()
        with self.changed:
            if first is not None and self.move is None and not self.taking:
                self.move, self.jumped = first, False

    def sleep(self) -> None:
        if not self.asleep:
            self.asleep = True
            self.stop_taking()
            self.close_tab()

    def begin(self, first: int) -> None:
        """Moves the page's player to a piece, and takes what it shows from there."""
        self.stop_taking()
        self.asleep = False
        if not self.still_there():
            self.find_again()
        self.runs += 1
        self.into = self.pieces / str(self.runs)
        self.into.mkdir(parents=True, mode=0o700)
        with self.changed:
            self.start = self.head = first
            self.ended = False
            self.empty.clear()
        begun = self.tab.run("record", self.frame, first * PIECE, SHORT, RATE, everywhere=True)
        if not any(begun):
            raise Refusal("no_picture", "This video gives no picture outside its player")
        rate = "7M" if self.sharp > 720 else "4500k"  # more makes a small TV drop pictures
        # Back to the speed of life. The sound was sped up with its pitch, so slowing it down undoes that exactly.
        film = next(filter(None, begun))
        pace = evenly(film.get("fps") or 0)
        picture = f"settb=1/90000,setpts=PTS*{RATE},{pace}scale=trunc(iw/2)*2:trunc(ih/2)*2"
        sound = (
            f"adelay={EARLY}:all=1,aresample=48000,asetrate={round(48000 / RATE)},aresample=48000"
        )
        self.taking = subprocess.Popen(
            [
                *(tool("ffmpeg"), "-v", "error", "-i", "pipe:0", "-map", "0:v:0", "-map", "0:a:0?"),
                *(
                    "-af",
                    sound,
                    "-vf",
                    picture,
                    "-fps_mode",
                    "passthrough",
                    "-c:v",
                    "h264_videotoolbox",
                ),
                *("-b:v", rate, "-bf", "0", "-pix_fmt", "yuv420p"),
                *("-force_key_frames", f"expr:gte(t,n_forced*{PIECE})"),
                *("-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"),
                *("-output_ts_offset", f"{film['at']:.3f}", "-f", "segment"),
                *("-segment_time", str(PIECE), "-segment_format", "mpegts"),
                *("-segment_start_number", str(first), str(self.into / "%d.ts")),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def take(self) -> None:
        assert self.taking and self.taking.stdin
        reserve = self.head - max(self.at_tv, self.start)
        self.full = reserve > (
            AHEAD - REST if self.full else AHEAD
        )  # seldom stopping, and then for a while
        got = next(iter(self.tab.run("take", self.frame, self.full, everywhere=True)), None)
        if (
            not got or got["broken"]
        ):  # the page went on by itself, or the site changed to another quality
            self.futile += 1
            if self.futile > FUTILE:
                raise Refusal("no_picture", "The page's player keeps stopping")
            why = "its player stopped" if got else "the page has a new player"
            journal.event("stream", f"{why} at {clock(self.head * PIECE)}: taken up again")
            with self.changed:
                if self.move is None:
                    self.move, self.jumped = self.head, False
            return
        if got["data"]:
            self.taking.stdin.write(base64.b64decode(got["data"]))
            self.taking.stdin.flush()
        done = got["ended"] and not got["more"]
        if done:
            self.stop_taking(finish=True)
        pieces = sorted(int(p.stem) for p in self.into.glob("*.ts"))
        whole = pieces if done else pieces[:-1]  # the last is still being written
        fresh = [n for n in whole if self.ready.get(n) != self.into / f"{n}.ts"]
        lost = self.without_sound(fresh[:-1] if done else fresh)
        if lost is not None:
            fresh, done = [n for n in fresh if n < lost], False
        with self.changed:
            for n in fresh:
                piece = self.into / f"{n}.ts"
                before = self.ready.get(n)
                if before:  # from an earlier run
                    before.unlink(missing_ok=True)
                self.ready[n] = piece
                self.futile = 0
            self.head = max(self.head, *pieces) if pieces else self.head
            self.ended = done
            if done:
                self.empty |= set(range(self.head, self.count)) - set(self.ready)
            if lost is not None and self.move is None:
                self.move, self.head, self.jumped = lost, lost, False
            self.changed.notify_all()
        if lost is not None:
            journal.event("stream", f"the sound stopped at {clock(lost * PIECE)}: taken again")
            self.close_tab()  # only a page opened afresh is sure to have it again

    def without_sound(self, pieces: list[int]) -> int | None:
        """The first piece that has lost the sound the film had: a TV stops every few seconds to wait for it. Each is
        taken again once; if it is silent then too, that is how the film is."""
        for n in pieces:
            if sounds(self.into / f"{n}.ts"):
                self.sound = True
            elif self.sound and n != self.silent:
                self.silent = n
                return n
            else:
                self.sound = False
        return None

    def stop_taking(self, finish: bool = False) -> None:
        if self.taking and self.taking.stdin:
            try:
                self.taking.stdin.close()
            except OSError:
                pass
            if not finish:
                self.taking.kill()
            self.taking.wait(20)
        self.taking = None

    def forget_old(self) -> None:
        with self.changed:
            old = [n for n in self.ready if n < self.at_tv - BEHIND]
            gone = [self.ready.pop(n) for n in old]
        for piece in gone:
            piece.unlink(missing_ok=True)

    def close(self) -> None:
        self.over = True
        with self.changed:
            self.changed.notify_all()
        self.close_tab()
        try:
            self.stop_taking()
        finally:
            self.server.shutdown()
            self.server.server_close()
            shutil.rmtree(self.pieces, ignore_errors=True)

    # --- giving it out ---
    def playlist(self) -> str:
        last = self.length - PIECE * (self.count - 1)
        rows = [f"#EXTINF:{PIECE}.0,\n{n}.ts" for n in range(self.count - 1)]
        rows.append(f"#EXTINF:{last:.2f},\n{self.count - 1}.ts")
        top = f"#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:{PIECE * 2}\n#EXT-X-PLAYLIST-TYPE:VOD\n"
        return top + "\n".join(rows) + "\n#EXT-X-ENDLIST\n"

    def given(self, n: int) -> bool:
        cushion = self.head - self.start >= CUSHION or self.ended or not self.jumped
        return n in self.ready and (cushion or not self.start <= n <= self.head)

    def piece(self, n: int, only_look: bool = False) -> Path | None:
        """A piece, once it is there. None: not yet, so ask again. `only_look`: the player is not moved for it."""
        end, waited = time.time() + HOLD, False
        with self.changed:
            if not only_look:
                self.asked, self.at_tv = time.time(), n
            while not self.over:
                if self.given(n):
                    return self.ready[n]
                if n in self.empty:
                    return None
                if only_look:
                    return None
                coming = (self.taking or self.move is not None) and (
                    self.head <= n <= self.head + REACH
                )
                if n not in self.ready and not coming:
                    if waited:
                        return (
                            None  # the TV has gone elsewhere since, and that is where the player is
                        )
                    journal.event(
                        "stream",
                        f"the TV wants {clock(n * PIECE)}, the page was at {clock(self.head * PIECE)}",
                    )
                    self.move = self.start = self.head = n
                    self.jumped = True
                    self.ended = False
                left = end - time.time()
                if left <= 0:
                    return None
                waited = True
                self.changed.wait(left)
        return None


def sounds(piece: Path) -> bool:
    """Is there sound for at least half of it? Silence counts: that is sound too."""
    look = (tool("ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "packet=size")
    said = subprocess.run([*look, "-of", "csv=p=0", str(piece)], capture_output=True, check=False)
    return len(said.stdout.split()) > PIECE * 48000 / 1024 / 2


def evenly(fps: float) -> str:
    """A filter that puts the pictures at the film's own pace again: Chrome hands them over by the screen's clock, a
    little early or late. Only for a pace that films have."""
    known = min(PACES, key=lambda p: abs(p[0] / p[1] - fps))
    return f"fps={known[0]}/{known[1]}," if abs(known[0] / known[1] / (fps or 1) - 1) < 0.01 else ""


def door(showing: Showing) -> type[BaseHTTPRequestHandler]:
    """Read by the keeper on this Mac, which hands it on to the TV."""

    class Door(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            asked = urlsplit(self.path)
            name = asked.path.removeprefix(showing.path)
            if not asked.path.startswith(showing.path):
                return self.send_error(404)
            if name == "film.m3u8":
                return self.hand(showing.playlist().encode(), "application/x-mpegURL")
            m = re.fullmatch(r"(\d{1,6})\.ts", name)
            if not m or int(m[1]) >= showing.count or showing.over:
                return self.send_error(404)
            found = showing.piece(int(m[1]), only_look=asked.query == "look")
            if not found and int(m[1]) in showing.empty:
                return self.send_error(404)
            try:
                return (
                    self.hand(found.read_bytes(), "video/mp2t") if found else self.send_error(503)
                )
            except FileNotFoundError:  # just let go
                return self.send_error(503)

        def hand(self, body: bytes, kind: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    return Door
