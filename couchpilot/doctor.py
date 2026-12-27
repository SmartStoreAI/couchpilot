# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What the couch agent has for when something breaks: a look at every link in the chain, and the repairs that are
safe."""

import os
import plistlib
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime
from urllib.parse import urlsplit

from . import journal, net, settings, store
from .cast import streams
from .libraries import connected
from .libraries.common import is_ref
from .refusals import Refusal
from .videos import progress
from .words import UNSAFE, clock

REPAIRS = {
    "carry_on": "open the last video again where it stopped",
    "restart_player": "close the TV's player, then carry on",
    "reconnect": "connect to the TV afresh",
    "open_chrome": "wake Chrome on the Mac",
    "restart_chrome": "quit and reopen Chrome (asks first)",
    "restart_app": "restart CouchPilot itself; the video goes on",
    "restart_tv": "restart the TV (asks first), about a minute",
}
LOW_MEMORY = 250  # MB; below this the TV starts closing players


def mac_locked() -> bool:
    ask = ["/usr/sbin/ioreg", "-n", "Root", "-d1", "-a"]
    try:
        root = plistlib.loads(subprocess.run(ask, capture_output=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired, plistlib.InvalidFileException):
        return False
    return any(user.get("CGSSessionScreenIsLocked") for user in root.get("IOConsoleUsers") or [])


def last_video(couch) -> dict | None:
    """What was on: from the break the app noticed, or else the last thing it started."""
    if couch.broke:
        return couch.broke
    started = store.read("current.json", {})
    video = started.get("page") or started.get("file")
    if not video:
        return None
    return {
        "title": started.get("title"),
        "page": started.get("page"),
        "file": started.get("file"),
        "position": progress.positions().get(video, {}).get("position"),
    }


# ---------- the checkup ----------


def checkup(couch) -> str:
    last = last_video(couch)
    parts: dict[str, Callable[[], str]] = {
        "TV": lambda: check_tv(couch),
        "App in front on the TV": lambda: check_front(couch),
        "TV memory": lambda: check_memory(couch),
        "Last video": lambda: check_video(last),
        "The site": lambda: check_site(couch, last),
        "Browser": lambda: check_browser(couch),
        "Next episodes": lambda: check_ahead(couch, last),
        "Mac": check_mac,
    }
    out = [f"Now: {datetime.now():%m-%d %H:%M:%S}"]
    for name, check in parts.items():
        try:
            out.append(f"{name}: {check()}")
        except Refusal as r:
            out.append(f"{name}: PROBLEM. {r.message}. {r.hint or ''}")
        except Exception as e:
            out.append(f"{name}: could not be checked ({type(e).__name__})")
    out += ["", "What happened lately, oldest first:"]
    return "\n".join(out + (journal.recent() or ["nothing noted yet"]))


def check_tv(couch) -> str:
    tv = couch.link.get()
    out = f"connected at {getattr(tv, 'host', 'a stand-in')}; {couch.context()}"
    if not getattr(tv, "cc", None):
        return out
    said = tv.mc.status
    return out + f"; its player last said {said.player_state}, reason {said.idle_reason}"


def check_front(couch) -> str:
    name, title = couch.app_on_screen()
    return name + (f", playing {title}" if title else "")


def check_memory(couch) -> str:
    said = re.search(r"MemAvailable:\s+(\d+)", couch.shell("cat /proc/meminfo"))
    assert said
    free = int(said[1]) // 1024
    low = ". LOW: the TV closes players when it runs out; restart_tv helps"
    return f"{free} MB free" + (low if free < LOW_MEMORY else "")


def check_video(last: dict | None) -> str:
    if not last:
        return "nothing was started from here"
    at = f" stopped at {clock(last['position'])}" if last.get("position") else ""
    return f'"{last["title"]}"{at}' + (f"; {last['why']}" if last.get("why") else "")


def check_site(couch, last: dict | None) -> str:
    page = last and last.get("page")
    if not page:
        return "not a web video"
    began, site = time.time(), urlsplit(page).hostname

    def took() -> str:
        return f"{time.time() - began:.1f} s"

    if page in couch.playback.streams:
        stream, _ = couch.playback.streams[page]
        found = streams.inspect_stream(stream["url"], stream["headers"])
        long = clock(found["duration"])
        return f"{site} still gives the video ({took()}, {long} long), so carry_on works without a browser"
    if is_ref(page):
        connected.stream(page)
        return f"the library still gives the video ({took()}), so carry_on works"
    with net.fetch(page, {"User-Agent": "Mozilla/5.0"}, site) as r:
        return (
            f"{site} answers (HTTP {r.status}, {took()}); "
            "the video itself has to be opened in the browser"
        )


def check_browser(couch) -> str:
    if couch.bridge.own.answers(45):
        browser = "CouchPilot's own browser answers"
    elif couch.bridge.chrome.answers(45):
        browser = "the CouchPilot TV extension answers in Chrome"
    else:
        browser = "PROBLEM. no browser is answering; try open_chrome"
    if mac_locked():
        return browser + "; the Mac is LOCKED, which holds back players on some sites"
    return browser + "; the Mac is unlocked"


def check_ahead(couch, last: dict | None) -> str:
    ready = couch.playback.prepared(last.get("page")) if last else 0
    return f"{ready} prepared" + (
        "" if ready else ", so the next one needs the browser at that moment"
    )


def check_mac() -> str:
    free = shutil.disk_usage("/").free // 10**9
    load, cores = os.getloadavg()[0], os.cpu_count()
    return f"load {load:.1f} on {cores} cores, {free} GB free on disk"


# ---------- the repairs ----------


def repair(couch, what: str) -> str:
    if what not in REPAIRS:
        raise Refusal("invalid_value", "Unknown repair action")
    journal.event("repair", what)
    match what:
        case "carry_on":
            return carry_on(couch)
        case "restart_player":
            couch.link.get().do("stop")
            time.sleep(3)
            return carry_on(couch)
        case "reconnect":
            return reconnect(couch)
        case "restart_app":
            # Its own process, and only that: the program that started it starts it again within seconds.
            threading.Timer(6, os._exit, (0,)).start()
            return (
                "CouchPilot restarts in a few seconds. Tell them the page comes back by itself, "
                "and stop here."
            )
        case "restart_tv":
            ask_first(couch, "Restart the TV?")
            couch.reboot()
            return "The TV is restarting. It takes about a minute; then use carry_on."
        case "restart_chrome":
            ask_first(couch, "Quit and reopen Chrome on the Mac?")
            quit_ = 'tell application "Google Chrome" to quit'
            r = subprocess.run(["/usr/bin/osascript", "-e", quit_], capture_output=True, timeout=30)
            if r.returncode:
                where = "On the Mac: System Settings → Privacy & Security → Automation → CouchPilot → Google Chrome."
                raise Refusal("app_failed", "CouchPilot may not quit Chrome", where)
            time.sleep(3)
            couch.bridge.chrome.seen = 0
    return open_chrome(couch)


def carry_on(couch) -> str:
    last = last_video(couch)
    if not last:
        raise Refusal("nothing_playing", "Nothing to resume")
    done = couch.playback.start(
        last["title"], last.get("page"), last.get("file"), at=last.get("position")
    )
    return "Playing again: " + couch.context(done["tv"])


def reconnect(couch) -> str:
    old, couch.link.tv = couch.link.tv, None
    try:
        if old:
            old.close()
    except Exception:
        pass  # it was broken, which is why we are here
    couch.link.get()
    return "Connected again: " + couch.context()


def ask_first(couch, question: str) -> None:
    couch.must_agree(question)


def open_chrome(couch) -> str:
    open_ = ["/usr/bin/open", "-g", "-a", "Google Chrome"]
    subprocess.run(open_, capture_output=True, timeout=15)
    end = time.time() + 40
    while time.time() < end:
        if couch.bridge.chrome.answers(30):
            return "Chrome answers."
        time.sleep(0.5)
    problem = "Chrome still isn't responding"
    raise Refusal("browser_away", problem, "Open Chrome manually on your Mac.")


def report(couch, problem: str) -> str:
    """A note for whoever maintains the app, with the facts beside it."""
    folder = settings.state_dir() / "reports"
    folder.mkdir(exist_ok=True)
    path = folder / f"{datetime.now():%Y-%m-%d-%H%M%S}.md"
    events = "\n".join(journal.recent(120))
    path.write_text(
        f"# {UNSAFE.sub(' ', problem)[:1500]}\n\n"
        "Written by the couch agent. What follows is what the app itself measured.\n\n"
        f"```\n{checkup(couch)}\n\n{events}\n```\n"
    )
    return f"Kept for the maintainer in {path}"
