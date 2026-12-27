# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Where the `tv` command starts, and the only place that turns a refusal into an exit code."""

import json
import os
import signal
import sys
import traceback

from ..refusals import TRY_AGAIN, Refusal
from ..words import note
from . import commands, manual, parsing
from .grammar import TREE, describe, whole_tree


def entry() -> None:
    argv, code = sys.argv[1:], 0
    before_dashes = argv[: argv.index("--")] if "--" in argv else argv
    as_json = "--json" in before_dashes
    if argv[:1] not in (["__serve"], ["__remote"]):
        for s in (signal.SIGINT, signal.SIGTERM):
            signal.signal(s, interrupted)
    try:
        main(argv)
    except Refusal as r:
        print_refusal(r, as_json)
        code = r.exit
    except BrokenPipeError:
        pass  # whoever was reading has had enough
    except Exception as e:
        if os.environ.get("TV_DEBUG"):
            traceback.print_exc()
        problem, hint = (
            f"unexpected failure: {type(e).__name__}",
            "Set TV_DEBUG=1 to see the trace.",
        )
        fault = Refusal("internal", problem, hint, ["tv status"], changed="unknown")
        print_refusal(fault, as_json)
        code = fault.exit
    try:
        sys.stdout.flush()
    except BrokenPipeError:
        pass
    os._exit(code)  # the Cast library's threads would hold the process open


def interrupted(sig: int, _) -> None:
    note("tv: interrupted; the TV may have changed\n  next: tv status")
    os._exit(128 + sig)


def main(argv: list[str]) -> None:
    if len(argv) == 1 and argv[0] in INNER:
        return INNER[argv[0]]()
    if not argv:
        return commands.primer()
    cmd, opts, rest = parsing.parse(argv)
    as_json = opts.get("json")
    if opts.get("help"):
        if as_json:
            return print(json.dumps(describe(cmd) if cmd else whole_tree()))
        return print(manual.command_help(cmd) if cmd else manual.root_help())
    if opts.get("version"):
        about = {k: TREE[k] for k in ("name", "version", "contract")}
        return print(json.dumps(about) if as_json else f"tv {TREE['version']}")
    if not cmd:
        if as_json:
            try_this = ["tv status --json", "tv --help"]
            raise Refusal("missing_argument", "name a command", next=try_this)
        return commands.primer()
    arg = parsing.argument(cmd, rest)
    if cmd["path"] in commands.RUN:
        return commands.RUN[cmd["path"]](opts, arg)
    return commands.run_change(cmd["path"], opts, arg)


# ---------- the words that are not for people: how this program and its app start its own parts ----------
# Each part is most of a program that no other command needs, so it is loaded here and not above.


def keep_one_video() -> None:
    from ..cast import keeper

    keeper.keep(json.load(sys.stdin))


def run_service() -> None:
    # The remote's library reads OpenSSL's settings from Homebrew's folder. Where that is on an external disk, macOS
    # stops a new app there to ask, and everything stands still until someone answers. We need none of those settings.
    os.environ.setdefault("OPENSSL_CONF", "/dev/null")
    from ..service import server

    server.run()


def press(button: str) -> None:
    from ..service import client

    print(client.press("/api/" + button))


def door() -> None:
    """For the Mac app, whose browser asks the service for work."""
    from .. import settings

    print(json.dumps({"port": settings.port(), "key": settings.key()}))


INNER = {
    "__door": door,
    "__serve": keep_one_video,
    "__remote": run_service,
    "__send": lambda: press("send"),
    "__mirror": lambda: press("mirror"),
}


def print_refusal(r: Refusal, as_json: bool) -> None:
    if as_json:
        error = {
            "code": r.code,
            "message": r.message,
            "retryable": r.exit == TRY_AGAIN,
            "changed": r.changed,
        }
        if r.hint:
            error["hint"] = r.hint
        error["next"] = r.next
        note(json.dumps({"error": error}, ensure_ascii=False))
        return
    note(f"tv: {r.message}")
    if r.hint:
        note(f"  {r.hint}")
    for command in r.next:
        note(f"  next: {command}")
