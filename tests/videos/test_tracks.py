# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""A website's own subtitles: whose language they are in, what is taken of them, and which are shown first."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

from couchpilot import playback, store
from couchpilot.cast import player, stand_in
from couchpilot.cast.tv import open_on
from couchpilot.refusals import Refusal
from couchpilot.videos import tracks
from tests.support import LivingRoom, make_films

setUpModule = make_films
VTT = """WEBVTT

1
00:01.000 --> 00:03.500 line:10% align:start onclick:x
<c.yellow><v Maria>The city</v></c> <i>sleeps</i>

00:00:04.000 --> 00:00:05.000
<script>x</script>Wake it
"""
SRT = "1\r\n00:00:01,000 --> 00:00:02,000\r\n{\\an8}La ciudad duerme\r\n\r\n"
ASS = """[Script Info]
ScriptType: v4.00+
[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: Default,Arial,20
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,{\\b1}Die Stadt
"""
SPRITES = "WEBVTT\n\n00:00.000 --> 00:05.000\nsheet.jpg#xywh=0,0,160,90\n\n"


class Reading(LivingRoom):
    def test_the_language(self):
        for lang, label, url, name in (
            ("en-US", "", "", "English"),
            ("", "Español (Latinoamérica)", "", "Spanish"),
            ("", "", "https://x.example/a/eng-2.vtt", "English"),
            ("", "", "https://x.example/Metropolis.1927.vie.srt", "Vietnamese"),
            ("", "", "https://x.example/this-is-it-again.vtt", None),
            ("", "Track 1", "https://x.example/8123.vtt", None),
            ("pt-BR", "Brazil", "", "Portuguese"),
        ):
            self.assertEqual(tracks.language(lang, label, url), name, (lang, label, url))

    def test_only_times_and_words_are_taken(self):
        self.assertEqual(
            tracks.clean(VTT),
            [
                "00:00:01.000 --> 00:00:03.500 line:10% align:start\nThe city <i>sleeps</i>\n",
                "00:00:04.000 --> 00:00:05.000\nxWake it\n",
            ],
        )
        self.assertEqual(tracks.clean(SRT), ["00:00:01.000 --> 00:00:02.000\nLa ciudad duerme\n"])
        self.assertIn("Die Stadt", tracks.clean(ASS)[0])
        for other in (SPRITES, "<html>sign in</html>", "", "#EXTM3U\nfile:///etc/passwd"):
            self.assertEqual(tracks.clean(other), [])

    def found(self, *which):
        text = {"en": VTT, "es": SRT, "de": ASS, "signs": VTT.replace("city", "sign")}
        said = {"signs": {"lang": "en", "label": "English Signs & Songs"}}
        return [
            {"url": f"https://x.example/{w}.vtt", "text": text[w], "lang": w, **said.get(w, {})}
            for w in which
        ]

    def test_the_right_one_first(self):
        with mock.patch.object(tracks, "of_this_mac", lambda: ["Vietnamese", "English"]):
            first = lambda found: [t["label"] for t in tracks.ready(found)]
            self.assertEqual(
                first(self.found("signs", "es", "en")), ["English", "Spanish", "English (signs)"]
            )
            found = self.found("en", "es", "de")
            found[1]["shown"] = True
            self.assertEqual(first(found)[0], "Spanish", "as the page has it")
            store.write("words.json", {"lang": "German"})
            self.assertEqual(first(found)[0], "German", "but what they chose last comes first")
        twice = [
            *self.found("en"),
            {**self.found("en")[0], "text": VTT + "\n00:09.000 --> 00:10.000\nMore\n"},
        ]
        self.assertEqual([t["label"] for t in tracks.ready(twice)], ["English", "English 2"])
        self.assertEqual(len(tracks.ready(self.found("en") * 2)), 1, "the same one once")

    def test_in_the_streams_own_playlist(self):
        pieces = {
            "/en.m3u8": "#EXTM3U\n#EXTINF:5,\na.vtt\n#EXTINF:5,\nb.vtt\n#EXT-X-ENDLIST\n",
            "/a.vtt": VTT,
            "/b.vtt": VTT + "\n00:08.000 --> 00:09.000\nGone\n",
        }

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                body = pieces.get(self.path, "").encode()
                self.send_response(200 if body else 404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        master = (
            '#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="English",URI="sound.m3u8"\n'
            '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",NAME="English",LANGUAGE="en",DEFAULT=YES,URI="en.m3u8"\n'
            '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",NAME="French",LANGUAGE="fr",URI="gone.m3u8"\n'
            '#EXT-X-STREAM-INF:BANDWIDTH=1,SUBTITLES="s"\nv.m3u8\n'
        )
        found = tracks.in_playlist(master, f"http://127.0.0.1:{site.server_port}/top.m3u8")
        self.assertEqual(
            [(f["label"], f["shown"]) for f in found], [("English", True), ("French", False)]
        )
        (only,) = tracks.ready(found, {})
        self.assertEqual(only["label"], "English")
        self.assertEqual(Path(only["file"]).read_text().count("-->"), 3, "each line once")

    def test_a_page_cannot_make_the_mac_look_at_home(self):
        home = {"url": "http://127.0.0.1:1/a.vtt", "frame": "http://127.0.0.1:1/"}
        with mock.patch.object(tracks.net.urllib.request, "build_opener") as asked:
            self.assertEqual(tracks.ready([home]), [])
        asked.assert_not_called()

    def test_switching(self):
        player.change = self.real
        stream = {
            "headers": {},
            "title": "Metropolis",
            "page": "https://shows.example/1",
            "found": {"kind": "hls", "type": "x", "duration": 60},
            "tracks": tracks.ready(self.found("en", "es")),
        }
        tv = stand_in.StandInTV()
        now = player.change("play", {"at": 0}, "https://x.example/v", tv, stream)["tv"]
        self.assertEqual(
            (now["subs"], now["tracks"], now["track"]), (True, ["English", "Spanish"], "English")
        )
        done = player.change("subs", {}, "es", tv)
        self.assertEqual((done["tv"]["track"], done["undo"]), ("Spanish", "tv subs English"))
        self.assertIn("ciudad", str(player.subtitles.track()), "Spudnik reads what they see")
        self.assertEqual(player.change("subs", {}, "off", tv)["tv"]["track"], None)
        self.assertEqual(player.change("subs", {}, "on", tv)["tv"]["track"], "Spanish")
        self.assertEqual(player.change("subs", {}, "on", tv)["effect"], "unchanged")
        with self.assertRaises(Refusal) as c:
            player.change("subs", {}, "Klingon", tv)
        self.assertIn("English, Spanish", c.exception.hint)
        self.assertEqual(store.read("words.json", {}), {"lang": "Spanish"})

    def test_all_the_way_from_the_page_to_the_tv(self):
        player.change = self.real
        page = "https://shows.example/metropolis"
        video = {"kind": "hls", "type": "x", "duration": 60, "height": 720, "captions": []}
        said = {
            "url": page,
            "title": "Metropolis",
            "streams": [{"url": "https://x.example/v.m3u8", "headers": {}}],
            "words": self.found("es", "en"),
        }
        with (
            mock.patch.object(playback.hands, "play", lambda *_: said),
            mock.patch.object(player.streams, "inspect_stream", lambda *_: video),
        ):
            now = self.couch.playback.start(url=page, at=0)["tv"]
        self.assertEqual(set(now["tracks"]), {"English", "Spanish"})
        self.assertEqual(self.couch.state()["track"], now["tracks"][0])
        self.assertEqual(self.couch.do(["subs", "Spanish"])["tv"]["track"], "Spanish")

    def test_the_tv_is_offered_every_language(self):
        mc = mock.Mock()
        subs = [{"url": f"http://mac/{n}", "label": n, "lang": n[:2]} for n in ("en", "es")]
        open_on(mc, {"title": "t"}, {"video": "v", "type": "x", "subs": subs}, 12)
        ask = mc.send_message.call_args[0][0]
        self.assertEqual([t["trackId"] for t in ask["media"]["tracks"]], [1, 2])
        self.assertEqual((ask["activeTrackIds"], ask["currentTime"]), ([1], 12))
        open_on(mc, {"title": "t"}, {"video": "v", "type": "x", "subs": subs}, 12, [])
        self.assertEqual(mc.send_message.call_args[0][0]["activeTrackIds"], [])
