# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Whose AI flies Spudnik: Claude Code, Codex or Antigravity, each run as the person installed it and signed in to it.

He reads web pages that anybody may have written, so whatever a page talks him into must stay harmless. Two locks:
the AI is offered the TV's tools and web search only; and for the two that are built around a terminal, macOS itself
keeps the program from the person's files and from starting any other program (see `program.cage`).
"""

import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

from ... import settings, store
from ...refusals import Refusal
from .antigravity import Antigravity
from .claude import Claude
from .codex import Codex
from .mind import Mind

ALL: dict[str, Mind] = {mind.id: mind for mind in (Claude(), Codex(), Antigravity())}


def chosen() -> Mind:
    return ALL.get(store.read("mind.json", {}).get("use"), ALL["claude"])


def choose(id_: str) -> None:
    mind = named(id_)
    if mind.ready() != "ready":
        raise Refusal("missing_tool", f"{mind.label} isn't connected yet", "Connect it first.")
    store.write("mind.json", {"use": id_})


def named(id_: str) -> Mind:
    if id_ not in ALL:
        raise Refusal("invalid_value", "Unknown AI model")
    return ALL[id_]


def listed() -> list[dict]:
    """All of them as the page shows them. Each has to be asked how it stands, which takes a moment."""
    with ThreadPoolExecutor(3) as pool:
        states = list(pool.map(lambda mind: mind.ready(), ALL.values()))
    return [
        {
            "id": mind.id,
            "label": mind.label,
            "maker": mind.maker,
            "state": state,
            "on": mind is chosen(),
            "key": isinstance(mind, Claude) and bool(mind.key()),
        }
        for mind, state in zip(ALL.values(), states, strict=True)
    ]


def set_key(key: str) -> None:
    """An Anthropic key of the person's own, instead of their plan. Empty takes it away."""
    file = settings.state_dir() / "anthropic.key"
    if not key:
        file.unlink(missing_ok=True)
        return
    if not re.fullmatch(r"sk-ant-[\w-]{20,300}", key):
        raise Refusal("invalid_value", "Invalid Anthropic API key", "Keys start with sk-ant-.")
    file.touch(0o600)
    file.write_text(key)


def must_be_ready() -> None:
    """Before anything that only an AI can do is started: is there one?"""
    mind = chosen()
    if mind.ready() != "ready":
        problem = "Spudnik needs an AI for that"
        raise Refusal(
            "missing_tool", problem, f"Connect {mind.label} or another one: Settings → AI Model."
        )


def connect(id_: str) -> None:
    """Opens Terminal on the Mac: installs it from its maker if it is missing, then the person signs in there."""
    mind = named(id_)
    login = mind.login.format(home=mind.home()) if isinstance(mind, Codex) else mind.login
    program = "codex" if isinstance(mind, Codex) else login.split()[0]
    script = f"""#!/bin/sh
clear
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
command -v {program} >/dev/null || {{ echo "Getting {mind.label} from {mind.maker}"; {mind.install}; }}
{login} && echo && echo "{mind.label} is connected. You can close this window, and choose it in CouchPilot."
"""
    file = settings.state_dir() / f"Connect {mind.label}.command"
    file.write_text(script)
    file.chmod(0o700)
    subprocess.run(["/usr/bin/open", "-a", "Terminal", str(file)], capture_output=True)


def quick(
    ask: str, system: str, image: bytes | None = None, small: bool = True, timeout: float = 60
) -> str:
    """One question to a fresh AI with no tools at all, and its words back. `small`: the quick, cheap model will do."""
    mind = chosen()
    if not mind.exe():
        problem = f"{mind.label} isn't installed on your Mac"
        raise Refusal("missing_tool", problem, "Connect it in Settings.")
    try:
        got = mind.quick(ask, system, image, small, timeout)
    except subprocess.TimeoutExpired:
        got = None
    if not got:
        raise Refusal("app_failed", "Spudnik couldn't finish that thought. Please try again")
    return got
