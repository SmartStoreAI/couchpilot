# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What is good in anime now, as AniList's members have it."""

import time
from datetime import datetime

from ..control.apps import PAID, services
from ..libraries.request import ask
from . import covers
from .titles import ANILIST, kind_of

FRESH = 6 * 3600
SEASONS = ("WINTER", "SPRING", "SUMMER", "FALL")
QUERY = """query($s:MediaSeason,$y:Int){
now:Page(perPage:18){media(type:ANIME,season:$s,seasonYear:$y,sort:POPULARITY_DESC,isAdult:false){...c}}
week:Page(perPage:18){media(type:ANIME,sort:TRENDING_DESC,isAdult:false){...c}}
best:Page(perPage:24){media(type:ANIME,sort:SCORE_DESC,isAdult:false,format_in:[TV,MOVIE]){...c}}}
fragment c on Media{title{romaji english} seasonYear format averageScore coverImage{large}
externalLinks{site type isDisabled}}"""
# Where it can be watched, by AniList's name for the service and ours.
SITES = {
    "Crunchyroll": "Crunchyroll",
    "Netflix": "Netflix",
    "Hulu": "Hulu",
    "HIDIVE": "HIDIVE",
    "Tubi TV": "Tubi",
    "Disney Plus": "Disney+",
    "Amazon Prime Video": "Prime Video",
    "Max": "Max",
}

last: tuple[float, list[dict]] = (0, [])  # when it was asked, and the answer


def rows() -> list[dict]:
    """This season, this week, and of all time. Each with where to watch it, of the services they pay for."""
    have = services()

    def theirs(service: str) -> bool:
        return have is None or service not in PAID or service in have

    return [
        {
            **row,
            "items": [
                {**item, "where": [w for w in item["where"] if theirs(w)][:2]}
                for item in row["items"]
            ],
        }
        for row in everything()
    ]


def everything() -> list[dict]:
    global last
    asked, known = last
    if time.time() - asked < FRESH:
        return known
    now = datetime.now()
    season = SEASONS[(now.month - 1) // 3]
    body = {"query": QUERY, "variables": {"s": season, "y": now.year}}
    found = ask(ANILIST, body=body)["data"]
    names = {
        "now": f"Anime This {season.title()}",
        "week": "Anime Everyone Is Watching",
        "best": "The Best Anime There Is",
    }
    known = [
        {"name": name, "items": [item(m) for m in found[part]["media"]]}
        for part, name in names.items()
    ]
    last = (time.time(), known)
    return known


def item(anime: dict) -> dict:
    links = [
        link["site"]
        for link in anime["externalLinks"] or []
        if link["type"] == "STREAMING" and not link["isDisabled"]
    ]
    return {
        "title": anime["title"]["english"] or anime["title"]["romaji"],
        "about": ", ".join(str(x) for x in (anime["seasonYear"], kind_of(anime)) if x),
        "where": list(dict.fromkeys(SITES[site] for site in links if site in SITES)),
        "score": anime["averageScore"],
        "art": covers.name_for(anime["coverImage"]["large"]),
    }
