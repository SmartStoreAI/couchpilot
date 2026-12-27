# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Asking the people on the couch: a question goes to their phones, and whoever asked waits for the tap."""

import threading
import uuid
from collections.abc import Callable

PATIENCE = 90  # seconds


class Question:
    def __init__(self, label: str, asked_by: str | None):
        self.id = uuid.uuid4().hex
        self.label = label
        self.asked_by = (
            asked_by  # somebody else's agent; None is Spudnik, whose questions stand in the chat
        )
        self.yes: bool | None = None  # nobody has answered
        self.settled = threading.Event()

    def answer(self, yes: bool) -> None:
        self.yes = yes
        self.settled.set()


class Questions:
    def __init__(self) -> None:
        self.open: dict[str, Question] = {}

    def ask(
        self, label: str, asked_by: str | None, show: Callable[[Question | None], None]
    ) -> bool | None:
        """True only for a tap on Yes, None when nobody answered. `show` puts the question up, and with None
        takes it down again."""
        question = Question(label, asked_by)
        self.open[question.id] = question
        try:
            show(question)
            question.settled.wait(PATIENCE)
        finally:
            self.open.pop(question.id, None)
        show(None)
        return question.yes

    def answer(self, id_: str | None, yes: bool) -> None:
        question = self.open.get(id_ or "")
        if question:
            question.answer(yes)

    def let_go(self) -> None:
        """Nobody waits any longer: whoever asked goes on without a yes."""
        for question in list(self.open.values()):
            question.settled.set()

    def for_the_front(self) -> dict | None:
        """The one the page shows wherever the person is: an outside agent's, under its own name. Spudnik's too, marked
        as `chat`: it stands in the chat, so the page leaves it out there."""
        for question in list(self.open.values()):
            if not question.settled.is_set():
                who = question.asked_by or "Spudnik"
                about: dict[str, str | bool] = {
                    "id": question.id,
                    "label": f"{who}: {question.label}",
                }
                return about if question.asked_by else {**about, "chat": True}
        return None
