# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's debugging link. It is off on most TVs, and everything that uses it has another way or says so."""

import os
import queue
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Literal, overload

from .. import store
from ..refusals import Refusal
from ..settings import ROOT

PORT = 5555  # USB debugging. Wireless debugging has a port of its own, which changes: see `found`
CONNECT, PAIR = "_adb-tls-connect._tcp.local.", "_adb-tls-pairing._tcp.local."
OURS = ROOT / "tools" / "platform-tools" / "adb"  # put there by screen_access.py
SET_UP = "In CouchPilot, open Settings → Screen Access."
MEMORY = "screen.json"
SETTLES = 4  # seconds a new link may take before it works
REST = 30  # seconds between two searches for a TV that may be asleep
found: dict[str, int] = {}  # {host: the port of its Wireless debugging}
looked: dict[str, float] = {}


def program() -> str | None:
    places = f"{os.environ.get('PATH', '')}:{Path.home()}/.local/bin:{OURS.parent}"
    return shutil.which("adb", path=places)


def answers(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), 2).close()
        return True
    except OSError:
        return False


def announced(kind: str, host: str, wait: float = 4) -> int | None:
    """The port on which this TV offers Wireless debugging (CONNECT), or a pairing code right now (PAIR)."""
    from zeroconf import ServiceBrowser, ServiceStateChange, Zeroconf

    seen: queue.Queue[int] = queue.Queue()

    def heard(
        zeroconf: Zeroconf, service_type: str, name: str, state_change: ServiceStateChange
    ) -> None:
        if state_change is ServiceStateChange.Removed:
            return
        info = zeroconf.get_service_info(service_type, name, 2000)
        if info and info.port and host in info.parsed_addresses():
            seen.put(info.port)

    try:
        with Zeroconf() as net:
            ServiceBrowser(net, kind, handlers=[heard])
            return seen.get(timeout=wait)
    except (OSError, queue.Empty):
        return None


def door(host: str, look: bool = False) -> str | None:
    """host:port of the debugging link, whichever kind the TV has. The port of the wireless one has to be heard on the
    network: when asked to `look`, and now and then for a TV that was connected that way."""
    port = found.get(host)
    if port and answers(host, port):
        return f"{host}:{port}"
    if answers(host, PORT):
        return f"{host}:{PORT}"
    rested = time.monotonic() - looked.get(host, -REST) >= REST
    if look or (rested and store.read(MEMORY, {}).get("wireless")):
        looked[host] = time.monotonic()
        port = announced(CONNECT, host)
        if not port:
            return None
        found[host] = port
        return f"{host}:{port}"
    return None


def words(*args: str, wait: float = 15) -> str:
    """What adb itself says to a command about its links."""
    r = subprocess.run(
        [str(program()), *args],
        capture_output=True,
        text=True,
        timeout=wait,
        stdin=subprocess.DEVNULL,
    )
    return r.stdout + r.stderr


def knock(tv: str) -> None:
    """Connects afresh. A TV that does not know this Mac then asks whether to allow it."""
    words("disconnect", tv)
    words("connect", tv)


def standing(host: str, look: bool = True) -> str:
    """on, asks (the TV waits for the person's yes), unpaired (Wireless debugging that wants a code first) or off"""
    tv = door(host, look) if program() else None
    if not tv:
        return "off"
    knocked, until = False, time.monotonic() + SETTLES
    while True:
        lines = (line.split() for line in words("devices").splitlines())
        said = next((line[1] for line in lines if len(line) > 1 and line[0] == tv), "")
        if said == "device":
            return "on"
        if said in ("unauthorized", "authorizing"):
            return "asks"
        if said and time.monotonic() < until:
            time.sleep(
                0.2
            )  # a TV that has just let us in is "offline" or "connecting" for a moment
        elif not knocked:
            knock(tv)
            knocked, until = True, time.monotonic() + SETTLES
        else:
            return "off" if said or tv.endswith(f":{PORT}") else "unpaired"


def pair(host: str, code: str) -> bool:
    """With the six digits the TV shows under Wireless debugging."""
    port = announced(PAIR, host, 8)
    return bool(port) and "Successfully paired" in words("pair", f"{host}:{port}", code, wait=30)


@overload
def adb(*args: str, host: str, timeout: float = 20) -> str: ...
@overload
def adb(*args: str, host: str, binary: Literal[True], timeout: float = 20) -> bytes: ...


def adb(*args: str, host: str, binary: bool = False, timeout: float = 20) -> str | bytes:
    """Runs one adb command on the TV and gives what it printed."""
    exe = program()
    if not exe:
        raise Refusal("missing_tool", "Screen Access isn't set up", SET_UP)
    tv = f"{host}:{found.get(host, PORT)}"

    def run(*words: str, wait: float = timeout) -> subprocess.CompletedProcess:
        return subprocess.run(
            [exe, *words], capture_output=True, timeout=wait, stdin=subprocess.DEVNULL
        )

    def renew() -> None:
        nonlocal tv
        # `connect` alone answers "already connected" for a link that died while the TV slept, so drop it first.
        run("disconnect", tv, wait=5)
        # Wireless debugging moves to another port whenever the TV restarts.
        tv = door(host) or tv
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
            if r.returncode and door(host):
                # The TV would answer; it is adb's own helper that is stuck.
                run("kill-server", wait=5)
                run("connect", tv, wait=8)
                r = run("-s", tv, *args)
    except subprocess.TimeoutExpired as e:
        raise Refusal("tv_unreachable", "TV didn't respond to the debugging connection") from e
    if r.returncode:
        if store.read(MEMORY, {}).get("on"):
            hint = "Check that it is on, and that debugging is still turned on in its settings."
            raise Refusal("tv_unreachable", "Your TV didn't answer", hint)
        raise Refusal("tv_unreachable", "Screen Access is off on your TV", SET_UP)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace").replace("\r", "")
