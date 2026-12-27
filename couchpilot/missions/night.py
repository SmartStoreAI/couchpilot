# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Night: neighbour mode. A ceiling on the volume between two hours, which holds for the app, the agent and the TV's own
remote alike."""

from datetime import datetime
from typing import Any

from .. import store

USUAL = {"on": False, "from": 22, "to": 7, "ceiling": 18}


class Night:
    def __init__(self) -> None:
        self.rule = {**USUAL, **store.read("night.json", {})}

    def set(self, **new: Any) -> None:
        """Any of `on`, `from`, `to` and `ceiling`. None leaves one as it is."""
        rule = self.rule | {k: v for k, v in new.items() if k in self.rule and v is not None}
        self.rule = {
            "on": bool(rule["on"]),
            "from": int(rule["from"]) % 24,
            "to": int(rule["to"]) % 24,
            "ceiling": max(1, min(60, int(rule["ceiling"]))),
        }
        store.write("night.json", self.rule)

    def loosened_by(self, on: bool, ceiling: int | None, hours: dict[str, int | None]) -> bool:
        """Would this let more sound through than the rule does now?"""
        now = self.rule
        if not now["on"]:
            return False
        louder = ceiling is not None and ceiling > now["ceiling"]
        moved = any(hour is not None and int(hour) != now[when] for when, hour in hours.items())
        return not on or louder or moved

    def ceiling(self, hour: int | None = None) -> int | None:
        """The most the volume may be at this hour, or None when there is no limit."""
        start, end = self.rule["from"], self.rule["to"]
        hour = datetime.now().hour if hour is None else hour
        within = start <= hour < end if start < end else hour >= start or hour < end
        return self.rule["ceiling"] if self.rule["on"] and within else None

    def view(self) -> dict:
        return {**self.rule, "now": self.ceiling()}
