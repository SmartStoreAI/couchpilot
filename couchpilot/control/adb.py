# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's debugging link. It is off on most TVs, and everything that uses it has another way or says so."""

import os
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Literal, overload

from ..refusals import Refusal

PORT = 5555


def program() -> str | None:
    return shutil.which("adb", path=os.environ.get("PATH", "") + f":{Path.home()}/.local/bin")


def answers(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), 2).close()
        return True
    except OSError:
        return False


@overload
def adb(*args: str, host: str, timeout: float = 20) -> str: ...
@overload
def adb(*args: str, host: str, binary: Literal[True], timeout: float = 20) -> bytes: ...


def adb(*args: str, host: str, binary: bool = False, timeout: float = 20) -> str | bytes:
    """Runs one adb command on the TV and gives what it printed."""
    exe = program()
    if not exe:
        raise Refusal("missing_tool", "ADB isn't installed on your Mac")
    tv = f"{host}:{PORT}"

    def run(*words: str, wait: float = timeout) -> subprocess.CompletedProcess:
        return subprocess.run(
            [exe, *words], capture_output=True, timeout=wait, stdin=subprocess.DEVNULL
        )

    def renew() -> None:
        # `connect` alone answers "already connected" for a link that died while the TV slept, so drop it first.
        run("disconnect", tv, wait=5)
        run("connect", tv, wait=8)

    try:
        try:
            r = run("-s", tv, *args)
        except subprocess.TimeoutExpired:
            renew()
            raise  # it may have run: ready for the next call, but not run twice
        if r.returncode and (b"not found" in r.stderr or b"offline" in r.stderr):
            renew()
            r = run("-s", tv, *args)
            if r.returncode and answers(host, PORT):
                # The TV would answer; it is adb's own helper that is stuck.
                run("kill-server", wait=5)
                run("connect", tv, wait=8)
                r = run("-s", tv, *args)
    except subprocess.TimeoutExpired as e:
        raise Refusal("tv_unreachable", "TV didn't respond to the debugging connection") from e
    if r.returncode:
        hint = "On your TV, enable Settings → System → Developer options → USB debugging."
        raise Refusal("tv_unreachable", "TV debugging is turned off", hint)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace").replace("\r", "")
