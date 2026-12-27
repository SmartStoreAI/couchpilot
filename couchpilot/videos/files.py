# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The video files on this Mac."""

import os
import pwd
import shlex
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from .. import settings
from ..refusals import Refusal
from . import progress

MIME = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/mp4",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".ts": "video/mp2t",
    ".m2ts": "video/mp2t",
    ".avi": "video/x-msvideo",
}
# Folders to a person, but a program's own business inside.
BUNDLES = (".photoslibrary", ".app", ".bundle", ".fcpbundle", ".imovielibrary")
DEEP = 4  # folders below the first: enough for Downloads; raise it if a library nests deeper
PATIENCE = 3  # seconds for all folders together
SCRAP_MB = 2  # smaller ones are scraps of web pages and chats

looking: set[str] = set()  # folders being looked through this moment


def is_typescript(file: Path) -> bool:
    """.ts is also TypeScript; an MPEG transport stream always starts with byte 0x47."""
    if file.suffix.lower() != ".ts":
        return False
    with open(file, "rb") as f:
        return f.read(1) != b"\x47"


def video_folders() -> list[Path]:
    """Where to look. A shell can be given another home than the login's, whose Desktop is the one on the screen."""
    login = pwd.getpwuid(os.getuid()).pw_dir
    folders: dict[str, Path] = {}
    for name in (settings.env("TV_DIRS") or "").split(":"):
        places = [Path(name).expanduser()]
        if name.startswith("~/") and not os.environ.get("TV_DIRS"):
            places.append(Path(login, name[2:]))
        for place in places:
            folders.setdefault(os.path.realpath(place), place)
    return list(folders.values())


def videos() -> list[dict]:
    """[{file, size_mb, modified}], newest first."""
    found: dict[str, os.stat_result] = {}
    # The first time, macOS may stop the program at a folder until someone has said yes. The others are listed
    # meanwhile.
    jobs = []
    for folder in video_folders():
        if str(folder) in looking:
            continue
        looking.add(str(folder))
        jobs.append(threading.Thread(target=look_through, args=(folder, found), daemon=True))
        jobs[-1].start()
    deadline = time.time() + PATIENCE
    for job in jobs:
        job.join(max(0, deadline - time.time()))
    newest = sorted(dict(found).items(), key=lambda item: (-item[1].st_mtime, item[0]))
    return [
        {
            "file": file,
            "size_mb": round(stat.st_size / 1e6, 1),
            "modified": datetime.fromtimestamp(stat.st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for file, stat in newest
    ]


def look_through(folder: Path, found: dict[str, os.stat_result]) -> None:
    try:
        for here, inner, names in os.walk(folder):
            deep = len(Path(here).relative_to(folder).parts) >= DEEP
            inner[:] = [
                d for d in inner if not deep and not d.startswith(".") and not d.endswith(BUNDLES)
            ]
            for name in names:
                file = Path(here, name)
                if file.suffix.lower() not in MIME or name.startswith("."):
                    continue
                try:
                    if not is_typescript(file):
                        found[str(file)] = file.stat()
                except OSError:
                    pass  # gone since, or not ours to read
    finally:
        looking.discard(str(folder))


def must_exist(file: Path) -> None:
    if file.is_file():
        return
    twin = next((v["file"] for v in videos() if Path(v["file"]).name == file.name), None)
    try_this = f"tv play {shlex.quote(twin)}" if twin else "tv list"
    raise Refusal("not_found", f"File not found: {file}", next=[try_this])


def library(match: str = "") -> dict:
    """The videos as the phone lists them, with how far each was watched."""
    left = progress.positions()
    items = []
    for v in videos():
        file = Path(v["file"])
        if match.casefold() not in file.name.casefold() or v["size_mb"] < SCRAP_MB:
            continue
        place = left.get(v["file"], {})
        items.append(
            {
                "file": v["file"],
                "name": file.stem,
                "folder": file.parent.name,
                "size_mb": v["size_mb"],
                "modified": v["modified"],
                "position": place.get("position"),
                "duration": place.get("duration"),
            }
        )
    return {"items": items[:300], "total": len(items)}
