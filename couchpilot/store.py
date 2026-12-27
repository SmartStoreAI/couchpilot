# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Small stores, each one JSON file in the state folder."""

import json
import os
import threading
from collections.abc import Callable
from typing import Any

from . import settings

LOCK = threading.Lock()


def read(name: str, empty: Any) -> Any:
    """`empty` also stands in for a damaged file, and says what kind of thing belongs in it."""
    try:
        data = json.loads((settings.state_dir() / name).read_text())
    except (OSError, ValueError):
        return empty
    return data if empty is None or type(data) is type(empty) else empty


def write(name: str, data: Any) -> None:
    """Whole or not at all: a reader never meets half a file, nor do two threads that write at once share one."""
    half = settings.state_dir() / f"{name}.{os.getpid()}.{threading.get_ident()}.tmp"
    half.write_text(json.dumps(data))
    half.replace(settings.state_dir() / name)


def update(name: str, empty: Any, change: Callable[[Any], Any]) -> Any:
    """Reads, changes and writes as one step, since several phones can press at once."""
    with LOCK:
        data = change(read(name, empty))
        write(name, data)
        return data
