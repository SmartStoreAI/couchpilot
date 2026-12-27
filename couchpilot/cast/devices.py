# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Which TV: finding them, choosing one, connecting to it."""

from .. import settings, store
from ..refusals import Refusal
from ..words import UNSAFE
from .google_cast import CastTV, quiet_library
from .stand_in import StandInTV
from .tv import TV


def connect(wait: float = 8) -> TV:
    return StandInTV(wait) if settings.stand_in() else CastTV(wait)


def devices(wait: float = 6) -> list[dict]:
    """The Cast TVs on this network: [{name, model, chosen}]. Speakers and groups are left out."""
    stand_ins = {("Bedroom TV", "Stand-in"), ("Den TV", "Stand-in")}
    found = stand_ins if settings.stand_in() else discover(wait)
    chosen = settings.env("TV_NAME")
    return [{"name": n, "model": m, "chosen": n == chosen} for n, m in sorted(found) if n]


def discover(wait: float) -> set[tuple[str, str]]:
    from pychromecast import dial
    from pychromecast.discovery import discover_chromecasts

    quiet_library()
    try:
        seen, browser = discover_chromecasts(timeout=wait)
    except OSError as e:
        problem = f"Network unavailable ({e.strerror})"
        raise Refusal("tv_unreachable", problem, next=["tv devices"]) from e
    # The announcement leaves out whether a device has a screen; it has to be asked while discovery is still on.
    kinds = [
        (d, d.cast_type or dial.get_cast_type(d, zconf=browser.zc, timeout=4).cast_type)
        for d in seen
    ]
    browser.stop_discovery()
    return {
        (UNSAFE.sub("", d.friendly_name or ""), UNSAFE.sub("", d.model_name or ""))
        for d, kind in kinds
        if kind not in ("audio", "group")
    }


def choose(name: str, dry: bool = False) -> str:
    """Keep the TV to use. Returns "updated" or "unchanged"."""
    if name not in [d["name"] for d in devices()]:
        raise Refusal(
            "not_found",
            f'no TV named "{name}" on this network',
            "Turn it on, and use its name exactly as listed.",
            ["tv devices"],
        )
    if settings.config().get("tv_name") == name:
        return "unchanged"
    if not dry:
        store.write("config.json", {**settings.config(), "tv_name": name})
    return "updated"
