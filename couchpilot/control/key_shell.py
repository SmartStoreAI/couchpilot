# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Keys through the TV's debugging link, for before it is paired."""

import queue
import subprocess
import threading
import time
from collections.abc import Callable

from ..words import complain
from . import adb
from .keys import not_paired

TOO_LATE = 8  # seconds after which a key would do something nobody meant any more
REST = 5  # after a failure, before it is tried again


class KeyShell:
    """One shell on the TV, kept open, as starting one takes most of a second."""

    def __init__(self, hosts: Callable[[], list[str]]):
        self.hosts = hosts
        self.shell: subprocess.Popen | None = None
        self.answers: queue.Queue[str] = queue.Queue()
        self.jobs: queue.Queue[tuple[float, str]] = queue.Queue()
        self.thread: threading.Thread | None = None
        self.failed = 0.0

    def tool(self) -> str | None:
        return adb.program()

    def keys(self, codes: list[str], long: bool = False) -> None:
        if not self.tool() or time.time() - self.failed < REST:
            raise not_paired()
        if not self.thread or not self.thread.is_alive():
            self.thread = threading.Thread(target=self.work, daemon=True)
            self.thread.start()
        names = " ".join("KEYCODE_" + c for c in codes)
        self.jobs.put((time.time(), "input keyevent " + "--longpress " * long + names))

    def work(self) -> None:
        while True:
            when, line = self.jobs.get()
            if time.time() - when > TOO_LATE:
                continue
            try:
                if not self.say(line):
                    self.open()
                    self.say(line)
            except Exception as e:
                self.failed = time.time()
                complain("clicker: adb", f"{type(e).__name__}: {e}")

    def say(self, line: str) -> bool:
        """True once the TV has said the line ran; a sleeping TV leaves a shell that swallows everything."""
        if not self.shell or self.shell.poll() is not None or not self.shell.stdin:
            return False
        try:
            self.shell.stdin.write(f"{line} </dev/null >/dev/null 2>&1; echo done\n")
            self.shell.stdin.flush()
            self.answers.get(timeout=5)
            return True
        except (OSError, queue.Empty):
            self.drop()
            return False

    def open(self) -> None:
        for host in self.hosts():
            tv = adb.door(host) or f"{host}:{adb.PORT}"
            if not self.is_up(tv):
                self.run("disconnect", tv)
                self.run("connect", tv)
                if self.run("-s", tv, "get-state") != "device":
                    continue
            shell = subprocess.Popen(
                [str(self.tool()), "-s", tv, "shell"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            self.shell, self.answers = shell, queue.Queue()
            listen = threading.Thread(target=hear, args=(shell, self.answers), daemon=True)
            listen.start()
            return
        raise OSError("the debugging link is off")

    def is_up(self, tv: str) -> bool:
        return (
            self.run("-s", tv, "get-state") == "device"
            and self.run("-s", tv, "shell", "echo up") == "up"
        )

    def run(self, *words: str) -> str:
        r = subprocess.run(
            [str(self.tool()), *words],
            capture_output=True,
            text=True,
            timeout=8,
            stdin=subprocess.DEVNULL,
        )
        return r.stdout.strip()

    def drop(self) -> None:
        shell, self.shell = self.shell, None
        if shell:
            shell.kill()


def hear(shell: subprocess.Popen, answers: queue.Queue) -> None:
    for line in shell.stdout or ():
        answers.put(line)
