# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The TV's remote control, without the remote: keys, holding a key, typing and opening links.

It speaks the protocol of Google's own remote app, over one connection that is kept open so a key
lands at once and is reopened for ever: the TV can sleep, restart or lose power, and so can this Mac.
Until the TV has been paired (a code on its screen, once), keys go through its debugging link instead.

The library for it is loaded where it is used and not above. It is large, and few need it in the
first minute.
"""

import asyncio
import concurrent.futures
import hashlib
import json
import os
import re
import threading
import time
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from .. import settings
from ..words import complain
from .key_shell import KeyShell
from .keys import named, not_paired, refuse
from .stand_in import NoClicker

CONTROL, PAIRING = 6466, 6467  # the TV's two ports for this
SILENT = 12  # the TV pings every 5 seconds; after this many without a word the line is dead
HELD = 8  # a held key is let go after this long, in case the phone vanished with a finger on it
GAP = 0.03  # between keys, so menus keep up
TOO_LATE = 3  # a key that arrives later than this does something nobody meant
REFUSED = 3  # times the TV says no before it counts as no longer paired
ADDRESS_OR_APP = re.compile(r"[a-z][a-z0-9+.-]*://\S+|[A-Za-z]\w*(\.\w+)+")


def make_clicker(link) -> "Clicker | NoClicker":
    if settings.stand_in():
        return NoClicker(settings.state_dir())
    return Clicker(settings.state_dir(), lambda: link.get().host)


class Clicker:
    """What the app calls runs on the caller's thread; the line to the TV lives on a thread and a loop of its own."""

    def __init__(
        self,
        folder: Path | str,
        host: Callable[[], str],
        ports: tuple[int, int] = (CONTROL, PAIRING),
    ):
        self.folder, self.ask_host, self.ports = Path(folder), host, ports
        self.folder.mkdir(parents=True, exist_ok=True)
        self.cert = self.folder / "clicker.crt"
        self.key = self.folder / "clicker.pem"
        self.notes = self.folder / "clicker.json"
        try:  # {"host", "name" of this remote, "tv": fingerprint of the paired TV}
            self.known = json.loads(self.notes.read_text())
        except (OSError, ValueError):
            self.known = {}
        self.link: Any = None  # the open line
        self.pairing: Any = None  # a second one, while a code is on the screen
        self.refused = 0
        self.heard = 0.0  # when the TV last said anything
        self.up = threading.Event()  # set while the line is open
        self.adb = KeyShell(self.hosts)
        self.loop, ready = asyncio.new_event_loop(), threading.Event()
        threading.Thread(target=self.work, args=(ready,), name="clicker", daemon=True).start()
        ready.wait()

    def work(self, ready: threading.Event) -> None:
        asyncio.set_event_loop(self.loop)
        self.poke = asyncio.Event()  # set to try the line at once
        self.out: asyncio.Queue[tuple[float, str, str]] = asyncio.Queue()
        self.jobs = [self.loop.create_task(self.keep()), self.loop.create_task(self.send())]
        self.loop.call_soon(ready.set)
        self.loop.run_forever()

    # --- what the app asks ---
    def paired(self) -> bool:
        return bool(self.known.get("tv")) and self.refused < REFUSED

    def connected(self) -> bool:
        return self.link is not None and time.time() - self.heard < SILENT

    def status(self) -> dict:
        """{paired, connected, on, app}: the last two are what the TV itself says, or None."""
        link, up = self.link, self.connected()
        return {
            "paired": self.paired(),
            "connected": up,
            "on": link.is_on if up else None,
            "app": (link.current_app or None) if up else None,
        }

    def keys(self, names: list[str]) -> None:
        codes = [named(n) for n in names]
        if not self.paired():
            return self.adb.keys(codes)
        self.ready()
        for code in codes:
            self.put(code, "SHORT")

    def hold(self, name: str, down: bool) -> None:
        code = named(name)
        if not self.paired():
            return self.adb.keys([code], long=True) if down else None
        self.ready()
        self.put(code, "START_LONG" if down else "END_LONG")

    def text(self, words: str) -> None:
        words = re.sub(r"[\x00-\x1f\x7f]", " ", words)[:500]
        if not words:
            raise refuse("missing_argument", "there is nothing to type")
        self.ready()
        self.put(words, "TEXT")

    def launch(self, what: str) -> None:
        """Opens an address, or an app by its package name."""
        if not ADDRESS_OR_APP.fullmatch(what) or len(what) > 2000:
            raise refuse("invalid_value", "that is not an address or an app's name")
        self.ready()
        self.put(what, "LAUNCH")

    def ready(self) -> None:
        if not self.paired():
            raise not_paired()
        if self.connected():
            return
        # Someone is pressing keys: do not sit out the pause between two tries.
        self.up.clear()
        self.loop.call_soon_threadsafe(self.poke.set)
        if not self.up.wait(1.5):
            hint = "It may be off or still starting."
            raise refuse("tv_unreachable", "The TV is not answering", hint)

    def put(self, what: str, how: str) -> None:
        self.loop.call_soon_threadsafe(self.out.put_nowait, (time.time(), what, how))

    # --- pairing: a line of its own, so the one in use is left alone ---
    def pair_start(self) -> None:
        self.run(self.show_code())

    def pair_finish(self, code: str) -> None:
        self.run(self.give_code(re.sub(r"\s", "", code).upper()))

    def run(self, job: Coroutine) -> None:
        try:
            asyncio.run_coroutine_threadsafe(job, self.loop).result(25)
        except (concurrent.futures.TimeoutError, TimeoutError) as e:
            raise refuse("tv_unreachable", "The TV took too long to answer", "Try again.") from e

    async def show_code(self) -> None:
        self.make_cert()
        if self.pairing:
            self.pairing.disconnect()
        for host in await self.loop.run_in_executor(None, self.hosts):
            self.pairing = self.remote(host)
            try:
                return await asyncio.wait_for(self.pairing.async_start_pairing(), 10)
            except trouble():
                self.pairing.disconnect()
                self.pairing = None
        hint = "Turn the TV on, then try again."
        raise refuse("tv_unreachable", "The TV did not show a code", hint)

    async def give_code(self, code: str) -> None:
        from androidtvremote2 import ConnectionClosed, InvalidAuth

        line = self.pairing
        if not line or not line._pairing_message_protocol:
            raise refuse("bad_code", "No code is waiting", "Start pairing again.")
        seen = fingerprint(line._pairing_message_protocol.transport)
        try:
            await line.async_finish_pairing(code)
        except InvalidAuth as e:  # the same code can be tried again
            hint = "It has six characters, 0 to 9 and A to F."
            raise refuse("bad_code", "That is not the code on the TV", hint) from e
        except (ConnectionClosed, OSError) as e:
            line.disconnect()
            self.pairing = None
            hint = "Start pairing again for a new code."
            raise refuse("bad_code", "The TV closed the pairing screen", hint) from e
        self.pairing, self.refused = None, 0
        self.keep_note(host=line.host, tv=seen)
        self.poke.set()

    # --- the line itself ---
    def hosts(self) -> list[str]:
        """Where the TV may be: the address that worked last, then where it says it is now."""
        try:
            now = self.ask_host()
        except Exception:
            now = None  # Cast has not found the TV yet
        return list(dict.fromkeys(h for h in (self.known.get("host"), now) if h))

    def remote(self, host: str) -> Any:
        from androidtvremote2 import AndroidTVRemote

        name = self.known.get("name", "Couch")
        files = (str(self.cert), str(self.key))
        control, pairing = self.ports
        return AndroidTVRemote(name, *files, host, control, pairing, loop=self.loop)

    async def keep(self) -> None:
        """Connect, stay until the line drops, and start again, for as long as the service runs."""
        pause = 0.5
        while True:
            try:
                if self.known.get("tv") and await self.connect():
                    pause = 0.5
                    self.up.set()
                    lost = self.link._remote_message_protocol.on_con_lost
                    # Wall-clock time: a Mac's other clocks stand still while it sleeps.
                    while not lost.done() and time.time() - self.heard < SILENT:
                        await asyncio.sleep(0.25)
            except Exception as e:
                complain("clicker", f"{type(e).__name__}: {e}")
            if self.link:
                self.link.disconnect()
            self.link = None
            self.up.clear()
            self.poke.clear()
            try:
                await asyncio.wait_for(self.poke.wait(), pause)
            except TimeoutError:
                pass
            # A TV that says no is asked less often, but never given up on: it can say so while it starts.
            pause = 30 if self.refused >= REFUSED else min(pause * 2, 8)

    async def connect(self) -> bool:
        from androidtvremote2 import InvalidAuth

        for host in await self.loop.run_in_executor(None, self.hosts):
            link = self.remote(host)
            try:
                await asyncio.wait_for(link.async_connect(), 6)
            except InvalidAuth:
                self.refused += 1
                link.disconnect()
                continue
            except trouble():
                link.disconnect()
                continue
            line = link._remote_message_protocol
            if fingerprint(line.transport) != self.known["tv"]:
                link.disconnect()
                continue  # another device has the TV's old address
            self.listen_to(line)
            self.heard, self.refused, self.link = time.time(), 0, link
            if host != self.known.get("host"):
                self.keep_note(host=host)
            return True
        return False

    def listen_to(self, line: Any) -> None:
        """Notes the time of every word from the TV, its pings too: that is how a dead line is told from a quiet one."""
        real = line.data_received

        def heard(data):
            self.heard = time.time()
            real(data)

        line.data_received = heard

    async def send(self) -> None:
        """One key after another, in the order they were pressed."""
        held: dict[str, asyncio.TimerHandle] = {}
        while True:
            when, what, how = await self.out.get()
            link = self.link
            if not link or time.time() - when > TOO_LATE:
                continue
            try:
                if how == "TEXT":
                    link.send_text(what)
                elif how == "LAUNCH":
                    link.send_launch_app_command(what)
                else:
                    link.send_key_command(what, how)
                    if what in held and how != "SHORT":
                        held.pop(what).cancel()
                    if how == "START_LONG":
                        let_go = (time.time() + HELD, what, "END_LONG")
                        held[what] = self.loop.call_later(HELD, self.out.put_nowait, let_go)
            except Exception as e:
                complain("clicker", f"{type(e).__name__}: {e}")
            await asyncio.sleep(GAP)

    # --- what is kept ---
    def make_cert(self) -> None:
        from androidtvremote2.certificate_generator import generate_selfsigned_cert

        if self.cert.exists() and self.key.exists() and self.known.get("name"):
            return
        # A TV knows its remotes by name: a second Mac called the same would push the first one out.
        self.keep_note(name=f"CouchPilot {os.urandom(2).hex()}")
        cert, key = generate_selfsigned_cert(self.known["name"])
        private(self.cert, cert)
        private(self.key, key)

    def keep_note(self, **new: str) -> None:
        self.known = {**self.known, **new}
        private(self.notes, json.dumps(self.known).encode())

    def close(self) -> None:
        """For tests: let go of the TV and end the thread."""

        def end():
            for job in self.jobs:
                job.cancel()
            for line in (self.link, self.pairing):
                if line:
                    line.disconnect()
            self.loop.call_later(0.1, self.loop.stop)

        self.adb.drop()
        self.loop.call_soon_threadsafe(end)


def trouble() -> tuple[type[Exception], ...]:
    """What can go wrong on the line without anybody being at fault."""
    from androidtvremote2 import CannotConnect, ConnectionClosed, InvalidAuth

    return OSError, TimeoutError, CannotConnect, ConnectionClosed, InvalidAuth


def fingerprint(transport: Any) -> str:
    return hashlib.sha256(transport.get_extra_info("ssl_object").getpeercert(True)).hexdigest()


def private(path: Path, data: bytes) -> None:
    """Whole or not at all, and readable by its owner only from the first byte."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)
    new.replace(path)
