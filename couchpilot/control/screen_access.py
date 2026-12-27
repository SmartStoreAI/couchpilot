# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Screen Access: what Spudnik needs to read the TV's own screen. It has two halves, USB or Wireless debugging on the
TV and Google's adb on this Mac. The person starts both from the app, which shows Google's terms first."""

import fcntl
import hashlib
import re
import subprocess
import threading
import zipfile
from collections.abc import Callable

from .. import store
from ..refusals import Refusal
from ..settings import ROOT
from . import adb

VERSION = "platform-tools_r37.0.3-darwin.zip"
SUM = "df21339b9371fef9b19264404338dc686f59a88a1dce634b963da344909001d6"
URL = f"https://dl.google.com/android/repository/{VERSION}"


def fetch() -> None:
    """adb alone, out of Google's own download (17 MB)."""
    adb.OURS.parent.mkdir(parents=True, exist_ok=True)
    zipped = ROOT / "tools" / VERSION
    with open(f"{zipped}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if adb.program():
            return
        try:
            get = ["/usr/bin/curl", "-fsSL", "--proto", "=https", "--retry", "2", "-m", "600"]
            subprocess.run([*get, "-o", zipped, URL], check=True, capture_output=True)
            if hashlib.sha256(zipped.read_bytes()).hexdigest() != SUM:
                raise ValueError("checksum mismatch")
            with zipfile.ZipFile(zipped) as z:
                part = adb.OURS.with_suffix(".part")
                part.write_bytes(z.read("platform-tools/adb"))
                adb.OURS.with_name("NOTICE.txt").write_bytes(z.read("platform-tools/NOTICE.txt"))
            part.chmod(0o755)
            part.rename(adb.OURS)
        finally:
            zipped.unlink(missing_ok=True)


class ScreenAccess:
    def __init__(self, host: Callable[[], str]):
        self.host = host
        self.lock = threading.Lock()
        self.busy, self.problem = False, ""

    def start(self, code: str = "") -> None:
        """Gets adb when it is missing, and knocks on the TV, which then asks the person. With a code: pairs first."""
        if code and not re.fullmatch(r"\d{6}", code):
            raise Refusal("invalid_value", "Enter the 6-digit code shown on your TV")
        with self.lock:
            if self.busy:
                return
            self.busy, self.problem = True, ""
        try:
            threading.Thread(target=self.work, args=(self.host(), code), daemon=True).start()
        except Refusal:
            self.busy = False
            raise

    def work(self, host: str, code: str) -> None:
        try:
            if not adb.program():
                fetch()
            if code and not adb.pair(host, code):
                self.problem = "refused"
            elif tv := adb.door(host, look=True):
                adb.knock(tv)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError):
            self.problem = "failed"
        finally:
            self.busy = False

    def state(self) -> str:
        """getting, failed, refused (the code), missing (no adb yet), off (the TV does not answer), unpaired (it wants
        a code), asks (it waits for a yes) or on"""
        if self.busy:
            return "getting"
        if not adb.program():
            return self.problem or "missing"
        now = adb.standing(self.host())
        if self.problem and now not in (
            "on",
            "asks",
        ):  # a TV that lets us in has forgiven what went wrong
            return self.problem
        self.problem = ""
        if now == "on":
            store.write(adb.MEMORY, {"on": True, "wireless": self.host() in adb.found})
        return now

    def was_on(self) -> bool:
        """Set up once is set up: a TV that sleeps is not asked about it again."""
        return bool(store.read(adb.MEMORY, {}).get("on"))
