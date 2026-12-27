# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What is in front of the person on the Mac."""

import re
import subprocess
import tempfile
from pathlib import Path

from ..refusals import Refusal

FINDER = """set out to ""
repeat with f in (get selection)
set out to out & POSIX path of (f as alias) & linefeed
end repeat
return out"""
# By bundle id: the program's name, and what makes it say which file is open and, for players, how far it is.
OPEN = {
    "com.apple.Preview": ("Preview", "return path of front document"),
    "com.apple.QuickTimePlayerX": (
        "QuickTime Player",
        "return (POSIX path of (file of front document as alias)) & linefeed & "
        "(current time of front document)",
    ),
    "org.videolan.vlc": ("VLC", "return (path of current item) & linefeed & (current time)"),
}
EXPORTING = 90  # seconds
NOT_ALLOWED = "-1743"  # macOS's number for a person who has said no


def front() -> tuple[str | None, str | None]:
    """(bundle id, name) of the program in front."""
    ask = "/usr/bin/lsappinfo"
    asn = subprocess.run([ask, "front"], capture_output=True, text=True, timeout=5).stdout.strip()
    about = [ask, "info", "-only", "bundleid,name", asn]
    out = subprocess.run(about, capture_output=True, text=True, timeout=5).stdout

    def first(*patterns: str) -> str | None:
        found = (re.search(pattern, out) for pattern in patterns)
        return next((m[1] for m in found if m), None)

    id_ = first(r'"?bundleID"?="([^"]+)"', r'CFBundleIdentifier"="([^"]+)"')
    return id_, first(r'^"([^"]+)" ASN', r'LSDisplayName"="([^"]+)"')


def script(app: str, words: str, wait: float = 20) -> str:
    """Asks a program something. macOS lets the person decide, once for each program."""
    told = f'tell application "{app}"\n{words}\nend tell'
    try:
        r = subprocess.run(
            ["/usr/bin/osascript", "-e", told],
            capture_output=True,
            text=True,
            timeout=wait,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as e:
        problem = f"macOS needs permission for CouchPilot to access {app}"
        hint = "Click Allow on your Mac, then try again."
        raise Refusal("not_confirmed", problem, hint) from e
    if NOT_ALLOWED in r.stderr:
        raise Refusal(
            "not_confirmed",
            f"CouchPilot doesn't have permission for {app}",
            "On your Mac, go to System Settings → Privacy & Security → Automation → CouchPilot.",
        )
    return r.stdout.strip() if r.returncode == 0 else ""


def files_in_front(app: str) -> tuple[list[str], int | None]:
    """What is chosen or open there: ([paths], seconds into it). The last is for players."""
    if app == "com.apple.finder":
        return [line for line in script("Finder", FINDER).splitlines() if line], None
    if app in OPEN:
        path, _, at = script(*OPEN[app]).partition("\n")
        seconds = int(float(at)) if re.fullmatch(r"[\d.]+", at.strip()) else None
        return [path] if path.startswith("/") else [], seconds
    if app == "com.apple.Photos":
        folder = tempfile.mkdtemp(prefix="couch-photos-")
        script("Photos", f'export (get selection) to POSIX file "{folder}"', EXPORTING)
        return sorted(str(p) for p in Path(folder).iterdir()), None
    if app == "com.apple.iWork.Keynote":
        slides = Path(tempfile.mkdtemp(prefix="couch-keynote-")) / "slides.pdf"
        script("Keynote", f'export front document to POSIX file "{slides}" as PDF', EXPORTING)
        return [str(slides)] if slides.exists() else [], None
    return [], None
