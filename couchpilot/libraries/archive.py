# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Old films from the Internet Archive, which anyone may watch."""

import re
import time
from urllib.parse import quote, urlencode

from ..catalogue import covers
from ..refusals import Refusal
from ..words import UNSAFE
from .common import is_ref
from .request import NAME, ask

SEARCH = "https://archive.org/advancedsearch.php?"
YEARS = 95  # after the year it came out, a film is free in the United States
# Later films whose copyright is known to have lapsed there.
LATER = [
    ("Night of the Living Dead", 1968),
    ("Charade", 1963),
    ("His Girl Friday", 1940),
    ("House on Haunted Hill", 1959),
    ("The Little Shop of Horrors", 1960),
    ("Carnival of Souls", 1962),
    ("The Last Man on Earth", 1964),
    ("Detour", 1945),
    ("D.O.A.", 1950),
    ("Royal Wedding", 1951),
]
FORMATS = ["512Kb MPEG4", "h.264 IA", "h.264"]  # the best is last

titles: dict[str, str] = {}  # of what has been listed, tidier than the film's own page has them


class Archive:
    """Its own labels cannot be trusted (new studio films carry "public domain" there), so this goes by age, which the
    law does too, and by the short list above."""

    name = "Internet Archive"

    def films(self, words: str, count: int) -> list[dict]:
        free = time.localtime().tm_year - YEARS - 1
        later = " OR ".join(f'(title:"{title}" AND year:{year})' for title, year in LATER)
        old = f"(licenseurl:*publicdomain* AND year:[1888 TO {free}])"
        find = f"collection:feature_films AND format:h.264 AND ({old} OR {later})"
        query = [
            ("q", find + (f" AND title:({words})" if words else "")),
            *(("fl[]", field) for field in ("identifier", "title", "year")),
            ("sort[]", "downloads desc"),
            ("rows", count),
            ("output", "json"),
        ]
        films, had = [], set()
        for d in ask(SEARCH + urlencode(query), timeout=12)["response"]["docs"]:
            title = tidy(str(d["title"]))
            same = re.sub(r"^the |\W+", "", title.casefold())
            ref = "archive:" + d["identifier"]
            if not is_ref(ref) or same in had:
                continue
            had.add(same)
            titles[ref] = title
            cover = f"https://archive.org/services/img/{quote(d['identifier'])}"
            films.append(
                {
                    "ref": ref,
                    "title": title,
                    "about": f"{d.get('year', '')}, film",
                    "kind": "movie",
                    "from": self.name,
                    "position": 0,
                    "duration": 0,
                    "art": covers.name_for(cover, {}),
                }
            )
        return films

    def search(self, words: str) -> list[dict]:
        return self.films(" ".join(re.findall(r"\w+", words)), 6)

    def shelf(self) -> tuple[list[dict], list[dict]]:
        return [], self.films("", 24)

    def stream(self, id_: str) -> dict:
        found = ask(f"https://archive.org/metadata/{quote(id_)}", timeout=12)
        playable = [
            f
            for f in found.get("files") or []
            if f.get("format") in FORMATS and f["name"].lower().endswith((".mp4", ".m4v"))
        ]
        if not playable:
            raise Refusal("not_found", "No TV-compatible version available on Internet Archive")
        file = max(playable, key=lambda f: (FORMATS.index(f["format"]), int(f.get("height") or 0)))
        ref, length = f"archive:{id_}", file.get("length") or "0"
        own = UNSAFE.sub("", str(found["metadata"].get("title") or id_))[:80]
        return {
            "ref": ref,
            "title": titles.get(ref) or own,
            "duration": int(float(length)) if re.fullmatch(r"[\d.]+", length) else None,
            "position": 0,
            "url": f"https://archive.org/download/{quote(id_)}/{quote(file['name'])}",
            "headers": {"User-Agent": NAME},
            "words": None,
        }

    def progress(self, *_) -> None:
        pass  # it keeps no account of who watched what


def tidy(title: str) -> str:
    """Without the year or the remarks that people put after it."""
    title = re.sub(r"\s*[\[(]?(19|18)\d\d[\])]?\s*$", "", title)
    return re.sub(r"\s*\([^)]*\)$", "", UNSAFE.sub("", title)[:80].strip())
