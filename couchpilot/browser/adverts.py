# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""No adverts in our own browser, so that the agent meets the page and not what lies on top of it.

The lists are other people's work, fetched from them once a day and never passed on: AdGuard's Base filter (which holds
EasyList), ABPVN and hostsVN for Vietnamese sites. Their lines are turned into rules for WebKit's own blocker. A line
that it cannot express is left out. Where a page's video needs what is blocked, hands.py opens it again without this.
"""

import hashlib
import json
import re
import subprocess
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .. import settings
from ..words import complain

LISTS = (
    "https://filters.adtidy.org/extension/safari/filters/2_optimized.txt",
    "https://raw.githubusercontent.com/abpvn/abpvn/master/filter/abpvn.txt",
    "https://raw.githubusercontent.com/bigdargon/hostsVN/master/hosts",
)
FRESH = 24 * 3600
MOST = 140_000  # rules; WebKit takes 150,000
TOGETHER = 150  # selectors in one rule

SITE = r"^[^:]+://+([^:/]+\.)?"  # a domain and all below it
KINDS = {
    "script": "script",
    "image": "image",
    "stylesheet": "style-sheet",
    "font": "font",
    "media": "media",
    "xmlhttprequest": "raw",
    "xhr": "raw",
    "subdocument": "document",
    "popup": "popup",
}
HARMLESS = {"important", "match-case", "~match-case", "all"}  # options that change nothing here
# What only a blocker with scripts of its own understands.
NOT_CSS = re.compile(
    r":(-abp-|contains|has-text|matches-|upward|xpath|nth-ancestor|remove|style|properties|if\(|if-not|min-text)"
    r"|\{|\[-ext-|^\+js|:is\(\)|^\^"
)
DOMAIN = re.compile(r"(\*\.)?([a-z0-9-]+\.)+[a-z0-9-]+")

Rule = dict[str, Any]


def pattern(text: str) -> str | None:
    """An address in the lists' own spelling, as the small kind of regular expression that WebKit takes."""
    if not text.isascii() or (text.startswith("/") and text.endswith("/") and len(text) > 1):
        return None
    start = end = ""
    if text.startswith("||"):
        start, text = SITE, text[2:]
    elif text.startswith("|"):
        start, text = "^", text[1:]
    if text.endswith("|"):
        end, text = "$", text[:-1]
    text = text.strip("*") if not start and not end else text.rstrip("*") if not end else text
    if len(text) < 4:
        return None
    bare = re.fullmatch(r"[a-z0-9.-]+\^?", text, re.I)
    if start == SITE and bare:
        return start + re.escape(text.rstrip("^")).replace(r"\-", "-") + "[:/]"
    if text.endswith("^"):  # the end of an address would do as well, which cannot be said
        text = text[:-1]
    out = ""
    for c in text:
        out += {"*": ".*", "^": "[^a-zA-Z0-9_.%-]"}.get(c) or (
            c if c.isalnum() or c in "-_/:=&%~,;@#!'\"<> " else "\\" + c
        )
    return start + out + end


def names(text: str, between: str) -> tuple[list[str], list[str]] | None:
    """(only on, not on) of a list of domains; nothing when one of them is not a plain domain."""
    on: list[str] = []
    off: list[str] = []
    for name in text.lower().split(between):
        bare = name.removeprefix("~")
        if not bare.isascii() or not DOMAIN.fullmatch(bare):
            return None
        (off if name.startswith("~") else on).append("*" + bare.removeprefix("*."))
    return on, off


def network(line: str) -> Rule | None:
    allowed = line.startswith("@@")
    line = line.removeprefix("@@")
    address, _, options = line.rpartition("$") if "$" in line else (line, "", "")
    if "$" in line and not re.fullmatch(r"[\w~,=|.*-]+", options):
        address, options = line, ""  # the sign was part of the address
    trigger: dict[str, Any] = {}
    kinds: set[str] = set()
    for option in filter(None, options.split(",")):
        name, _, value = option.partition("=")
        if name in ("third-party", "3p"):
            trigger["load-type"] = ["third-party"]
        elif name in ("~third-party", "1p", "first-party"):
            trigger["load-type"] = ["first-party"]
        elif name in KINDS:
            kinds.add(KINDS[name])
        elif name == "domain":
            where = names(value, "|")
            if not where:
                return None
            on, off = where
            if on:
                trigger["if-domain"] = on
            elif off:
                trigger["unless-domain"] = off
        elif name not in HARMLESS:
            return None
    found = pattern(address) if address else ".*" if allowed and trigger.get("if-domain") else None
    if not found:
        return None
    if kinds:
        trigger["resource-type"] = sorted(kinds)
    return {
        "trigger": {"url-filter": found, **trigger},
        "action": {"type": "ignore-previous-rules" if allowed else "block"},
    }


def hide(selectors: Iterable[str], **where: Any) -> Rule:
    return {
        "trigger": {"url-filter": ".*", **where},
        "action": {"type": "css-display-none", "selector": ", ".join(selectors)},
    }


def rules(texts: Iterable[str]) -> list[Rule]:
    blocked: list[Rule] = []
    let_through: list[Rule] = []
    everywhere: dict[str, None] = {}
    by_place: dict[tuple[tuple[str, ...], tuple[str, ...]], list[str]] = {}
    spared: dict[str, list[str]] = {}  # selector: where it hides something people want
    hosts: dict[str, None] = {}
    for line in (raw.strip() for text in texts for raw in text.splitlines()):
        if not line or (line[0] in "!#[" and not line.startswith(("##", "#@#"))):
            continue
        if m := re.fullmatch(r"(?:0\.0\.0\.0|127\.0\.0\.1)\s+(\S+).*", line):
            if DOMAIN.fullmatch(m[1]):
                hosts[m[1]] = None
            continue
        if m := re.fullmatch(r"([^#$]*)(##|#@#)([^#].*|#.*)", line):
            where = names(m[1], ",") if m[1] else ([], [])
            if not where or NOT_CSS.search(m[3]) or not m[3].isascii():
                continue
            if m[2] == "#@#":
                spared.setdefault(m[3], []).extend(where[0])
            elif m[1]:
                by_place.setdefault((tuple(where[0]), tuple(where[1])), []).append(m[3])
            else:
                everywhere[m[3]] = None
            continue
        if re.search(r"#[@%$?]*#|\$\$|\$@\$", line):
            continue  # scripts and styles of other blockers
        if rule := network(line):
            (let_through if line.startswith("@@") else blocked).append(rule)
    blocked += [
        {
            "trigger": {"url-filter": SITE + re.escape(h).replace(r"\-", "-") + "[:/]"},
            "action": {"type": "block"},
        }
        for h in hosts
    ]
    plain = [s for s in everywhere if s not in spared]
    hidden = [hide(plain[i : i + TOGETHER]) for i in range(0, len(plain), TOGETHER)]
    hidden += [hide([s], **{"unless-domain": spared[s]}) for s in everywhere if spared.get(s)]
    for (on, off), selectors in by_place.items():
        place = {"if-domain": list(on)} if on else {"unless-domain": list(off)}
        hidden += [hide(selectors[i : i + 40], **place) for i in range(0, len(selectors), 40)]
    # A check that a person is visiting is never in the way of adverts, only of the person.
    let_through.append(
        {
            "trigger": {"url-filter": r"^[^:]+://+challenges\.cloudflare\.com[:/]"},
            "action": {"type": "ignore-previous-rules"},
        }
    )
    room = MOST - len(let_through)
    return (hidden + blocked)[:room] + let_through


def folder() -> Path:
    place = settings.state_dir() / "adverts"
    place.mkdir(exist_ok=True)
    return place


def fetch(url: str) -> str:
    """The list as it is today, or the last one we had."""
    kept = folder() / (hashlib.sha256(url.encode()).hexdigest()[:12] + ".txt")
    get = [
        "/usr/bin/curl",
        "-fsSL",
        "--proto",
        "=https",
        "--compressed",
        "-m",
        "60",
        "-z",
        str(kept),
        "-o",
        f"{kept}.new",
        url,
    ]
    subprocess.run(get, capture_output=True)
    new = Path(f"{kept}.new")
    if new.exists() and new.stat().st_size > 10_000:
        new.replace(kept)
    return kept.read_text(errors="replace") if kept.exists() else ""


class Adverts:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.tried = 0.0

    def file(self) -> str | None:
        """The rules for our browser, if there are any yet. They are renewed behind the back of whoever asks."""
        now = max(folder().glob("rules-*.json"), key=lambda p: p.stat().st_mtime, default=None)
        old = not now or time.time() - now.stat().st_mtime > FRESH
        if old and time.time() - self.tried > 3600 and not settings.stand_in():
            self.tried = time.time()
            threading.Thread(target=self.renew, daemon=True).start()
        return str(now) if now else None

    def renew(self) -> None:
        with self.lock:
            try:
                made = json.dumps(rules(fetch(url) for url in LISTS), separators=(",", ":"))
                if len(made) < 100_000:
                    return  # nothing arrived, so what we had stays
                name = f"rules-{hashlib.sha256(made.encode()).hexdigest()[:16]}.json"
                half = folder() / f"{name}.tmp"
                half.write_text(made)
                half.replace(folder() / name)
                for other in folder().glob("rules-*.json"):
                    if other.name != name:
                        other.unlink()
            except OSError as e:
                complain("adverts", str(e))
