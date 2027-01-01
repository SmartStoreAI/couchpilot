# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The built `tv`, run as a shell runs it, against the stand-in TV."""

import json
import os
import shutil
import subprocess

from tests.support import BASE, FILM, OTHER, TV, Command, make_films

setUpModule = make_films


class Results(Command):
    def test_shapes(self):
        keys = [
            "state",
            "title",
            "file",
            "page",
            "position",
            "duration",
            "volume",
            "subs",
            "tracks",
            "track",
            "app",
            "rev",
        ]
        self.assertEqual(list(self.js("status")), keys)
        r = self.js("play", FILM)
        self.assertEqual((list(r), list(r["tv"])), (["effect", "tv", "undo"], keys))
        self.assertEqual(
            (r["effect"], r["tv"]["file"], r["tv"]["duration"]), ("updated", str(FILM), 3600)
        )

    def test_repeats_change_nothing(self):
        for args in (
            ["play", FILM],
            ["pause"],
            ["volume", 9],
            ["seek", "5:00"],
            ["resume"],
            ["stop"],
        ):
            self.assertEqual(self.js(*args)["effect"], "updated", args)
            before = self.fake.read_bytes()
            self.assertEqual(self.js(*args)["effect"], "unchanged", args)
            self.assertEqual(before, self.fake.read_bytes())

    def test_dry_run_changes_nothing(self):
        self.tv("play", FILM, "--at", "100")
        before = self.fake.read_bytes()
        for args in (["play", OTHER], ["pause"], ["seek", "+30"], ["volume", 3], ["stop"]):
            r = self.js(*args, "--dry-run")
            self.assertEqual((r["effect"], r["dry_run"]), ("updated", True))
        self.assertEqual(before, self.fake.read_bytes())
        self.refused(2, "not_a_video", "play", FILM.parent / "broken.mp4", "--dry-run")

    def test_undo_runs_as_printed(self):
        self.tv("play", FILM, "--at", "20:00")
        undo = self.js("stop")["undo"]
        subprocess.run(
            undo.replace("tv ", TV + " ", 1),
            shell=True,
            check=True,
            capture_output=True,
            env={**os.environ, "TV_FAKE": str(self.fake), "TV_STATE_DIR": str(self.dir / "state")},
        )
        s = self.js("status")
        self.assertEqual((s["file"], s["position"]), (str(FILM), 1200))

    def test_seek(self):
        self.tv("play", FILM, "--at", "1:40")
        self.assertEqual(self.js("seek", "+30")["tv"]["position"], 130)
        self.assertEqual(self.js("seek", "-30")["tv"]["position"], 100)
        self.assertEqual(self.js("seek", "-5:00")["tv"]["position"], 0)
        self.refused(2, "invalid_value", "seek", "2:00:00")
        self.tv("pause")
        self.assertEqual(self.js("seek", "9")["tv"]["state"], "paused")

    def test_play_paused_file_resumes(self):
        self.tv("play", FILM, "--at", "50")
        self.tv("pause")
        r = self.js("play", FILM)["tv"]
        self.assertEqual((r["state"], r["position"]), ("playing", 50))

    def test_list(self):
        full = self.js("list")
        self.assertEqual((full["total"], full["next"]), (4, None))
        self.assertFalse(
            [i for i in full["items"] if i["file"].endswith(".ts")], "TypeScript is not video"
        )
        first = self.js("list", "--limit", 3)
        rest = self.js("list", "--limit", 3, "--after", first["next"])
        self.assertEqual(first["items"] + rest["items"], full["items"])
        self.assertIn("showing 3 of 4", self.tv("list", "--limit", 3, "--json").stderr)
        self.assertEqual(
            self.js("list", "--match", "nope"), {"items": [], "next": None, "total": 0}
        )


class Watching(Command):
    def test_continues_where_it_stopped(self):
        self.tv("play", FILM, "--at", "20:00")
        self.tv("stop")
        self.assertEqual(
            [i["watched_to"] for i in self.js("list", "--match", "film")["items"]], [1200]
        )
        r = self.js("play", FILM)
        self.assertEqual((r["tv"]["position"], r["continued"]), (1200, True))
        self.assertEqual(self.js("play", FILM, "--at", "0")["tv"]["position"], 0)
        self.tv("seek", "59:50")
        self.tv("stop")
        self.assertEqual(self.js("play", FILM)["tv"]["position"], 0, "a finished video starts over")

    def test_subtitles(self):
        self.assertFalse(self.js("play", FILM)["tv"]["subs"])
        self.refused(5, "no_subtitles", "subs", "off")
        side = OTHER.with_suffix(".en.srt")
        shutil.copy(FILM.parent / "ok.srt", side)
        try:
            self.assertTrue(
                self.js("play", OTHER)["tv"]["subs"], "the file beside the video is found"
            )
        finally:
            side.unlink()
        self.assertFalse(self.js("play", OTHER, "--subs", "off")["tv"]["subs"])
        self.refused(2, "invalid_value", "play", OTHER, "--subs", "embedded")

    def test_next(self):
        self.refused(5, "nothing_playing", "next")
        d = self.dir / "show"
        d.mkdir()
        for n in (1, 2):
            shutil.copy(FILM, d / f"show-season-1-{n}.mp4")
        self.tv("play", d / "show-season-1-1.mp4")
        self.assertEqual(self.js("next")["tv"]["file"], str(d / "show-season-1-2.mp4"))
        self.refused(3, "not_found", "next")


class Refusals(Command):
    def test_each_code(self):
        self.refused(3, "not_found", "play", BASE / "gone.mp4")
        self.refused(2, "not_a_video", "play", FILM.parent / "broken.mp4")
        self.refused(2, "not_a_video", "play", FILM.parent / "ok.srt")
        self.refused(5, "nothing_playing", "pause")
        self.refused(6, "tv_unreachable", "status", TV_FAKE="unreachable")
        self.refused(2, "missing_argument", "play")
        self.refused(2, "extra_argument", "play", "a", "b")
        self.refused(2, "unknown_flag", "play", FILM, "--dryrun")
        self.refused(2, "missing_value", "play", FILM, "--at")
        self.refused(2, "invalid_value", "play", FILM, "--at", "1:00:00")
        self.refused(2, "invalid_value", "play", FILM, "--subs", FILM.parent / "broken.mp4")
        self.refused(3, "not_found", "play", FILM, "--subs", BASE / "gone.srt")
        self.refused(1, "tv_rejected", "play", FILM.parent / "rejected.mp4")
        self.refused(1, "internal", "status", TV_FAKE=str(BASE))

    def test_bad_values(self):
        self.tv("play", FILM)
        for v in ("101", "-1", "1e2", "٣", "50%", "9" * 10000, "5\u200b"):
            self.refused(2, "invalid_value", "volume", v)
        for v in ("5:99", "abc", "+", "1:2:3:4", ""):
            self.refused(2, "invalid_value", "seek", v)
        self.refused(2, "invalid_value", "stop", "--if-rev", "latest")
        self.refused(3, "not_found", "play", "../../.ssh/id?fields=*")

    def test_stale_rev(self):
        self.tv("play", FILM, "--if-rev", "idle")
        rev = self.js("status")["rev"]
        self.tv("play", OTHER)
        for args in (["stop"], ["pause"], ["volume", 1], ["seek", "9"], ["play", FILM]):
            self.refused(5, "stale_revision", *args, "--if-rev", rev)

    def test_guesses_are_corrected_not_run(self):
        self.tv("play", FILM, "--at", "100")
        for typed, fixed in (
            (["rewind", "10"], "tv seek -10"),
            (["ffwd"], "tv seek +30"),
            (["mute"], "tv volume 0"),
            (["cast", "a b.mp4"], "tv play 'a b.mp4'"),
            (["a b.mp4"], "tv play 'a b.mp4'"),
        ):
            self.assertEqual(
                self.refused(2, "unknown_command", *typed)["next"][0].replace(" --json", ""), fixed
            )

    def test_lock_waits_then_refuses(self):
        import fcntl

        (self.dir / "state").mkdir()
        with open(self.dir / "state/lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            r = self.tv("volume", 5, "--json", code=6)
        self.assertEqual(json.loads(r.stderr)["error"]["retryable"], True)
