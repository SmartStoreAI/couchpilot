# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""A site that gives its video only to its own player: what that player shows becomes an ordinary video for the TV."""

import base64
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from couchpilot.browser import showing
from couchpilot.refusals import Refusal
from tests.support import LivingRoom, make_films

setUpModule = make_films
PAGE = "https://shows.example/show/tap-01-70.html"


def tape(seconds: int) -> bytes:
    """What Chrome's recorder makes: MP4 in fragments."""
    picture = f"testsrc2=s=320x180:r=24:d={seconds}"
    make = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", picture, "-c:v", "h264_videotoolbox"]
    how = ["-g", "24", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "-"]
    return subprocess.run([*make, *how], capture_output=True, check=True).stdout


class PretendChrome:
    """A page with a 40 second film, and a recorder that is faster than the clock."""

    def __init__(self, broken: bool = False):
        self.moves: list = []
        self.left = b""
        self.plays, self.extension = not broken, "3.3.0"
        self.closed = False

    def __call__(self, op, timeout=45, **job):
        self.moves.append((op, job.get("name"), job.get("args")))
        if op in ("open", "close"):
            self.closed = op == "close"
        if op == "run" and self.closed:
            raise Refusal("browser_away", "That tab is gone")
        if op == "open":
            return {"tab": 1, "url": job["url"], "title": "t"}
        return {"results": [x for x in [self.answer(job)] if x is not None]} if op == "run" else {}

    def answer(self, job):
        match job["name"]:
            case "film":
                return (
                    {
                        "d": 40.5,
                        "w": 320,
                        "h": 180,
                        "size": 9,
                        "frame": "f",
                        "extension": self.extension,
                    }
                    if self.plays
                    else None
                )
            case "read":
                return {"title": "Tập 01 Show"}
            case "record":
                at, rate = job["args"][1], job["args"][3]
                self.left = tape(max(1, round((40 - at) / rate)))
                return {"at": at, "fps": 24}
            case "take":
                now, self.left = self.left[:200_000], self.left[200_000:]
                data = base64.b64encode(now).decode()
                return {
                    "data": data,
                    "more": bool(self.left),
                    "broken": False,
                    "ended": not self.left,
                }
            case _:
                return False


class Shown(LivingRoom):
    def open(self, chrome):
        self.couch.bridge.call = chrome
        shown = showing.Showing(self.couch.bridge, PAGE, lambda: True)
        self.addCleanup(lambda: setattr(shown, "over", True))
        return shown, shown.open()

    def get(self, url):
        for _ in range(5):
            try:
                return urllib.request.urlopen(url, timeout=10).read()
            except urllib.error.HTTPError as e:
                if e.code != 503:
                    raise
        raise AssertionError("it never came")

    def test_the_tv_gets_an_ordinary_video(self):
        chrome = PretendChrome()
        shown, stream = self.open(chrome)
        self.assertEqual((stream["found"]["duration"], stream["title"]), (40, "Tập 01 Show"))
        self.assertFalse(
            [m for m in chrome.moves if m[1] == "record"], "nothing before it is asked"
        )
        base = stream["url"].rsplit("/", 1)[0]
        text = self.get(stream["url"]).decode()
        self.assertEqual(text.count("#EXTINF"), 20)
        self.assertTrue(text.rstrip().endswith("#EXT-X-ENDLIST"))
        with self.assertRaises(urllib.error.HTTPError) as c:  # a still for the phone
            urllib.request.urlopen(f"{base}/10.ts?look", timeout=10)
        self.assertEqual((c.exception.code, shown.taking), (503, None), "a look moves nothing")
        self.assertEqual(self.get(f"{base}/10.ts")[:1], b"G")
        self.assertEqual([m[2][1] for m in chrome.moves if m[1] == "record"], [20])
        self.assertEqual(self.get(f"{base}/2.ts")[:1], b"G", "and back again")
        self.assertEqual([m[2][1] for m in chrome.moves if m[1] == "record"], [20, 4])
        for wrong in ("20.ts", "../secret", "film.mp4"):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(f"{base}/{wrong}", timeout=10)
        shown.over = True
        end = time.time() + 10
        while shown.pieces.exists() and time.time() < end:
            time.sleep(0.1)
        self.assertFalse(shown.pieces.exists(), "nothing stays behind")

    def test_what_the_tv_no_longer_wants_does_not_pull_the_player_back(self):
        chrome = PretendChrome()
        shown, _ = self.open(chrome)
        shown.length, shown.count = 400, 200
        shown.still_there = lambda: True
        chrome.answer = lambda job, real=chrome.answer: (
            {"data": "", "more": False, "broken": False, "ended": False}  # nothing comes yet
            if job["name"] == "take"
            else real({**job, "args": ["f", 0, 0.5, 1.5]} if job["name"] == "record" else job)
        )
        waiting = [threading.Thread(target=shown.piece, args=(n,)) for n in (3, 4, 5)]
        for each in waiting:
            each.start()
        time.sleep(1)
        far = threading.Thread(target=shown.piece, args=(150,))
        far.start()
        for each in waiting:
            each.join(3)
            self.assertFalse(each.is_alive(), "it is told to ask again, if it still wants to")
        time.sleep(1)
        self.assertEqual((shown.start, shown.move), (150, None))
        self.assertEqual(shown.runs, 2)
        shown.over = True

    def test_a_page_that_does_not_play_is_closed_again(self):
        chrome = PretendChrome(broken=True)
        with mock.patch.object(showing, "LOADING", 0.5), self.assertRaises(Refusal) as c:
            self.open(chrome)
        self.assertEqual((c.exception.code, chrome.moves[-1][0]), ("no_stream", "close"))

    def test_an_extension_from_before_is_not_used(self):
        chrome = PretendChrome()
        chrome.extension = "3.2.0"
        with self.assertRaises(Refusal) as c:
            self.open(chrome)
        self.assertEqual((c.exception.code, chrome.moves[-1][0]), ("browser_away", "close"))

    def test_spudnik_only_asks_for_the_page(self):
        locked = {"error": "only its own", "hint": None, "refused": True}
        self.couch.playback.inspect = lambda streams: {"items": [locked for _ in streams]}
        self.browser(streams=["https://cdn.example/list"])
        ready = {"kind": "hls", "type": "application/x-mpegURL", "duration": 40, "tape": True}
        stream = {"url": "http://127.0.0.1:1/x", "headers": {}, "title": "t", "page": PAGE}
        with mock.patch.object(showing.Showing, "open", lambda s: {**stream, "found": ready}):
            self.couch.playback.start(url=PAGE, at=0)
            self.assertTrue(self.couch.playback.keeps_to_itself(PAGE))
        self.assertEqual(self.changed[-1][1], stream["url"])
        self.assertNotIn(PAGE, self.couch.playback.streams, "it is not there any more later")

    def pretend_showings(self):
        """Showings that open at once, without a page or a thread behind them."""
        made = []

        def pretend_open(shown):
            made.append(shown)
            ready = {"kind": "hls", "type": "x", "duration": 40, "tape": True}
            about = {"title": "t", "page": shown.url, "found": ready}
            shown.stream = {"url": "http://127.0.0.1:1/x", "headers": {}, **about}
            shown.count = 20
            return shown.stream

        self.enterContext(mock.patch.object(showing.Showing, "open", pretend_open))
        return made

    def test_the_one_that_plays_stays_until_the_next_has_taken_its_place(self):
        playback, made = self.couch.playback, self.pretend_showings()
        on = {"state": "playing", "page": PAGE, "position": 100}
        self.enterContext(mock.patch.object(self.couch, "state", lambda *_: on))
        playback.play_seen(PAGE, None, 0)
        with self.assertRaises(Refusal):  # canceled just before it reached the TV
            playback.put_on(playback.show(PAGE), None, 0, wanted=lambda: False)
        self.assertEqual([s.over for s in made], [False, True])
        playback.play_seen(PAGE, None, 0)
        self.assertEqual([s.over for s in made], [True, True, False])
        self.assertIs(playback.showing, made[2])

    def test_going_back_to_what_was_on_opens_nothing_new(self):
        playback, made = self.couch.playback, self.pretend_showings()
        other = PAGE.replace("01-70", "02-93")
        for page in (PAGE, other, PAGE):
            playback.play_seen(page, None, 0)
        self.assertEqual([s.url for s in made], [PAGE, other])
        self.assertEqual([s.over for s in made], [False, False])
        self.assertIs(playback.showing, made[0])
        for n in range(3, 7):
            playback.play_seen(f"{PAGE}?{n}", None, 0)
        self.assertEqual([s.over for s in made], [True, True, False, False, False, False])

    def test_the_next_episode_is_made_ready_once_this_one_is_here(self):
        playback, made = self.couch.playback, self.pretend_showings()
        after = PAGE.replace("01-70", "02-93")
        playback.play_seen(PAGE, None, 0)
        self.couch.bridge.chrome.answers = lambda _: True
        on = {"state": "playing", "page": PAGE, "position": 100}
        self.enterContext(mock.patch.object(self.couch, "state", lambda *_: on))
        self.assertIsNone(playback.page_to_prepare(), "first the rest of what is on")
        made[0].ready = dict.fromkeys(range(20), None)
        self.assertEqual(playback.page_to_prepare(), PAGE)
        with mock.patch.object(playback, "neighbour", lambda _: after):
            self.assertFalse(playback.prepare(PAGE))
        self.assertEqual((made[1].url, made[1].move, made[1].wanted()), (after, 0, True))
        self.assertIs(playback.coming, None, "it is not on its way to the TV yet")
        playback.show(after)
        self.assertEqual(len(made), 2, "and then it is there")
        on["page"] = "https://shows.example/other"
        self.assertFalse(made[1].wanted())

    def test_it_sleeps_when_the_tv_has_left_and_is_deleted_later(self):
        chrome, on = PretendChrome(), [True]
        self.couch.bridge.call = chrome
        shown = showing.Showing(self.couch.bridge, PAGE, lambda: on[0])
        self.addCleanup(lambda: setattr(shown, "over", True))
        base = shown.open()["url"].rsplit("/", 1)[0]
        self.get(f"{base}/2.ts")
        with mock.patch.multiple(showing, LEFT=1, KEPT=9):
            on[0] = False
            self.wait_until(lambda: shown.asleep, 9)
            self.assertEqual(chrome.moves[-1][0], "close")
            opened = [m[0] for m in chrome.moves].count("open")
            self.assertEqual(self.get(f"{base}/2.ts")[:1], b"G", "it is still here")
            self.assertEqual([m[0] for m in chrome.moves].count("open"), opened)
            self.wait_until(lambda: not shown.pieces.exists(), 20)

    def wait_until(self, so, seconds):
        end = time.time() + seconds
        while not so() and time.time() < end:
            time.sleep(0.05)
        self.assertTrue(so())

    def test_sound_that_stops_is_taken_again(self):
        for comes_back in (True, False):
            chrome = PretendChrome()
            shown, stream = self.open(chrome)
            base = stream["url"].rsplit("/", 1)[0]
            shown.sounded = lambda n, run, back=comes_back: n < 6 or (run > 1 and back)
            deaf = mock.patch.object(
                showing,
                "sounds",
                lambda p, s=shown: s.sounded(int(p.stem), int(p.parent.name)),
            )
            with deaf:
                for n in range(18):
                    self.assertEqual(self.get(f"{base}/{n}.ts")[:1], b"G")
            self.assertEqual(
                [m[2][1] for m in chrome.moves if m[1] == "record"], [0, 12], "once, from there"
            )
            self.assertEqual([m[0] for m in chrome.moves].count("open"), 2, "in a page of its own")
            shown.over = True
            self.wait_until(lambda s=shown: not s.pieces.exists(), 10)

    def test_a_piece_without_sound_is_known(self):
        tone = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-c:a", "aac", "-t"]
        picture = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:r=24:d=2"]
        with tempfile.TemporaryDirectory() as there:
            for seconds, has in (("2", True), ("0.1", False)):
                piece = Path(there) / f"{seconds}.ts"
                subprocess.run([*picture, *tone, seconds, str(piece)], check=True)
                self.assertEqual(showing.sounds(piece), has)

    def test_back_again_after_the_end_and_when_the_tab_is_gone(self):
        chrome = PretendChrome()
        shown, stream = self.open(chrome)
        base = stream["url"].rsplit("/", 1)[0]
        self.get(f"{base}/18.ts")
        end = time.time() + 8
        while not shown.ended and time.time() < end:
            time.sleep(0.1)
        self.assertTrue(shown.ended)
        real = chrome.answer

        def answer(job):
            opened = [m[0] for m in chrome.moves].count("open")
            return None if job["name"] == "film" and opened == 1 else real(job)

        chrome.answer = answer
        with mock.patch.object(showing, "AGAIN", 0.5):
            self.assertEqual(self.get(f"{base}/3.ts")[:1], b"G")
        self.assertEqual([m[0] for m in chrome.moves].count("open"), 2)

    def test_a_new_player_in_the_same_page_is_taken_up_without_a_pause(self):
        chrome = PretendChrome()
        shown, stream = self.open(chrome)
        base = stream["url"].rsplit("/", 1)[0]
        real, name = chrome.answer, ["f"]

        def answer(job):
            if job["name"] == "film":
                return {**real(job), "frame": name[0]}
            if job["name"] in ("take", "record") and job["args"][0] != name[0]:
                return None
            got = real(job)
            if job["name"] == "take" and name[0] == "f" and shown.head > 7:
                name[0] = "g"  # the page has put in another
                return None
            return (
                {**got, "more": True, "ended": False}
                if job["name"] == "take" and name[0] == "g"
                else got
            )

        chrome.answer = answer
        chrome_take = shown.take
        shown.take = lambda: (time.sleep(0.05), chrome_take())
        for n in range(12):
            self.assertEqual(self.get(f"{base}/{n}.ts")[:1], b"G")
        self.assertEqual([m[0] for m in chrome.moves].count("open"), 1, "in the same tab")

    def test_the_page_plays_faster_and_the_tv_gets_the_speed_of_life(self):
        chrome = PretendChrome()
        _, stream = self.open(chrome)
        base = stream["url"].rsplit("/", 1)[0]
        self.get(f"{base}/5.ts")
        recorded = next(m[2] for m in chrome.moves if m[1] == "record")
        self.assertEqual(recorded[3], showing.RATE)
        self.assertGreater(showing.RATE, 1, "or there is never a reserve")
        made = self.get(f"{base}/5.ts")
        look = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v",
            "-show_entries",
            "packet=pts_time",
            "-of",
            "csv=p=0",
            "-",
        ]
        said = subprocess.run(look, input=made, capture_output=True, check=True).stdout.decode()
        times = sorted(float(t.strip(",")) for t in said.split())
        self.assertAlmostEqual(times[-1] - times[0], 2 - 1 / 24, delta=0.05)
        self.assertEqual(len(times), 48)

    def test_a_reserve_that_is_full_rests_for_a_while(self):
        chrome = PretendChrome()
        shown, _ = self.open(chrome)
        waits = []
        shown.taking, shown.into = mock.Mock(), shown.pieces
        answer = {"data": "", "more": False, "broken": False, "ended": False}
        shown.tab.run = lambda name, *args, **_: waits.append(args[1]) or [answer]
        for shown.head in (100, 901, 899, 845, 839, 890, 902):
            shown.take()
        self.assertEqual(waits, [False, True, True, True, False, False, True])
        shown.taking = None

    def test_the_pace_of_films(self):
        for fps, filter_ in (
            (23.976, "fps=24000/1001,"),
            (24, "fps=24/1,"),
            (59.9, "fps=60000/1001,"),
            (17, ""),
            (0, ""),
        ):
            self.assertEqual(showing.evenly(fps), filter_)

    def test_old_pieces_go(self):
        shown, stream = self.open(PretendChrome())
        base = stream["url"].rsplit("/", 1)[0]
        with mock.patch.object(showing, "BEHIND", 3):
            self.get(f"{base}/0.ts")
            self.get(f"{base}/10.ts")
            time.sleep(1)
        self.assertEqual(min(shown.ready), 7)

    def test_the_button_adds_the_site_and_plays(self):
        from couchpilot.browser.sites import saved_site
        from couchpilot.service.routes import chrome as door

        page, app = "https://new.example/watch/1", mock.Mock(couch=self.couch)
        said = {"url": page, "title": "One", "at": 7}
        with mock.patch.object(
            self.couch.playback, "show", lambda url: {"url": url, "page": url, "title": "t"}
        ):
            done = door.play_page(app, mock.Mock(said=said))
        self.assertTrue(saved_site(page))
        self.assertIn("new.example is now in your websites", done["said"])
        self.assertEqual(self.changed[-1], ({"at": 7}, page))

    def test_a_site_nothing_came_of_is_not_kept(self):
        from couchpilot.browser.sites import saved_site
        from couchpilot.service.routes import chrome as door

        page = "https://new.example/watch/1"
        self.couch.bridge.call = PretendChrome(broken=True)
        asks = mock.Mock(said={"url": page})
        with mock.patch.object(showing, "LOADING", 0.5), self.assertRaises(Refusal):
            door.play_page(mock.Mock(couch=self.couch), asks)
        self.assertFalse(saved_site(page))
        self.assertFalse(self.couch.playback.keeps_to_itself(page))

    def test_a_player_that_keeps_stopping_is_given_up(self):
        chrome = PretendChrome()
        shown, _ = self.open(chrome)
        real = chrome.answer
        broken = {"data": "", "more": False, "broken": True, "ended": False}
        chrome.answer = lambda job: broken if job["name"] == "take" else real(job)
        self.assertIsNone(shown.piece(3))
        self.assertTrue(shown.over)

    def test_the_next_episode_by_the_pages_own_list(self):
        show = PAGE.rsplit("/", 1)[0]
        links = [
            ["01", PAGE],
            ["Tập 02", f"{show}/tap-02-93.html"],
            ["2", "https://else.example/2"],
        ]
        self.browser({"links": links, "title": "Tập 01 Show"})
        self.couch.playback.own_player["shows.example"] = time.time()
        self.assertEqual(self.couch.playback.neighbour(PAGE), f"{show}/tap-02-93.html")
        self.assertEqual(
            self.couch.playback.neighbour(f"{show}/xem.html"), f"{show}/tap-02-93.html"
        )
        with self.assertRaises(Refusal):
            self.couch.playback.neighbour(f"{show}/tap-02-93.html")


if __name__ == "__main__":
    unittest.main()
