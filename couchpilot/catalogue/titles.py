# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Films and shows by name, from three open catalogues that need no account."""

import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from typing import Any, NamedTuple
from urllib.parse import quote

from . import covers, web, wikipedia

ANILIST = "https://graphql.anilist.co"
TVMAZE = "https://api.tvmaze.com/search/shows?q="
ANIME = (
    "query($s:String){Page(perPage:6){media(search:$s,type:ANIME,isAdult:false){title{romaji english}"
    "seasonYear format episodes popularity coverImage{large}}}}"
)
OURS_TO_ASK = re.compile(r"https?://([\w-]+\.)*(anilist\.co|tvmaze\.com|wikipedia\.org)/")
KEPT = 300

found_before: dict[str, list[dict]] = {}  # answers already had


class Hit(NamedTuple):
    """One catalogue's answer, before the three are put together."""

    title: str
    about: list[Any]  # the year, then what it is
    art: str | None
    liked: float  # how well known it is, roughly on one scale
    also_called: str | None = None


def titles(words: str) -> list[dict]:
    """What the words could mean, best match first: [{title, about, art}]."""
    if len(words) < 2:
        return []
    q = words.casefold()
    if q in found_before:
        return found_before[q]
    missed = []

    def quiet(catalogue) -> list[Hit]:
        try:
            return catalogue(words)
        except Exception:
            missed.append(catalogue)
            return []

    with ThreadPoolExecutor(3) as pool:
        hits = [hit for some in pool.map(quiet, (anime, shows, films)) for hit in some]
    hits.sort(key=lambda hit: -nearness(hit, q) - min(hit.liked, 40))
    out, had = [], set()
    for hit in hits:
        about = ", ".join(str(x) for x in hit.about if x)
        same = (hit.title.casefold(), about[:4])
        if same in had:
            continue  # two catalogues, one film
        had.add(same)
        known = hit.art and OURS_TO_ASK.match(hit.art)
        art = covers.name_for(hit.art) if hit.art and known else None
        out.append({"title": hit.title, "about": about, "art": art})
    if not missed:  # an answer with a hole in it is not kept
        found_before[q] = out[:10]
        for old in list(found_before)[:-KEPT]:
            found_before.pop(old, None)
    return out[:10]


def nearness(hit: Hit, q: str) -> float:
    def near(name: str) -> float:
        name = name.casefold()
        if name == q:
            return 100
        if name.startswith(q):
            return 70
        return 45 if q in name else 40 * SequenceMatcher(None, name, q).ratio()

    return max(near(name) for name in (hit.title, hit.also_called) if name)


def anime(words: str) -> list[Hit]:
    r = web.answer(ANILIST, {"query": ANIME, "variables": {"s": words}}, timeout=5)
    return [
        Hit(
            m["title"]["english"] or m["title"]["romaji"],
            [m["seasonYear"], kind_of(m)],
            m["coverImage"]["large"],
            (m["popularity"] or 0) / 3000,
            m["title"]["romaji"],
        )
        for m in r["data"]["Page"]["media"]
    ]


def kind_of(anime: dict) -> str:
    return "anime film" if anime["format"] == "MOVIE" else "anime"


def shows(words: str) -> list[Hit]:
    hits = []
    for found in web.answer(TVMAZE + quote(words), timeout=5):
        show = found["show"]
        if show["type"] == "Animation" and show["language"] == "Japanese":
            continue  # the anime catalogue knows it better
        year = (show["premiered"] or "")[:4]
        art = (show["image"] or {}).get("medium")
        hits.append(Hit(show["name"], [year, "series"], art, (show["weight"] or 0) / 2))
    return hits[:6]


def films(words: str) -> list[Hit]:
    hits = []
    for n, page in enumerate(wikipedia.ask(wikipedia.SEARCH + quote(words))["pages"]):
        about = page["description"] or ""
        if not re.search(r"\bfilm\b", about) or "film series" in about:
            continue
        year = re.search(r"\b(?:19|20)\d\d\b", about)
        title = re.sub(r" \(.*film\)$", "", page["title"])
        poster = wikipedia.SUMMARY + quote(page["key"], safe="")
        hits.append(Hit(title, [year[0] if year else "", "film"], poster, 40 - 3 * n))
    return hits


# ---------- a cover for something known by its name only ----------


def poster(title: str, about: str = "") -> str | None:
    """Our name for a cover, found in these catalogues, or None. Spudnik gives a title and never an address: loading one
    could carry off what he has read."""
    full = re.split(r"[(\[]| - |,? season |,? episode ", title, flags=re.I)[0].strip()
    year = re.search(r"\b(?:19|20)\d\d\b", f"{title[len(full) :]} {about}")
    for name in dict.fromkeys((full, full.split(":")[0].strip())):
        for hit in titles(name):
            right = same_work(hit, name, year and year[0], whole=name == full)
            if hit["art"] and right and covers.art(hit["art"]):
                return hit["art"]
    return None


def same_work(found: dict, name: str, year: str | None, whole: bool = True) -> bool:
    """Is this catalogue entry the very thing meant? No cover is better than somebody else's. `whole`: `name` is all of
    the title; the part before a colon is enough for a show, but "Dune" is not "Dune: Part Two"."""
    if not bare(name) or bare(found["title"]) != bare(name):
        return False
    began = re.match(r"\d{4}", found["about"])
    series = re.search(r"series|anime$", found["about"])
    if not year:
        return bool(whole or series)
    if not began:
        return False
    off = int(year) - int(began[0])
    return -1 <= off <= (60 if series else 1)  # a later year can be a later season


NAMES = (
    "query($q:String){Page(perPage:4){media(search:$q,type:ANIME){title{romaji english} synonyms}}}"
)


def other_names(words: str) -> list[str]:
    """What else a title is called, for an anime: in Japanese letters like ours, and in English. Nothing when it is not
    sure which one is meant, or the catalogue does not answer."""
    wanted = bare(words)
    try:
        said = web.answer(ANILIST, {"query": NAMES, "variables": {"q": words}}, timeout=4)
        shows = said["data"]["Page"]["media"]
        for show in shows:
            main = [n for n in (show["title"]["romaji"], show["title"]["english"]) if n]
            if wanted in {bare(n) for n in [*main, *(show.get("synonyms") or [])]}:
                return [n for n in main if bare(n) != wanted]
        near = shows[0]["title"] if shows else {}
        told = [n for n in (near.get("romaji"), near.get("english")) if n]
        # Only the beginning of a name will do: a short word is somewhere in many.
        sure = len(wanted) >= 6 and any(f"{bare(n)} ".startswith(f"{wanted} ") for n in told)
        return told if sure else []
    except (OSError, ValueError, KeyError, TypeError):
        return []


def bare(name: str) -> str:
    """Without accents, punctuation or a leading article: Amélie is Amelie, and The Grinch is Grinch."""
    letters = unicodedata.normalize("NFKD", name.casefold().replace("&", " and "))
    words = re.findall(r"\w+", "".join(c for c in letters if not unicodedata.combining(c)))
    return re.sub(r"^(the|a|an) ", "", " ".join(words))
