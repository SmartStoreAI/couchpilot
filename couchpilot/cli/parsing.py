# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Reading a command line: liberal about where things stand, strict about names and values."""

import difflib
import json
import os
import re
import shlex
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..refusals import Refusal
from ..videos.files import MIME
from ..words import UNSAFE, seconds
from .grammar import TIPS, TREE, find_command

# `rewind 30` means back from here; `seek 30` would jump to 0:30.
SIGNS = {"rewind": "-", "forward": "+", "ffwd": "+", "skip": "+"}
CONTROL = re.compile("[\x00-\x1f\x7f]")
IS_ADDRESS = re.compile(r"https?://")


def parse(argv: list[str]) -> tuple[dict | None, dict, list[str]]:
    """The command (None for `tv` alone), its flags by name, and what is left: its arguments."""
    end = argv.index("--") if "--" in argv else len(argv)
    helping = any(a in ("--help", "-h") for a in argv[:end]) or argv[:1] == ["help"]
    if argv[:1] == ["help"]:
        argv, end = argv[1:], end - 1
    at = command_at(argv[:end])
    cmd = find_command(argv[at]) if at is not None else None
    if at is not None and not cmd:
        raise unknown_command(argv[at], argv[:at] + argv[at + 1 :])
    if helping:
        return cmd, {"help": True, "json": "--json" in argv[:end]}, []
    without = argv if at is None else argv[:at] + argv[at + 1 :]
    return (cmd, *read_flags(cmd, without))


def is_flag(word: str) -> bool:
    return word.startswith("-") and word != "-" and not re.match(r"-\d", word)


def command_at(argv: list[str]) -> int | None:
    """Where the command is, whichever side of it the flags are on: the first word that is no flag, nor a flag's
    value."""
    flags = [f for c in TREE["commands"] for f in c.get("flags", [])] + TREE["globals"]
    takes_value = {f["name"] for f in flags if f["type"] != "boolean"}
    i = 0
    while i < len(argv):
        if not is_flag(argv[i]):
            return i
        i += 2 if argv[i] in takes_value else 1
    return None


def read_flags(cmd: dict | None, argv: list[str]) -> tuple[dict, list[str]]:
    path = cmd["path"] if cmd else ""
    known = {f["name"]: f for f in [*TREE["globals"], *((cmd or {}).get("flags", []))]}
    help_cmd = [" ".join(filter(None, ["tv", path, "--help"]))]
    opts: dict[str, Any] = {}
    rest: list[str] = []
    words = iter(argv)
    for word in words:
        if word == "--":
            rest += words
            break
        if not is_flag(word):
            rest.append(word)
            continue
        name, given, value = word.partition("=")
        spec = known.get(name)
        if not spec:
            raise unknown_flag(name, path, known, help_cmd)
        key = name[2:]
        if spec["type"] == "boolean":
            if given:
                raise Refusal("invalid_value", f"{name} takes no value", next=help_cmd)
            opts[key] = True
            continue
        if not given:
            value = next(words, "--")
            if is_flag(value):
                raise Refusal("missing_value", f"{name} needs a value", next=help_cmd)
        read = coerce(spec, value, path)
        if opts.get(key, read) != read:
            problem = f"{name} was given twice, with different values"
            raise Refusal("invalid_value", problem, next=help_cmd)
        opts[key] = read
    return opts, rest


def argument(cmd: dict, rest: list[str]) -> Any:
    """The command's one argument, checked; or None for a command that takes none."""
    takes = cmd.get("args", [])
    path = cmd["path"]
    if len(rest) > len(takes):
        problem = f'`tv {path}` does not take "{rest[len(takes)][:80]}"'
        hint = "Quote a file name that has spaces in it." if takes else None
        raise Refusal("extra_argument", problem, hint, [f"tv {path} --help"])
    if len(rest) < len(takes):
        try_this = ["tv list", "tv resume"] if path == "play" else [cmd["examples"][0]]
        problem = f"`tv {path}` needs <{takes[0]['name']}>: {takes[0]['help']}"
        raise Refusal("missing_argument", problem, next=try_this)
    return coerce(takes[0], rest[0], path) if takes else None


def coerce(spec: dict, raw: str, cmd: str) -> Any:
    """What was typed, as the kind of value the grammar asks for."""
    name, kind = spec["name"], spec["type"]
    what = name if name.startswith("--") else f"<{name}>"
    help_cmd = [f"tv {cmd} --help"]
    # Real file names do carry joiners and direction marks (emoji, Arabic); only control characters are refused there.
    if (CONTROL if kind in ("video", "subs") else UNSAFE).search(raw):
        problem = f"{what} contains a control or invisible character"
        raise Refusal("invalid_value", problem, "Send plain text on one line.", help_cmd)

    def bad(expected: str) -> Refusal:
        shown = raw if len(raw) <= 80 else raw[:77] + "..."
        return Refusal("invalid_value", f'{what} takes {expected}, got "{shown}"', next=help_cmd)

    if not raw.strip():
        raise bad("a value that is not empty")
    match kind:
        case "int":
            low, high = spec["min"], spec.get("max")
            number = int(raw) if re.fullmatch(r"\d{1,9}", raw, re.ASCII) else None
            if number is None or number < low or (high is not None and number > high):
                raise bad(
                    f"a whole number, {low} " + (f"to {high}" if high is not None else "or more")
                )
            return number
        case "list":
            parts = [p.strip() for p in raw.split(",") if p.strip()]
            if not parts or any(p not in spec["values"] for p in parts):
                raise bad("one or more of " + ",".join(spec["values"]))
            return parts
        case "time":
            if seconds(raw) is None:
                raise bad("a time such as 90, 5:00 or 1:02:03")
            return seconds(raw)
        case "seek":
            sign = raw[0] if raw[0] in "+-" else ""
            n = seconds(raw[len(sign) :])
            if n is None:
                raise bad("a time such as 5:00, or +30 or -30 seconds from here")
            return sign, n
        case "rev":
            if not re.fullmatch(r"idle|[0-9a-f]{8}-\d{1,9}", raw):
                raise bad("the `rev` that `tv status` prints")
        case "enum":
            if raw not in spec["values"]:
                raise bad(" or ".join(spec["values"]))
        case "video" | "subs":
            word = IS_ADDRESS.match(raw) if kind == "video" else raw in ("auto", "embedded", "off")
            if not word:
                return Path(os.path.abspath(os.path.expanduser(raw)))
    return raw


# ---------- names that are not there ----------


def nearest(word: str, pool: Iterable[str]) -> str | None:
    return next(iter(difflib.get_close_matches(word, list(pool), 1, 0.6)), None)


def log_miss(code: str, token: str) -> None:
    """What people and agents guess wrong is worth knowing: a guess made often is a name worth having."""
    if os.environ.get("TV_MISS_LOG"):
        try:
            with open(os.environ["TV_MISS_LOG"], "a") as f:
                miss = {"code": code, "token": token, "version": TREE["version"]}
                f.write(json.dumps(miss) + "\n")
        except OSError:
            pass


def unknown_flag(name: str, path: str, known: dict, help_cmd: list[str]) -> Refusal:
    log_miss("unknown_flag", f"{path} {name}".strip())
    guess = nearest(name, known)
    problem = f"unknown flag {name[:80]}" + (f" for `tv {path}`" if path else "")
    hint = f"Did you mean {guess}?" if guess else "Flags: " + " ".join(known)
    return Refusal("unknown_flag", problem, hint, help_cmd)


def unknown_command(word: str, rest: list[str]) -> Refusal:
    log_miss("unknown_command", word)
    if word in TIPS:
        sign = SIGNS.get(word)
        if sign:
            far = rest[0] if rest and seconds(rest[0]) is not None else "30"
            rest = [sign + far, *rest[1:]]
        return Refusal(
            "unknown_command",
            f'tv has no "{word}" command; nothing was changed',
            f"The command is `tv {TIPS[word]}`.",
            [" ".join(["tv", TIPS[word], *map(shlex.quote, rest)])],
        )
    if Path(word).suffix.lower() in MIME or IS_ADDRESS.match(word):
        problem = "a video needs the `play` command; nothing was changed"
        fixed = " ".join(["tv play", *map(shlex.quote, [word, *rest])])
        return Refusal("unknown_command", problem, None, [fixed])
    names = [c["path"] for c in TREE["commands"]]
    guess = nearest(word, names)
    hint = f"Did you mean `tv {guess}`?" if guess else "Commands: " + ", ".join(names)
    return Refusal("unknown_command", f'unknown command "{word[:80]}"', hint, ["tv --help"])
