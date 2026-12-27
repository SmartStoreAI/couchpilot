# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What can be set from outside, and where things are kept."""

import json
import os
import secrets
from pathlib import Path
from typing import Any

ROOT = Path(os.path.realpath(__file__)).parent.parent
ENVIRONMENT: list[dict[str, Any]] = [
    {
        "name": "TV_NAME",
        "help": "The TV, by its Google Cast name (else the one `tv choose` saved)",
    },
    {
        "name": "TV_DIRS",
        "default": "~/Downloads:~/Movies:~/Desktop:~/Documents",
        "help": "Where `tv list` looks, separated by colons",
    },
    {
        "name": "TV_STATE_DIR",
        "tree_only": True,
        "default": "~/.local/state/tv",
        "help": "Where tv keeps its lock, log and current file",
    },
    {
        "name": "TV_PORT",
        "tree_only": True,
        "default": "8766",
        "help": "The port of the remote page",
    },
    {
        "name": "TV_NO_INPUT",
        "tree_only": True,
        "help": "Accepted, as --no-input is; tv never asks a question",
    },
    {
        "name": "TV_MISS_LOG",
        "tree_only": True,
        "help": "A file that gets one line per unknown command or flag",
    },
    {
        "name": "TV_DEBUG",
        "tree_only": True,
        "help": "Any value prints the trace of an unexpected failure",
    },
]


def env(name: str) -> str | None:
    """A setting: from the environment, or what was chosen once and kept, or its default."""
    if os.environ.get(name):
        return os.environ[name]
    if name == "TV_NAME":
        return config().get("tv_name")
    return next(e.get("default") for e in ENVIRONMENT if e["name"] == name)


def stand_in() -> bool:
    """Is a JSON file standing in for the TV, as in every test?"""
    return bool(os.environ.get("TV_FAKE"))


def state_dir() -> Path:
    folder = Path(env("TV_STATE_DIR") or "").expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    if folder.stat().st_mode & 0o077:
        folder.chmod(0o700)  # chats and what was watched are nobody else's on this Mac
    return folder


def config() -> dict:
    """What was chosen once and kept: {"tv_name"}."""
    try:
        said = json.loads((state_dir() / "config.json").read_text())
        return said if isinstance(said, dict) else {}
    except (OSError, ValueError):
        return {}


def port() -> int:
    return int(env("TV_PORT") or 0)


def key() -> str:
    """The key for programs on this Mac: the extension, the agent and `tv`. It works from nowhere else."""
    file = state_dir() / "remote.key"
    if not file.exists() or not file.stat().st_size:
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT, 0o600), "w") as out:
            out.write(secrets.token_urlsafe(18))
    return file.read_text()
