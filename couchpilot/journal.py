# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The flight recorder: what happened to playback, and when. Spudnik reads it when something goes wrong."""

import json
import os
from datetime import datetime

from . import settings
from .words import UNSAFE

FULL, KEPT = 200_000, 600  # past this many bytes, the last so many lines are kept


def event(kind: str, what: str) -> None:
    line = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "kind": kind,
        "what": UNSAFE.sub(" ", str(what))[:300],
    }
    try:
        path = settings.state_dir() / "events.jsonl"
        with open(path, "a") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        if path.stat().st_size > FULL:
            shorter = path.with_suffix(f".{os.getpid()}")
            shorter.write_text("\n".join(path.read_text().splitlines()[-KEPT:]) + "\n")
            shorter.replace(path)
    except OSError:
        pass  # a film goes on without its notes


def recent(count: int = 25) -> list[str]:
    try:
        lines = (settings.state_dir() / "events.jsonl").read_text().splitlines()[-count:]
        rows = [json.loads(line) for line in lines]
    except (OSError, ValueError):
        return []
    return [f"{e['at'][5:].replace('T', ' ')}  {e['kind']}: {e['what']}" for e in rows]
