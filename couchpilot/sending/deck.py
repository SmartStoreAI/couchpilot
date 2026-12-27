# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Pictures or pages, one at a time on the TV."""

import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from ..cast.file_server import Files, Server, make_server
from ..refusals import Refusal

PAGES = Path(__file__).with_name("pages.js")
SWITCHING = 12  # seconds in which the TV may still say what was on before
SLOWEST = 60  # seconds for each, when it turns by itself


class Deck:
    def __init__(self, couch):
        self.couch, self.lock = couch, threading.RLock()
        self.run = 0  # counts the decks, so that work for an earlier one sees it is over
        self.server: Server | None = None
        self.folder: Path | None = None
        self.clear()

    def clear(self) -> None:
        if self.server:
            threading.Thread(target=close, args=(self.server,), daemon=True).start()
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)
        self.title, self.of, self.at = "", 0, 0
        self.server, self.folder, self.base = None, None, ""
        self.files: Files = {}
        self.auto, self.shown = 0, 0.0
        self.run += 1

    def open(self, what: Path | list[Path]) -> None:
        """A PDF, or photos."""
        with self.lock:
            self.clear()
            self.folder = Path(tempfile.mkdtemp(prefix="couch-deck-"))
            if isinstance(what, Path):
                self.open_pdf(what)
            else:
                self.open_photos(what)
            tv = self.couch.link.get()
            self.server = make_server(tv.lan_ip(), tv.host, self.files)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            self.base = f"http://{tv.lan_ip()}:{self.server.server_port}"
            self.show(0)

    # Only what is seen first is made at once; the rest follows while it is on.
    def open_pdf(self, pdf: Path) -> None:
        self.title, self.of = pdf.stem[:60], self.draw_pages(pdf, 0, 2)
        if not self.of:
            hint = "It may be password-protected."
            raise Refusal("not_a_video", "Couldn't open that PDF", hint)
        threading.Thread(target=self.draw_pages, args=(pdf, 2, self.of), daemon=True).start()

    def open_photos(self, photos: list[Path]) -> None:
        self.of = len(photos)
        self.title = f"{self.of} photos" if self.of > 1 else photos[0].stem[:60]
        self.draw_photo(photos[0], 0)
        threading.Thread(target=self.draw_rest, args=(photos, self.run), daemon=True).start()

    def draw_pages(self, pdf: Path, first: int, last: int) -> int:
        """Turns pages of a PDF into pictures. Returns how many it has."""
        script = ["/usr/bin/osascript", "-l", "JavaScript", str(PAGES)]
        r = subprocess.run(
            [*script, str(pdf), str(self.folder), str(first), str(last)],
            capture_output=True,
            text=True,
            timeout=600,
            stdin=subprocess.DEVNULL,
        )
        count = r.stdout.strip()
        return int(count) if count.isdigit() else 0

    def draw_photo(self, photo: Path, n: int) -> None:
        half = self.picture(n).with_suffix(".part")
        size = ["--resampleHeightWidthMax", "1920"]
        jpeg = ["-s", "format", "jpeg", "-s", "formatOptions", "85", *size]
        command = ["/usr/bin/sips", *jpeg, str(photo), "--out", str(half)]
        subprocess.run(command, capture_output=True, timeout=60)
        if half.exists():
            half.rename(self.picture(n))

    def draw_rest(self, photos: list[Path], run: int) -> None:
        for n, photo in enumerate(photos):
            if self.run != run:
                return
            if n:
                self.draw_photo(photo, n)

    def picture(self, n: int) -> Path:
        assert self.folder
        return self.folder / f"{n:04}.jpg"

    # --- on the TV ---
    def show(self, n: int) -> None:
        with self.lock:
            if not self.of:
                raise Refusal("nothing_playing", "No slideshow is currently on the TV")
            n = max(0, min(self.of - 1, n))
            picture, end = self.picture(n), time.time() + 15
            while not picture.exists():
                if time.time() > end:
                    raise Refusal("no_picture", "That page isn't ready yet")
                time.sleep(0.05)
            address = f"/{os.urandom(12).hex()}.jpg"
            self.files.clear()  # only the page that is showing can be fetched
            self.files[address] = (picture, "image/jpeg")
            self.couch.link.get().show(self.base + address, f"{self.title}, {n + 1} of {self.of}")
            self.at, self.shown = n, time.time()

    def step(self, by: int) -> None:
        self.show(self.at + (1 if by > 0 else -1))

    def play(self, seconds: float) -> None:
        """Turns by itself, from the last picture back to the first. 0 stops that."""
        self.auto = max(0, min(SLOWEST, int(seconds)))
        if self.auto:
            threading.Thread(target=self.turn, args=(self.auto, self.run), daemon=True).start()

    def turn(self, every: int, run: int) -> None:
        while True:
            time.sleep(0.5)
            with self.lock:  # so that it is still this deck when the next one is shown
                if self.auto != every or self.run != run:
                    return
                if time.time() - self.shown < every:
                    continue
                try:
                    self.show((self.at + 1) % self.of)
                except Refusal:
                    self.auto = 0

    def view(self, url: str | None) -> dict | None:
        """For the phone. Over as soon as the TV shows something else than `url` of ours."""
        settled = self.shown and time.time() - self.shown > SWITCHING
        if self.of and settled and self.base and not str(url or "").startswith(self.base):
            self.clear()
        if not self.of:
            return None
        return {"title": self.title, "at": self.at + 1, "of": self.of, "auto": self.auto}

    def stop(self) -> None:
        with self.lock:
            self.clear()
        self.couch.link.get().do("stop")


def close(server: Server) -> None:
    server.shutdown()
    server.server_close()
