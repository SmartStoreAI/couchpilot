# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The two browsers: our own, inside the Mac app (mac/browser.m), and the owner's Chrome, through the extension. Each
asks for work and gets a job when there is one. `call` hands out a job and waits for the answer. Ours is asked first;
Chrome is for what is in front of the owner, for a site that is signed in only there, and for a Mac without the app."""

import queue
import subprocess
import threading
import time
import uuid
from typing import Any

from .. import settings
from ..refusals import Refusal
from .adverts import Adverts
from .sites import sites

GONE = 40  # seconds without a word from a browser
WAKING = 15  # and what Chrome gets to answer once it has been opened
WAIT = 20  # an ask for work is kept open this long
TAKEN = 4  # a job is handed out again when nobody has said they have it


class Job:
    def __init__(self, op: str, timeout: float, args: dict):
        self.id = uuid.uuid4().hex
        self.until = time.time() + timeout
        self.op, self.args = op, args
        self.hosts = [s["host"] for s in sites()]  # the extension touches no other page
        self.handed: float | None = None
        self.taken = False
        self.done = threading.Event()
        self.answer: dict = {}

    def as_sent(self) -> dict:
        return {
            "id": self.id,
            "op": self.op,
            "until": self.until,
            "hosts": self.hosts,
            **self.args,
        }


class Line:
    """One browser's: the jobs waiting for it, and when it last asked or answered."""

    def __init__(self) -> None:
        self.jobs: queue.Queue[Job] = queue.Queue()
        self.seen = 0.0

    def answers(self, within: float) -> bool:
        return time.time() - self.seen < within


class Bridge:
    def __init__(self) -> None:
        self.own, self.chrome = Line(), Line()
        self.open: dict[str, Job] = {}
        self.in_chrome: set[str | None] = set()  # sites that are signed in there and not in ours
        self.sleepy: set[str | None] = set()  # sites whose player waits to be looked at
        self.adverts = Adverts()
        self.chrome_turn = threading.Lock()
        self.persons: dict[str, queue.Queue[bool]] = {}  # windows that wait for the person

    def answers(self, within: float) -> bool:
        """Has a browser been heard from in the last so many seconds?"""
        return self.own.answers(within) or self.chrome.answers(within)

    def line_for(self, op: str, tab: object, chrome: bool) -> Line:
        if tab is not None:  # a page stays with the browser that opened it
            return self.own if isinstance(tab, str) else self.chrome
        return self.chrome if chrome or op == "front" or not self.own.answers(GONE) else self.own

    def call(self, op: str, timeout: float = 45, chrome: bool = False, **args: Any) -> dict:
        line = self.line_for(op, args.get("tab"), chrome)
        if line is self.chrome and not line.answers(GONE):
            self.wake_chrome()
        with_adverts = args.pop("adverts", False)
        if (
            op == "open"
            and line is self.own
            and not with_adverts
            and (rules := self.adverts.file())
        ):
            args["rules"] = rules
        job = Job(op, timeout, args)
        self.open[job.id] = job
        line.jobs.put(job)
        try:
            while not job.done.wait(1):
                if time.time() > job.until:
                    problem = "Page took too long to load"
                    raise Refusal("browser_slow", problem, "Try again or use another page.")
                # Handed to a connection that was already dead: hand it out again.
                if job.handed and not job.taken and time.time() - job.handed > TAKEN:
                    job.handed = None
                    line.jobs.put(job)
        finally:
            self.open.pop(job.id, None)
        if "error" in job.answer:
            raise Refusal("browser_failed", job.answer["error"])
        if op == "open" and "tab" not in job.answer:
            raise Refusal(
                "browser_away",
                "Chrome is running an outdated CouchPilot TV extension",
                "Click the reload icon on the extension at chrome://extensions on your Mac.",
            )
        return job.answer

    def for_ours(self, op: str, **args: Any) -> dict:
        """What only our own browser does: signing in, and out."""
        if not self.own.answers(GONE):
            problem = "CouchPilot's app on your Mac isn't open"
            raise Refusal("browser_away", problem, "Open CouchPilot on your Mac, then try again.")
        return self.call(op, **args)

    def wait_for_person(self, host: str, wait: float, **args: Any) -> bool | None:
        """Shows the person this site in a window until they are done there. None: not within `wait` seconds."""
        word = self.persons[host] = queue.Queue()
        try:
            self.for_ours("sign_in", host=host, **args)
            return word.get(timeout=wait)
        except queue.Empty:
            return None
        finally:
            self.persons.pop(host, None)

    def person_done(self, host: str, passed: bool) -> None:
        if word := self.persons.get(host):
            word.put(passed)

    def wake_chrome(self) -> None:
        if not settings.stand_in():
            subprocess.run(["/usr/bin/open", "-g", "-a", "Google Chrome"], capture_output=True)
        end = time.time() + WAKING
        while not self.chrome.answers(GONE):
            if time.time() > end:
                raise Refusal(
                    "browser_away",
                    "CouchPilot TV extension isn't responding",
                    "Open Chrome on your Mac, or reload the extension at chrome://extensions.",
                )
            time.sleep(0.3)

    # --- the browsers' side ---
    def next(self, own: bool = False) -> dict:
        """The next job, or nothing after a while, so that the browser asks again."""
        line = self.own if own else self.chrome
        line.seen, end = time.time(), time.time() + WAIT
        while time.time() < end:
            try:
                job = line.jobs.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                break
            if job.until > time.time() and job.id in self.open:
                line.seen = job.handed = time.time()
                return job.as_sent()
        line.seen = time.time()
        return {}

    def done(self, body: dict, own: bool = False) -> None:
        """Word from a browser: that it has a job (`got`), or what came of it."""
        (self.own if own else self.chrome).seen = time.time()
        if body.get("got") in self.open:
            self.open[body["got"]].taken = True
            return
        job = self.open.get(str(body.get("id")))
        if not job:
            return
        result = body.get("result")
        error = str(body.get("error") or "nothing came back")[:300]
        job.answer = result if isinstance(result, dict) else {"error": error}
        job.done.set()
