# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Stands in for the TV's remote connection beside a stand-in TV, and notes what it was sent."""

import json
from pathlib import Path


class NoClicker:
    def __init__(self, folder: Path):
        self.sent = folder / "sent.jsonl"

    def note(self, *what) -> None:
        with open(self.sent, "a") as f:
            f.write(json.dumps(what) + "\n")

    def status(self) -> dict:
        return {"paired": True, "connected": True, "on": True, "app": None}

    def keys(self, names):
        self.note("keys", names)

    def hold(self, key, down):
        self.note("hold", key, down)

    def text(self, words):
        self.note("text", words)

    def launch(self, what):
        self.note("launch", what)

    def pair_start(self):
        self.note("pair")

    def pair_finish(self, code):
        self.note("code", code)
