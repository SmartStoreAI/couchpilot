# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Running somebody's AI program: finding it, and keeping it away from the person's files."""

import json
import os
import pwd
import shutil
from collections.abc import Iterable, Iterator
from pathlib import Path

from ... import settings

ALSO_IN = f":{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin"
# The marks, settings and keys of other AI work on this Mac.
NOT_OURS = ("CLAUDE", "ANTHROPIC", "MCP_", "OPENAI", "CODEX", "GEMINI", "GOOGLE_")


def found(name: str) -> str | None:
    return shutil.which(name, path=os.environ.get("PATH", "") + ALSO_IN)


def clean_env(**more: str) -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith(NOT_OURS)} | more


def folder(name: str) -> Path:
    """A room of its own for one of them, inside the state folder."""
    room = settings.state_dir() / name
    room.mkdir(mode=0o700, exist_ok=True)
    return room


def cage(exe: str, own: Iterable[Path], helpers: Iterable[str] = ()) -> list[str]:
    """A macOS sandbox: the person's files cannot be read, nothing is written outside `own`, no other program starts.
    Put in front of a command line."""

    def quoted(path: str) -> str:
        return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def under(paths: Iterable[str]) -> str:
        return " ".join(f"(subpath {quoted(p)})" for p in paths)

    real, rooms = os.path.realpath(exe), [os.path.realpath(p) for p in own]
    login = pwd.getpwuid(os.getuid()).pw_dir
    homes = {os.path.realpath(Path.home()), os.path.realpath(login), "/Volumes", "/Users"}
    programs = dict.fromkeys((str(exe), real, *helpers))
    only = " ".join(f"(literal {quoted(p)})" for p in programs)
    rules = (
        "(version 1)",
        "(allow default)",
        f"(deny file-read-data {under(sorted(homes))})",
        '(deny file-write* (subpath "/"))',
        f"(allow file-read-data {under(rooms)} {only})",
        f'(allow file-write* {under(rooms)} (subpath "/private/var/folders") (literal "/dev/null")'
        ' (literal "/dev/dtracehelper") (literal "/dev/tty"))',
        "(deny process-exec*)",
        f"(allow process-exec* {only})",
    )
    return ["/usr/bin/sandbox-exec", "-p", "\n".join(rules)]


def signatures(tools: list[dict]) -> str:
    """The tools in words, for an AI that would otherwise have to go and look each one up."""

    def argument(name: str, spec: dict, needed: bool) -> str:
        kind = spec.get("type", "any")
        if spec.get("enum"):
            kind += " one of " + "|".join(spec["enum"])
        about = f" ({spec['description']})" if spec.get("description") else ""
        return f"{name}{'' if needed else '?'}: {kind}{about}"

    def line(tool: dict) -> str:
        needed = tool["inputSchema"]["required"]
        takes = tool["inputSchema"]["properties"].items()
        args = ", ".join(argument(name, spec, name in needed) for name, spec in takes)
        return f"- {tool['name']}({args}): {tool['description']}"

    return "\n".join(map(line, tools))


def lines(out: str) -> Iterator[dict]:
    """The output of a finished run, last line first."""
    for line in reversed(out.splitlines()):
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict):
            yield message
