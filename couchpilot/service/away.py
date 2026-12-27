# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Away from home: the person's own Tailscale network, which also encrypts."""

import json
import os
import re
import shutil
import subprocess

from .. import settings
from ..refusals import Refusal

PORT = 8767  # one of our own: whatever else this Mac serves there stays as it is
ALSO_IN = ":/usr/local/bin:/opt/homebrew/bin"
IN_ITS_APP = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


def tailscale(*args: str) -> subprocess.CompletedProcess | None:
    exe = shutil.which("tailscale", path=os.environ.get("PATH", "") + ALSO_IN)
    if not exe:
        if not os.path.exists(IN_ITS_APP):
            return None
        exe = IN_ITS_APP
    try:
        return subprocess.run(
            [exe, *args], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL
        )
    except subprocess.TimeoutExpired as e:
        # It waits for something, and has said for what: often a page where the person allows it once.
        parts = [
            p.decode("utf-8", "replace") if isinstance(p, bytes) else p or ""
            for p in (e.stdout, e.stderr)
        ]
        return subprocess.CompletedProcess(args, 1, "", "\n".join(parts))
    except OSError:
        return None


def said(*args: str) -> dict:
    """What it answers in JSON, or nothing when it does not."""
    r = tailscale(*args)
    try:
        return json.loads(r.stdout or "{}") if r else {}
    except ValueError:
        return {}


def ours() -> str:
    return f"http://127.0.0.1:{settings.port()}"


def away() -> dict:
    """{installed, running, on, url}: how it stands, and the address from outside when it is on."""
    status = tailscale("status", "--json")
    if status is None:
        return {"installed": False, "running": False, "on": False, "url": None}
    try:
        about = json.loads(status.stdout)
    except ValueError:
        about = {}
    name = ((about.get("Self") or {}).get("DNSName") or "").rstrip(".")
    served = said("serve", "status", "--json").get("Web", {}).get(f"{name}:{PORT}", {})
    on = any(h.get("Proxy") == ours() for h in (served.get("Handlers") or {}).values())
    return {
        "installed": True,
        "running": about.get("BackendState") == "Running" and bool(name),
        "on": on,
        "url": f"https://{name}:{PORT}" if on else None,
    }


def set_away(on: bool) -> None:
    door = f"--https={PORT}"
    r = tailscale("serve", "--bg", door, ours()) if on else tailscale("serve", door, "off")
    if r is None or r.returncode:
        why = (r.stderr or r.stdout).strip() if r else ""
        if page := re.search(r"https://login\.tailscale\.com/\S+", why):
            hint = f"Allow it once at {page[0]} and turn this on again."
            raise Refusal("app_failed", "Tailscale needs your permission first", hint)
        hint = (
            why.splitlines()[-1][:200]
            if why
            else "Open Tailscale on the Mac and check that it is connected."
        )
        raise Refusal("app_failed", "Couldn't update Tailscale", hint)
