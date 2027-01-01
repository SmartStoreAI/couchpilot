# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The `tv` command as data. Every name, help page, refusal and the JSON tree come from TREE."""

from typing import Any

from ..refusals import EXITS
from ..settings import ENVIRONMENT

DRY = {"name": "--dry-run", "type": "boolean", "help": "Print what would change and change nothing"}
IF_REV = {
    "name": "--if-rev",
    "type": "rev",
    "help": "Only if the TV is still at this `rev` from `tv status` (`idle`: nothing is on)",
}
CHANGE_PRINTS = "one line, separated by tabs: effect, state, position, title"
CHANGE_FAILS = ["no_tv_chosen", "stale_revision", "locked", "tv_unreachable", "unknown_outcome"]
TREE: dict[str, Any] = {
    "name": "tv",
    "version": "1.0.0",
    "contract": 1,
    "summary": "Play this Mac's video files and web streams on the TV, in original quality.",
    "start": ["tv list", "tv play ~/Downloads/film.mp4", "tv status"],
    "exits": {
        "0": "done (an empty list and `unchanged` are both done)",
        "1": "failed: read the error; `changed` says whether the TV changed",
        "2": "usage: rewrite the command; nothing was changed",
        "3": "not found: look the file up with `tv list`, then retry",
        "5": "conflict: the TV is not in the state you expect; run `tv status`, then decide",
        "6": "try again: the TV was not reached, or another call held it; nothing was changed",
        "7": "unknown: the TV may have changed; run `tv status` before any retry",
        "130": "interrupted (143 when terminated): run `tv status`",
    },
    "env": ENVIRONMENT,
    "globals": [
        {"name": "--json", "type": "boolean", "help": "Print the result as one JSON object"},
        {
            "name": "--no-input",
            "type": "boolean",
            "help": "Accepted everywhere; tv never asks a question",
        },
        {
            "name": "--yes",
            "type": "boolean",
            "help": "Accepted everywhere; there is nothing to confirm",
        },
        {
            "name": "--help",
            "alias": "-h",
            "type": "boolean",
            "help": "Help for tv or one command; add --json for data",
        },
        {"name": "--version", "type": "boolean", "help": "Print the version"},
    ],
    "commands": [
        {
            "path": "list",
            "aliases": ["ls", "videos"],
            "mutates": False,
            "summary": "List the videos on this Mac, newest first.",
            "when": "Start here to get the exact path `tv play` takes.",
            "prints": (
                "one video per line, separated by tabs: file, size_mb, modified, watched_to "
                "(where `tv play` continues; empty if new)"
            ),
            "fails": ["invalid_value"],
            "flags": [
                {
                    "name": "--match",
                    "type": "string",
                    "help": "Only file names containing this text, in any case",
                },
                {
                    "name": "--limit",
                    "type": "int",
                    "min": 1,
                    "default": 20,
                    "help": "At most this many, 1 or more",
                },
                {
                    "name": "--after",
                    "type": "string",
                    "help": "Continue after this file (the `next` of the page before)",
                },
                {
                    "name": "--fields",
                    "type": "list",
                    "values": ["file", "size_mb", "modified", "watched_to"],
                    "help": "Only these fields",
                },
            ],
            "examples": [
                "tv list",
                "tv list --match odyssey --json",
                "tv list --limit 5 --fields file",
            ],
        },
        {
            "path": "status",
            "aliases": ["show", "get", "info"],
            "mutates": False,
            "summary": "Show what the TV is doing now.",
            "when": "Read it before replacing something another person may be watching.",
            "prints": (
                "`key: value` lines: state, title, file (or page, for web video), position, "
                "duration, volume, subs, tracks, track, app, rev"
            ),
            "fails": ["no_tv_chosen", "tv_unreachable"],
            "examples": ["tv status", "tv status --json"],
        },
        {
            "path": "devices",
            "aliases": ["tvs"],
            "mutates": False,
            "summary": "List the TVs on this network that can be used.",
            "prints": "one TV per line, separated by tabs: name, model, chosen (yes or no)",
            "fails": ["tv_unreachable"],
            "examples": ["tv devices", "tv devices --json"],
        },
        {
            "path": "choose",
            "mutates": True,
            "summary": "Use this TV from now on. Changes nothing on the TV itself.",
            "prints": "one line, separated by tabs: effect, name",
            "effects": ["updated", "unchanged"],
            "fails": ["not_found", "tv_unreachable"],
            "args": [
                {
                    "name": "name",
                    "type": "string",
                    "required": True,
                    "help": "Its name, exactly as `tv devices` prints it",
                }
            ],
            "flags": [DRY],
            "examples": ['tv choose "Bedroom TV"', 'tv choose "Bedroom TV" --dry-run'],
        },
        {
            "path": "play",
            "mutates": True,
            "summary": (
                "Play a video on the TV, replacing what is on. Subtitles beside the file load on "
                "their own."
            ),
            "when": (
                "A video watched part-way continues where it stopped (`--at 0` starts over), and "
                "the next episode follows on its own. To continue a paused video use `tv resume`."
            ),
            "prints": CHANGE_PRINTS,
            "effects": ["updated", "unchanged"],
            "fails": [
                "not_found",
                "not_a_video",
                "missing_tool",
                "site_unreachable",
                "tv_rejected",
                *CHANGE_FAILS,
            ],
            "args": [
                {
                    "name": "video",
                    "type": "video",
                    "required": True,
                    "help": (
                        "A path, as `tv list` prints it, or the web address of an .m3u8 or .mp4 "
                        "stream"
                    ),
                }
            ],
            "flags": [
                {"name": "--at", "type": "time", "help": "Start here: 90, 5:00 or 1:02:03"},
                {
                    "name": "--subs",
                    "type": "subs",
                    "default": "auto",
                    "help": "A subtitle file, or auto (the one beside the video), embedded, or off",
                },
                {
                    "name": "--once",
                    "type": "boolean",
                    "help": "Do not go on to the next episode afterwards",
                },
                IF_REV,
                DRY,
            ],
            "examples": [
                "tv play ~/Downloads/film.mp4",
                "tv play ~/Downloads/film.mkv --at 1:02:03 --subs ~/Downloads/film.srt",
                "tv play ~/Downloads/film.mp4 --if-rev idle --json",
            ],
        },
        {
            "path": "pause",
            "mutates": True,
            "summary": "Pause the video.",
            "prints": CHANGE_PRINTS,
            "effects": ["updated", "unchanged"],
            "fails": ["nothing_playing", *CHANGE_FAILS],
            "flags": [IF_REV, DRY],
            "examples": ["tv pause", "tv pause --json"],
        },
        {
            "path": "resume",
            "mutates": True,
            "summary": "Continue the paused video from where it is.",
            "prints": CHANGE_PRINTS,
            "effects": ["updated", "unchanged"],
            "fails": ["nothing_playing", *CHANGE_FAILS],
            "flags": [IF_REV, DRY],
            "examples": ["tv resume", "tv resume --json"],
        },
        {
            "path": "seek",
            "mutates": True,
            "summary": "Jump to 5:00, or by +30 or -30 seconds from here. A paused video stays paused.",
            "when": (
                "+30 and -30 move from the current position, so repeating one moves again; a "
                "plain time is safe to repeat."
            ),
            "prints": CHANGE_PRINTS,
            "effects": ["updated", "unchanged"],
            "fails": ["nothing_playing", *CHANGE_FAILS],
            "args": [
                {
                    "name": "time",
                    "type": "seek",
                    "required": True,
                    "help": "90, 5:00 or 1:02:03; or +30 or -30 seconds from here",
                }
            ],
            "flags": [IF_REV, DRY],
            "examples": ["tv seek 5:00", "tv seek +30", "tv seek -30 --json"],
        },
        {
            "path": "next",
            "mutates": True,
            "summary": "Play the next episode in the same folder.",
            "when": (
                "Episodes are files with the same name but for a number one higher (S01E02 after "
                "S01E01)."
            ),
            "prints": CHANGE_PRINTS,
            "effects": ["updated"],
            "fails": [
                "nothing_playing",
                "not_found",
                "not_a_video",
                "missing_tool",
                "tv_rejected",
                *CHANGE_FAILS,
            ],
            "flags": [IF_REV, DRY],
            "examples": ["tv next", "tv next --dry-run"],
        },
        {
            "path": "subs",
            "mutates": True,
            "summary": "Show or hide the subtitles the video came with, or switch their language.",
            "prints": CHANGE_PRINTS,
            "effects": ["updated"],
            "fails": ["nothing_playing", "no_subtitles", *CHANGE_FAILS],
            "args": [
                {
                    "name": "which",
                    "type": "track",
                    "required": True,
                    "help": "on, off, or a language that `tv status` lists under tracks",
                }
            ],
            "flags": [IF_REV, DRY],
            "examples": ["tv subs off", "tv subs Spanish --json"],
        },
        {
            "path": "volume",
            "mutates": True,
            "summary": "Set the TV's volume.",
            "prints": CHANGE_PRINTS,
            "effects": ["updated", "unchanged"],
            "fails": CHANGE_FAILS,
            "args": [
                {
                    "name": "level",
                    "type": "int",
                    "min": 0,
                    "max": 100,
                    "required": True,
                    "help": "0 (silent) to 100",
                }
            ],
            "flags": [IF_REV, DRY],
            "examples": ["tv volume 25", "tv volume 0 --json"],
        },
        {
            "path": "stop",
            "mutates": True,
            "summary": "Stop what is on the TV and close it.",
            "when": "Prints the command that starts the same file again where it stopped.",
            "prints": CHANGE_PRINTS,
            "effects": ["updated", "unchanged"],
            "fails": CHANGE_FAILS,
            "flags": [IF_REV, DRY],
            "examples": ["tv stop", "tv stop --json"],
        },
        {
            "path": "remote",
            "mutates": False,
            "summary": "Print links that let one browser on this Mac and one phone into the remote page.",
            "when": (
                "Each link works once, within ten minutes, for a device on the same Wi-Fi. That "
                "device stays in until it is removed in the page."
            ),
            "prints": "`key: value` lines: mac, phone, running",
            "fails": [],
            "examples": ["tv remote", "tv remote --json"],
        },
    ],
    "skills": [],
}
# A guessed name for a command that changes the TV is answered with the real one, never run.
TIPS = {
    "cast": "play",
    "open": "play",
    "start": "play",
    "load": "play",
    "watch": "play",
    "unpause": "resume",
    "continue": "resume",
    "quit": "stop",
    "close": "stop",
    "forward": "seek",
    "ffwd": "seek",
    "rewind": "seek",
    "skip": "seek",
    "jump": "seek",
    "vol": "volume",
    "mute": "volume 0",
    "subtitles": "subs",
    "captions": "subs",
}
COMMON_FAILS = [
    "unknown_flag",
    "missing_argument",
    "missing_value",
    "invalid_value",
    "extra_argument",
    "internal",
]


def find_command(word: str) -> dict | None:
    for cmd in TREE["commands"]:
        if word == cmd["path"] or word in cmd.get("aliases", []):
            return cmd
    return None


def describe(cmd: dict) -> dict:
    """A command as data, with everything in it that others leave out."""
    fails = list(dict.fromkeys([*cmd["fails"], *COMMON_FAILS]))
    return {"args": [], "flags": [], "aliases": [], **cmd, "fails": fails}


def whole_tree() -> dict:
    return {**TREE, "commands": [describe(c) for c in TREE["commands"]], "errors": EXITS}
