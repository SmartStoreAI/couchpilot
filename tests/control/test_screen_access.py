# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Screen Access, with a program that behaves like adb and a door that behaves like the TV's."""

import hashlib
import io
import socket
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from couchpilot import store
from couchpilot.control import adb, screen_access
from couchpilot.refusals import Refusal

FAKE = """#!/bin/sh
case "$1" in
  devices) echo "List of devices attached"; d="$(dirname "$0")"; [ ! -e "$d/soon" ] || { n=$(($(cat "$d/soon") - 1)); [ $n -gt 0 ] && echo $n > "$d/soon" || { rm "$d/soon"; echo device > "$d/says"; }; }; [ ! -s "$(dirname "$0")/says" ] || printf '127.0.0.1:%s\\t%s\\n' PORT "$(cat "$(dirname "$0")/says")";;
  connect) echo "connect $2" >> "$(dirname "$0")/log";;
  pair) [ "$3" = 123456 ] && echo "Successfully paired to $2" && echo device > "$(dirname "$0")/says" || echo "Failed: Wrong code";;
esac
"""


class Access(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tv = self.enterContext(socket.create_server(("127.0.0.1", 0)))
        self.port = self.tv.getsockname()[1]
        self.exe = self.dir / "platform-tools" / "adb"
        kept = self.kept = {}
        self.heard: dict[str, int] = {}
        for target, name, value in (
            (adb, "PORT", self.port),
            (adb, "OURS", self.exe),
            (adb, "program", lambda: str(self.exe) if self.exe.exists() else None),
            (adb, "found", {}),
            (adb, "looked", {}),
            (adb, "SETTLES", 1),
            (adb, "announced", lambda kind, host, wait=4: self.heard.get(kind)),
            (store, "write", kept.__setitem__),
            (store, "read", lambda name, empty: kept.get(name, empty)),
            (screen_access, "ROOT", self.dir),
        ):
            self.enterContext(mock.patch.object(target, name, value))
        (self.dir / "tools").mkdir()
        self.access = screen_access.ScreenAccess(lambda: "127.0.0.1")

    def put(self, says=""):
        self.exe.parent.mkdir(exist_ok=True)
        self.exe.write_text(FAKE.replace("PORT", str(self.port)))
        self.exe.chmod(0o755)
        (self.exe.parent / "says").write_text(says)

    def done(self):
        self.access.start()
        self.wait()

    def wait(self):
        end = time.monotonic() + 10
        while self.access.busy and time.monotonic() < end:
            time.sleep(0.01)

    def test_each_step(self):
        self.assertEqual(self.access.state(), "missing")
        self.put("unauthorized")
        self.done()
        self.assertEqual((self.access.state(), self.access.was_on()), ("asks", False))
        self.put("device")
        self.assertEqual((self.access.state(), self.access.was_on()), ("on", True))
        self.put("offline")
        self.assertEqual(self.access.state(), "off")
        self.tv.close()
        self.assertEqual((self.access.state(), self.access.was_on()), ("off", True), "it sleeps")

    def test_a_tv_that_takes_a_moment(self):
        """As the real one does: connected, then "offline" for a moment, then there."""
        self.put("offline")
        (self.exe.parent / "soon").write_text("3")
        self.done()
        self.assertEqual(self.access.state(), "on")

    def test_wireless_debugging(self):
        """A TV without the old port: found by what it announces, let in with the code on its screen."""
        with mock.patch.object(adb, "PORT", 1):  # nothing listens there
            self.put()
            self.done()
            self.assertEqual(self.access.state(), "off")
            self.heard[adb.CONNECT] = self.port
            self.done()
            self.assertEqual(self.access.state(), "unpaired")
            with self.assertRaises(Refusal):
                self.access.start("12")
            for port, code, then in (
                (None, "123456", "refused"),
                (5, "999999", "refused"),
                (5, "123456", "on"),
            ):
                self.heard[adb.PAIR] = port
                self.access.start(code)
                self.wait()
                self.assertEqual(self.access.state(), then, (port, code))
            self.assertEqual(self.kept[adb.MEMORY], {"on": True, "wireless": True})
            # After a restart of the TV the port is another one, and of the service nothing is remembered but that.
            adb.found.clear()
            self.assertEqual(adb.door("127.0.0.1"), None, "it looked a moment ago")
            adb.looked.clear()
            self.assertEqual(adb.door("127.0.0.1"), f"127.0.0.1:{self.port}")

    def test_the_download_is_checked(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as z:
            z.writestr("platform-tools/adb", "#!/bin/sh\n")
            z.writestr("platform-tools/NOTICE.txt", "theirs")
        there = self.dir / "there.zip"
        there.write_bytes(packed.getvalue())

        def curl(words, **k):
            Path(words[words.index("-o") + 1]).write_bytes(there.read_bytes())

        with mock.patch.object(screen_access.subprocess, "run", curl):
            self.tv.close()
            self.done()
            self.assertEqual((self.access.state(), self.exe.exists()), ("failed", False))
            right = hashlib.sha256(there.read_bytes()).hexdigest()
            with mock.patch.object(screen_access, "SUM", right):
                self.done()
        self.assertEqual((self.access.state(), self.exe.stat().st_mode & 0o777), ("off", 0o755))
        self.assertEqual([p.name for p in (self.dir / "tools").glob("*.zip")], [])

    def test_what_a_person_is_told(self):
        with self.assertRaises(Refusal) as r:
            adb.adb("shell", "true", host="127.0.0.1")
        self.assertEqual(r.exception.code, "missing_tool")
        self.assertIn("Screen Access", str(r.exception.__dict__))
