# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What the chat and the missions need of an AI, whichever one it is."""

import subprocess
from collections.abc import Iterator
from typing import IO, Any, Protocol

# One thing an AI said, in our words:
#   ("begun", id of the talk or None)     it is there
#   ("doing", name of a tool)             it is using one
#   ("new", None)                         a new paragraph starts
#   ("text", words)                       more of the answer
#   ("done", trouble or None, size)       the turn is over. `size`: tokens in the talk. "lost": the talk is gone
Said = tuple[Any, ...]


class Mind(Protocol):
    id: str
    label: str
    maker: str
    keeps: bool  # one process for the whole talk, or a new one for every question
    install: str  # what puts it on the Mac, from its maker
    login: str

    def exe(self) -> str | None: ...

    def ready(self) -> str:
        """ready, signed_out or missing"""
        ...

    def open(
        self,
        prompt: str,
        tools: list[dict],
        talk: str,
        begun: bool,
        url: str,
        key: str,
        log: IO,
    ) -> subprocess.Popen:
        """Starts it. `talk` is the conversation, picked up again when it has `begun`; `url` and `key` are where its
        tools are and what opens them."""
        ...

    def say(self, proc: subprocess.Popen, words: str, shot: bytes | None = None) -> None: ...

    def hear(self, message: dict) -> Iterator[Said]:
        """One line of its output, as ours."""
        ...

    def hush(self, proc: subprocess.Popen) -> bool:
        """Breaks off the answer and keeps the talk. False if the process has to go for that."""
        ...

    def quick(
        self, ask: str, system: str, image: bytes | None, small: bool, timeout: float
    ) -> str | None:
        """One question to a fresh one, without tools."""
        ...
