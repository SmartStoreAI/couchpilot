# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The conversation: one long talk with the AI, and the messages every phone and browser sees."""

import json
import re
import subprocess
import threading
import time
import uuid
from datetime import datetime
from typing import Any

from .. import settings, store
from ..browser.sites import sites
from ..control.apps import PAID, services
from ..libraries import connected
from ..refusals import Refusal
from . import minds
from .prompt import PROMPT, TODAY
from .tools import TOOLS

IDLE_MINUTES = 30
LONG_TALK = 40_000  # tokens; past this it is slow and dear to pick up again, so a fresh one starts with how it ended
KEPT, SHOWN = 200, 80  # messages on disk, and on the phone
MOST_WORDS = 4000
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def new_id() -> str:
    return str(uuid.uuid4())


class Chat:
    def __init__(self, couch):
        self.couch = couch
        self.lock, self.changed = threading.RLock(), threading.Condition()
        saved = store.read("chat.json", {})
        # What is kept.
        self.messages: list[dict] = saved.get("messages", [])
        self.id: str = saved.get("id") or new_id()  # the talk's name with the AI
        # Once it has begun, the AI has it too, and it can be picked up again.
        self.begun: bool = saved.get("begun", False)
        self.size: int = saved.get("size", 0)
        self.flown: str = saved.get("flown", "claude")  # whose AI it was with
        # What is under way.
        self.mind = minds.chosen()
        self.proc: subprocess.Popen | None = None
        self.busy = self.stopped = False
        self.only: tuple[str, ...] | None = None  # the tools of this turn, when not all of them
        self.brief: str | None = None  # what goes along with the next question
        self.turn = (
            0  # counts up with every question and every Stop, so that older work can see it is over
        )
        self.version = 0  # counts up with every change, for the phones that listen
        self.used = time.time()

    # --- what the phones see ---
    def touch(self, save: bool = False) -> None:
        with self.changed:
            self.version += 1
            self.changed.notify_all()
        if save:
            kept = ("id", "begun", "size", "flown")
            talk = {name: getattr(self, name) for name in kept}
            store.write("chat.json", {**talk, "messages": self.messages[-KEPT:]})

    def snapshot(self) -> dict:
        return {
            "messages": self.messages[-SHOWN:],
            "busy": self.busy,
            "version": self.version,
        }

    def wait(self, seen: int, timeout: float = 15) -> int:
        """Until something has changed since that version."""
        with self.changed:
            self.changed.wait_for(lambda: self.version != seen, timeout)
            return self.version

    def attach(self, **extra: Any) -> None:
        """Something under his answer: cards, a question, what he is doing."""
        with self.lock:
            answer = self.answer()
            if answer is not None:
                answer.update(extra)
        self.touch()

    def answer(self) -> dict | None:
        """The message he is writing."""
        last = self.messages[-1] if self.messages else None
        return last if last and last["role"] == "agent" else None

    def last_asked(self) -> str:
        """What the person said last, themselves: not what the app wrote with guests' words in it."""
        theirs = (m for m in reversed(self.messages) if m["role"] == "you" and not m.get("app"))
        return next(theirs, {"text": ""})["text"]

    # --- starting him ---
    def spawn(self) -> None:
        self.mind = minds.chosen()
        if not self.mind.exe():
            problem = f"{self.mind.label} isn't installed on your Mac"
            raise Refusal("missing_tool", problem, "Connect it in Settings → AI Model.")
        earlier = None
        if self.begun and (self.size > LONG_TALK or self.flown != self.mind.id):
            # Another AI cannot pick up this one's talk either, but it is told how it went.
            self.forget_talk()
            earlier = [
                [m["role"], m["text"][:300]]
                for m in self.messages
                if m.get("text") and not m.get("app")
            ][-14:]
        if self.flown != self.mind.id:
            self.size, self.flown = 0, self.mind.id
        self.brief = household(earlier)
        prompt = f"{PROMPT}" + TODAY.format(today=f"{datetime.now():%A %d %B %Y}")
        tools_at = f"http://127.0.0.1:{settings.port()}/mcp"
        log = open(settings.state_dir() / "agent.log", "w")
        self.proc = self.mind.open(
            prompt, TOOLS, self.id, self.begun, tools_at, settings.key(), log
        )
        threading.Thread(target=self.read, args=(self.proc,), daemon=True).start()

    def forget_talk(self) -> None:
        self.id, self.begun, self.size = new_id(), False, 0

    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    def wake(self) -> None:
        """They have opened the chat: start him now, so that the first question need not wait for it."""
        with self.lock:
            if not self.busy and minds.chosen().keeps and not self.running():
                try:
                    self.spawn()
                    self.used = time.time()
                except (Refusal, OSError):
                    pass  # said when they ask something

    # --- a question ---
    def send(
        self, words: str, shot: bytes | None = None, only: tuple[str, ...] | None = None
    ) -> None:
        """`only`: a message written by the app with strangers' words in it. It lifts no limits, and that turn gets just
        the tools named."""
        with self.lock:
            if self.busy:
                raise Refusal("busy", "Still working on your last request")
            words = CONTROL.sub(" ", words).strip()[:MOST_WORDS]
            if not words:
                raise Refusal("missing_argument", "Enter a question or request first")
            try:
                now = self.couch.context()
            except Refusal:
                now = "the TV is off or not answering"
            exact = " The picture is that exact moment." if shot and minds.chosen().keeps else ""
            said = f"[On the TV: {now}.{exact}]\n{words}"
            mine = {"role": "you", "text": words, **({"app": True} if only else {})}
            self.only = only
            if shot:
                mine["shot"] = self.couch.keep_shot(shot)
            if not self.running() or not self.mind.keeps or self.mind is not minds.chosen():
                self.end()
                self.spawn()
            if self.brief:
                said, self.brief = f"<household>{self.brief}</household>\n{said}", None
            self.messages += [mine, {"role": "agent", "text": "", "doing": ""}]
            self.busy, self.stopped, self.used = True, False, time.time()
            self.turn += 1
            try:
                assert self.proc
                self.mind.say(self.proc, said, shot)
            except OSError:
                self.finish("The agent could not start. Try again.")
        self.touch(save=True)

    # --- his answer ---
    def read(self, proc: subprocess.Popen) -> None:
        """Follows one process for as long as it is the one that answers."""
        mind, answer = self.mind, Answer(self)
        heard = False
        for line in proc.stdout or ():
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if proc is not self.proc:
                return
            if not isinstance(message, dict):
                continue
            for what, *more in mind.hear(message):
                if what == "begun":
                    self.id = more[0] or self.id
                    if not heard:
                        heard = self.begun = True
                        self.touch(save=True)
                elif what == "done":
                    trouble, size = more
                    if trouble == "lost":
                        self.id, self.begun = new_id(), False
                        self.end()
                        self.finish("That conversation was lost. Ask again to start a fresh one.")
                        return
                    self.begun, self.size = True, size or self.size
                    self.finish(f"{mind.label} could not answer: {trouble}" if trouble else None)
                else:
                    answer.add(what, more[0])
        if proc is self.proc and self.busy:
            if heard:
                self.finish(f"{mind.label} stopped. Ask again to continue.")
            else:
                self.id, self.begun = new_id(), False  # this conversation cannot be picked up again
                problem = f"{mind.label} couldn't start. Try again, or check Settings → AI Model."
                self.finish(problem)

    def finish(self, problem: str | None = None) -> None:
        with self.lock:
            answer = self.messages[-1]
            answer["doing"] = ""
            if problem and answer["role"] == "agent" and not self.stopped:
                answer["problem"] = problem
            if self.stopped and not answer.get("text"):
                answer["text"] = "Stopped."
            self.busy, self.used = False, time.time()
        self.touch(save=True)

    # --- ending it ---
    def stop(self) -> None:
        """Break off the answer, keep the conversation."""
        if not self.busy or not self.proc:
            return
        self.stopped = True
        self.turn += 1
        with self.lock:
            self.messages[-1].pop("confirm", None)
        self.couch.questions.let_go()
        try:
            if not self.mind.hush(self.proc):
                self.end()
                self.finish()
        except OSError:
            pass

    def end(self) -> None:
        """Ends his process. The talk is picked up again with the next question."""
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            proc.terminate()

    def new(self) -> None:
        with self.lock:
            self.end()
            self.turn += 1
            self.id, self.begun, self.busy = new_id(), False, False
            self.messages = []
        self.touch(save=True)

    def rest(self) -> None:
        """An idle session holds memory for nothing; it picks up again with the next question."""
        while True:
            time.sleep(60)
            with self.lock:
                idle = time.time() - self.used > IDLE_MINUTES * 60
                if self.proc and not self.busy and idle:
                    self.end()


class Answer:
    """Puts what he says into the message he is writing."""

    def __init__(self, chat: Chat):
        self.chat = chat
        self.fresh = False  # the next words start a paragraph
        self.shown = 0.0

    def add(self, what: str, words: Any) -> None:
        with self.chat.lock:
            message = self.chat.answer()
        if message is None:
            return
        if what == "doing":
            message["doing"], self.fresh = words or "", True
            self.chat.touch()
        elif what == "new":
            self.fresh = True
        elif what == "text":
            if self.fresh and message["text"]:
                message["text"] = message["text"].rstrip() + "\n\n"
            self.fresh, message["doing"] = False, ""
            message["text"] += words
            if time.time() - self.shown > 0.08:  # as fast as anyone reads, and no faster
                self.shown = time.time()
                self.chat.touch()


NOTED, HOSTS = 8, 150  # sites he is told of with their notes, and by name alone


def household(earlier: list | None) -> str:
    """What he knows of them. Notes and titles come from web pages, so they travel as data with the next question, not
    as part of the orders."""
    known: dict[str, Any] = {}
    if earlier is not None:
        known["said_earlier"] = earlier
    pays_for = services()
    if pays_for is not None:
        known["pays_for"] = pays_for
        known["does_not_have"] = [service for service in PAID if service not in pays_for]
    known["libraries"] = [library["name"] for library in connected.listed()]
    every = sites()
    # With many sites their notes would drown everything else: each comes with its page, when he opens that.
    known["saved_sites"] = (
        [{"host": s["host"], "note": s["note"]} for s in every]
        if len(every) <= NOTED
        else [s["host"] for s in every[:HOSTS]]
    )
    known["how_many_sites"] = len(every)
    known["watched_lately"] = [
        [h["when"][:10], h["title"], h["from"]] for h in store.read("history.json", [])[-12:]
    ]
    known["told_you"] = store.read("taste.json", [])
    return json.dumps(known, ensure_ascii=False).replace("<", "\\u003c")
