# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Which file is the next episode."""

import re
from pathlib import Path

from .files import MIME

NUMBERED = re.compile(r"(.*?)s(\d{1,2})[ ._-]?e(\d{1,3})(?!\d)", re.I)  # Show.S01E02.The Two.mkv


def next_episode(file: Path) -> Path | None:
    """The same name with one number one higher, the rightmost such number first; or S02E01 after the last of S01."""
    try:
        near = sorted(
            p
            for p in file.parent.iterdir()
            if p.suffix.lower() in MIME and p != file and not p.name.startswith(".")
        )
    except OSError:
        return None
    mine = NUMBERED.match(file.name)
    return by_season(mine, near) if mine else by_number(file, near)


def by_season(mine: re.Match, near: list[Path]) -> Path | None:
    def show(m: re.Match) -> str:
        return re.sub(r"\W|_", "", m[1]).casefold()

    rest = {}
    for p in near:
        m = NUMBERED.match(p.name)
        if m and show(m) == show(mine):
            rest[int(m[2]), int(m[3])] = p
    season, episode = int(mine[2]), int(mine[3])
    return rest.get((season, episode + 1)) or rest.get((season + 1, 1))


def by_number(file: Path, near: list[Path]) -> Path | None:
    def split(p: Path) -> list[str]:
        return [part.casefold() for part in re.split(r"(\d+)", p.stem)]  # numbers at the odd places

    here = split(file)
    for i in range(len(here) - 2, 0, -2):
        if int(here[i]) >= 1000:
            continue  # a year or a camera's counter, not an episode
        for p in near:
            there = split(p)
            if len(there) != len(here) or int(there[i]) != int(here[i]) + 1:
                continue
            if all(j == i or there[j] == here[j] for j in range(len(here))):
                return p
    return None
