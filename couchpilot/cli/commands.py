# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What each command does and prints: words for a person, or with --json one object for a program."""

import json
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import settings
from ..cast import devices, player
from ..refusals import Refusal
from ..service import client
from ..videos import files, progress
from ..words import clock, note
from .grammar import TREE


def print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False))


def run_change(name: str, opts: dict, arg: Any) -> None:
    result = player.change(name, opts, arg)
    if opts.get("json"):
        return print_json(result)
    if opts.get("dry-run"):
        note("dry run: nothing was changed")
    after = result["tv"]
    at = "" if after["position"] is None else clock(after["position"])
    shown = {"volume": f"volume {after['volume']}", "subs": f"subs {arg}"}
    print(result["effect"], shown.get(name, after["state"]), at, after["title"] or "", sep="\t")
    if result.get("continued") and after["file"]:
        again = f"tv play {shlex.quote(after['file'])} --at 0"
        note(f"continued where it stopped. From the start: {again}")
    if "undo" in result:
        note(f"undo: {result['undo']}")


def run_devices(opts: dict, _: Any = None) -> None:
    found = devices.devices()
    if opts.get("json"):
        return print_json({"items": found, "next": None, "total": len(found)})
    for d in found:
        print(d["name"], d["model"], "yes" if d["chosen"] else "no", sep="\t")
    if not found:
        note("no TV found. Turn it on, and check it is on the same Wi-Fi as this Mac.")
    elif not any(d["chosen"] for d in found):
        note(f"pick one: tv choose {shlex.quote(found[0]['name'])}")


def run_choose(opts: dict, name: str) -> None:
    dry = bool(opts.get("dry-run"))
    effect = devices.choose(name, dry)
    if opts.get("json"):
        done = {"effect": effect, "device": {"name": name}}
        return print_json(done | ({"dry_run": True} if dry else {}))
    if dry:
        note("dry run: nothing was changed")
    print(effect, name, sep="\t")


def run_remote(opts: dict, _: Any = None) -> None:
    links = client.addresses()
    if opts.get("json"):
        return print_json(links)
    for key, value in links.items():
        print(f"{key}: {str(value).lower() if isinstance(value, bool) else value}")
    if not links["running"]:
        note("the remote page is not running; start it: " + client.START)


def run_status(opts: dict, _: Any = None) -> None:
    tv = devices.connect()
    now = player.view(tv)
    tv.close()
    if opts.get("json"):
        return print_json(now)
    for key, value in now.items():
        if value is not None:
            print(f"{key}: {clock(value) if key in ('position', 'duration') else value}")  # type: ignore[arg-type]


FIELDS = ["file", "size_mb", "modified", "watched_to"]


def run_list(opts: dict, _: Any = None) -> None:
    match = opts.get("match", "").casefold()
    every = [v for v in files.videos() if match in Path(v["file"]).name.casefold()]
    start = 0
    if "after" in opts:
        found = next((i for i, v in enumerate(every) if v["file"] == opts["after"]), None)
        if found is None:
            raise Refusal(
                "invalid_value",
                "--after is not a file in this list",
                "Use the `next` value of the page before.",
                ["tv list"],
            )
        start = found + 1
    limit, fields = opts.get("limit", 20), opts.get("fields", FIELDS)
    page, more = every[start : start + limit], start + limit < len(every)
    left = progress.positions()
    items = []
    for v in page:
        row = {**v, "watched_to": left.get(v["file"], {}).get("position")}
        items.append({field: row[field] for field in fields})
    if opts.get("json"):
        last = page[-1]["file"] if more else None
        print_json({"items": items, "next": last, "total": len(every)})
    else:
        for item in items:
            print(*(cell(field, value) for field, value in item.items()), sep="\t")
    if more:
        again = same_flags(opts)
        after = shlex.quote(page[-1]["file"])
        note(
            f"showing {len(page)} of {len(every)}. More: tv list --limit {limit} --after {after}{again}"
            f"    All: tv list --limit {len(every)}{again}"
        )
    elif not every:
        note(f"no videos found in {settings.env('TV_DIRS')}")
    elif not opts.get("json") and "file" in fields and start == 0:
        note("play one: tv play <file>")


def cell(field: str, value: Any) -> str:
    if value is None:
        return ""
    return clock(value) if field == "watched_to" else str(value)


def same_flags(opts: dict) -> str:
    """The flags of this list, for the command that shows the next page of it."""
    again = f" --match {shlex.quote(opts['match'])}" if "match" in opts else ""
    again += f" --fields {','.join(opts['fields'])}" if "fields" in opts else ""
    return again + (" --json" if opts.get("json") else "")


def primer() -> None:
    """`tv` alone: what is on, and where to start."""
    try:
        tv = devices.connect(4)
        s = player.view(tv)
        tv.close()
        state = "on" if s["state"] == "other_app" else s["state"]
        now = (
            "nothing is playing" if s["state"] == "idle" else f"{s['title'] or s['app']} is {state}"
        )
    except Refusal as r:
        now = r.message
    print(f"tv: {TREE['summary']} Now: {now}.\n\nStart with:")
    print(*(f"  {line}" for line in TREE["start"]), sep="\n")
    print("\nEvery command: tv --help")


# Any other command changes what is on the TV, by way of run_change.
RUN: dict[str, Callable[[dict, Any], None]] = {
    "list": run_list,
    "status": run_status,
    "remote": run_remote,
    "devices": run_devices,
    "choose": run_choose,
}
