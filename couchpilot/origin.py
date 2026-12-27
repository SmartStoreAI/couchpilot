# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Is this copy as its maker made it? Every published copy carries ORIGINAL, the checksum of each of its files, and
ORIGINAL.sig, the maker's signature over it. The app says in Settings what it finds, so that someone who was sold a
copy, or got a changed one, can see it and get the real one for nothing."""

import base64
import hashlib
import json
from functools import cache
from pathlib import Path

from . import settings
from .ed25519 import is_signed

# The other half is with the maker alone. The same key signs the zip and the commits: see SECURITY.md.
MAKER = b"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOEZyVlplPEn09MDAkPSy9Vf/JtC4B7xJCBn6YfOGeox"


CODE = ("couchpilot", "web", "extension")


def origin_of(folder: Path, maker: bytes = MAKER) -> str:
    """`original`, `changed`, or `unsigned` for a copy that does not say where it is from."""
    try:
        made = (folder / "ORIGINAL").read_bytes()
        signature = base64.b64decode((folder / "ORIGINAL.sig").read_bytes())
    except (OSError, ValueError):
        return "unsigned"
    key = base64.b64decode(maker.split()[1])[
        -32:
    ]  # the last part of an OpenSSH key is the key itself
    if not is_signed(key, made, signature):
        return "changed"
    try:
        listed = json.loads(made)["files"]
        code = (
            p
            for part in CODE
            for p in (folder / part).rglob("*")
            if p.suffix in (".py", ".js", ".html")
        )
        if any(
            p.relative_to(folder).as_posix() not in listed
            for p in code
            if p.name != "config.local.js"
        ):
            return "changed"  # something was added that could run
        for name, checksum in listed.items():
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != checksum:
                return "changed"
    except (OSError, ValueError, KeyError):
        return "changed"
    return "original"


@cache
def origin() -> str:
    if (settings.ROOT / ".git").exists():
        return "development"  # the maker's own, or a clone made to read it
    return origin_of(settings.ROOT)
