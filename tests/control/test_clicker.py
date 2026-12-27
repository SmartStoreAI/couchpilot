# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The remote, against a stand-in TV that speaks the real protocol over TLS."""

import asyncio
import hashlib
import os
import shutil
import socket
import ssl
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path

from androidtvremote2.certificate_generator import generate_selfsigned_cert
from androidtvremote2.polo_pb2 import OuterMessage
from androidtvremote2.remotemessage_pb2 import RemoteDirection, RemoteKeyCode, RemoteMessage
from cryptography import x509
from google.protobuf.internal.decoder import _DecodeVarint
from google.protobuf.internal.encoder import _VarintBytes

from couchpilot import refusals
from couchpilot.control import clicker, keys

ROOT = Path(tempfile.mkdtemp(prefix="clicker-test-"))


def tearDownModule():
    shutil.rmtree(ROOT)


def until(what, wait=8):
    end = time.time() + wait
    while time.time() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


class TV:
    """Two TLS ports, as on the real one. `trusts` is the client certificate file it lets in."""

    def __init__(self, folder, trusts):
        self.folder, self.trusts, self.got, self.lines, self.ports, self.servers = (
            Path(folder),
            Path(trusts),
            [],
            [],
            [0, 0],
            [],
        )
        self.quiet, self.reject, self.no = False, False, None
        self.tries, self.code = 0, None
        self.new_identity()
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def new_identity(self):
        for name, data in zip(("tv.crt", "tv.key"), generate_selfsigned_cert("atvremote/x")):
            (self.folder / name).write_bytes(data)

    def do(self, job):
        return asyncio.run_coroutine_threadsafe(job, self.loop).result(10)

    def on(self):
        self.do(self._on())
        return self

    def off(self):
        self.do(self._off())

    def context(self, strict):
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.load_cert_chain(self.folder / "tv.crt", self.folder / "tv.key")
        if strict:
            c.verify_mode = ssl.CERT_REQUIRED
            c.load_verify_locations(
                self.folder / "tv.crt" if self.reject or not self.trusts.exists() else self.trusts
            )
        return c

    async def _on(self):
        for i, serve in enumerate((self.control, self.pair)):
            if self.reject and i == 0:
                self.no = socket.create_server(("127.0.0.1", self.ports[0]))
                threading.Thread(
                    target=self.say_no, args=(self.no, self.context(True)), daemon=True
                ).start()
                continue
            s = await asyncio.start_server(
                serve, "127.0.0.1", self.ports[i], ssl=self.context(i == 0), backlog=20
            )
            self.ports[i] = s.sockets[0].getsockname()[1]
            self.servers.append(s)

    async def _off(self):
        for s in self.servers:
            s.close()
        if self.no:
            self.no.close()
            self.no = None
            await asyncio.sleep(0.3)  # its thread lets the port go
        for w in self.lines:
            w.transport.abort()
        self.servers, self.lines = [], []

    def say_no(self, door, context):
        """Refuses as the real TV does, with a TLS alert. asyncio's own server hangs up before the alert is sent."""
        door.settimeout(0.1)
        while True:
            try:
                line, _ = door.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            line.settimeout(3)
            try:
                context.wrap_socket(line, server_side=True)
            except OSError:
                time.sleep(0.1)
                line.close()

    @staticmethod
    def send(w, m):
        w.write(_VarintBytes(m.ByteSize()) + m.SerializeToString())

    @staticmethod
    async def read(r, kind):
        head = b""
        while True:
            head += await r.readexactly(1)
            if head[-1] < 128:
                break
        m = kind()
        m.ParseFromString(await r.readexactly(_DecodeVarint(head, 0)[0]))
        return m

    async def control(self, r, w):
        self.lines.append(w)
        self.tries += 1
        hello = RemoteMessage()
        hello.remote_configure.code1 = 622
        self.send(w, hello)
        start = RemoteMessage()
        start.remote_start.started = True
        app = RemoteMessage()
        app.remote_ime_key_inject.app_info.app_package = "com.netflix.ninja"
        self.send(w, start)
        self.send(w, app)

        async def ping():
            while True:
                await asyncio.sleep(0.2)
                if not self.quiet:
                    p = RemoteMessage()
                    p.remote_ping_request.val1 = 1
                    self.send(w, p)

        beat = asyncio.create_task(ping())
        try:
            while True:
                m = await self.read(r, RemoteMessage)
                if m.HasField("remote_key_inject"):
                    self.got.append(
                        (
                            RemoteKeyCode.Name(m.remote_key_inject.key_code)[8:],
                            RemoteDirection.Name(m.remote_key_inject.direction),
                        )
                    )
                elif m.HasField("remote_ime_batch_edit"):
                    self.got.append(
                        ("text", m.remote_ime_batch_edit.edit_info[0].text_field_status.value)
                    )
                elif m.HasField("remote_app_link_launch_request"):
                    self.got.append(("open", m.remote_app_link_launch_request.app_link))
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            beat.cancel()
            w.close()

    async def pair(self, r, w):
        self.lines.append(w)
        reply = lambda: OuterMessage(protocol_version=2, status=OuterMessage.STATUS_OK)
        numbers = lambda f: (lambda n: [n.n, n.e])(
            x509.load_pem_x509_certificate(f.read_bytes()).public_key().public_numbers()
        )
        try:
            while True:
                m, a = await self.read(r, OuterMessage), reply()
                if m.HasField("pairing_request"):
                    a.pairing_request_ack.SetInParent()
                elif m.HasField("options"):
                    a.options.SetInParent()
                elif m.HasField("configuration"):
                    tail = os.urandom(2)
                    self.secret = hashlib.sha256(
                        b"".join(
                            n.to_bytes((n.bit_length() + 7) // 8, "big")
                            for n in numbers(self.trusts) + numbers(self.folder / "tv.crt")
                        )
                        + tail
                    ).digest()
                    self.code = (self.secret[:1] + tail).hex().upper()
                    a.configuration_ack.SetInParent()
                elif m.HasField("secret"):
                    assert m.secret.secret == self.secret
                    a.secret_ack.secret = self.secret
                self.send(w, a)
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            w.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=ROOT))
        self.tv = TV(self.dir, self.dir / "c/clicker.crt").on()
        self.host, self.made = "127.0.0.1", []
        clicker.SILENT = 2

    def tearDown(self):
        for c in self.made:
            c.close()
        self.tv.off()

    def new(self, host=None):
        c = clicker.Clicker(self.dir / "c", host or (lambda: self.host), tuple(self.tv.ports))
        c.adb.tool = lambda: None
        self.made.append(c)
        return c

    def pair(self):
        c = self.new()
        c.pair_start()
        self.tv.off()
        self.tv.on()  # the control port learns the new certificate, as the TV does
        c.pair_start()
        c.pair_finish(self.tv.code)
        self.assertTrue(until(lambda: c.status()["connected"]), c.status())
        return c

    def code(self, code, f, *a):
        with self.assertRaises(refusals.Refusal) as r:
            f(*a)
        self.assertEqual(r.exception.code, code, r.exception.message)
        self.assertIn(code, refusals.EXITS | refusals.APP_EXITS)


class Keys(Case):
    def test_pair_then_press(self):
        c = self.new()
        self.assertEqual(c.status(), {"paired": False, "connected": False, "on": None, "app": None})
        self.code("not_paired", c.keys, ["ok"])
        self.code("not_paired", c.text, "x")
        c = self.pair()
        self.assertTrue(until(lambda: c.status()["app"]))
        self.assertEqual(
            c.status(), {"paired": True, "connected": True, "on": True, "app": "com.netflix.ninja"}
        )
        t = time.time()
        c.keys(["right", "right", "ok"])
        c.keys(["back"])
        self.assertLess(time.time() - t, 0.05, "returns at once")
        c.hold("ok", True)
        c.hold("ok", False)
        c.text("phở 🍜")
        c.launch("https://www.netflix.com/title/1")
        c.launch("com.netflix.ninja")
        self.assertTrue(until(lambda: len(self.tv.got) == 9), self.tv.got)
        self.assertEqual(
            self.tv.got,
            [
                ("DPAD_RIGHT", "SHORT"),
                ("DPAD_RIGHT", "SHORT"),
                ("DPAD_CENTER", "SHORT"),
                ("BACK", "SHORT"),
                ("DPAD_CENTER", "START_LONG"),
                ("DPAD_CENTER", "END_LONG"),
                ("text", "phở 🍜"),
                ("open", "https://www.netflix.com/title/1"),
                ("open", "market://launch?id=com.netflix.ninja"),
            ],
        )
        self.code("invalid_value", c.keys, ["ok", "explode"])
        self.code("invalid_value", c.launch, "rm -rf /")
        self.code("missing_argument", c.text, "")
        for n in keys.KEYS:
            c.keys([n])
        self.assertTrue(until(lambda: len(self.tv.got) == 9 + len(keys.KEYS)))

    def test_a_held_key_is_let_go(self):
        old, clicker.HELD = clicker.HELD, 0.4
        try:
            c = self.pair()
            c.hold("right", True)
            self.assertTrue(until(lambda: ("DPAD_RIGHT", "END_LONG") in self.tv.got, 3))
        finally:
            clicker.HELD = old

    def test_files_are_private(self):
        self.pair()
        for f in ("clicker.crt", "clicker.pem", "clicker.json"):
            self.assertEqual(stat.S_IMODE((self.dir / "c" / f).stat().st_mode), 0o600, f)


class Pairing(Case):
    def test_wrong_code_can_be_retried(self):
        c = self.new()
        c.pair_start()
        for wrong in ("", "12", "ZZZZZZ", "000000" if self.tv.code[:2] != "00" else "FF0000"):
            self.code("bad_code", c.pair_finish, wrong)
        c.pair_finish(" " + self.tv.code.lower())
        self.assertTrue(c.status()["paired"])

    def test_code_after_the_tv_closed_the_screen(self):
        c = self.new()
        self.code("bad_code", c.pair_finish, "123456")
        c.pair_start()
        self.tv.off()
        self.code("bad_code", c.pair_finish, self.tv.code)
        self.code("tv_unreachable", c.pair_start)


class Staying(Case):
    def test_tv_restarts(self):
        c = self.pair()
        for _ in range(2):
            self.tv.off()
            self.assertTrue(until(lambda: not c.status()["connected"]))
            self.assertEqual(c.status()["on"], None)
            self.code("tv_unreachable", c.keys, ["ok"])
            self.tv.got.clear()
            self.tv.on()
            c.keys(["home"])  # a press brings the line back without waiting for the next try
            self.assertTrue(until(lambda: self.tv.got == [("HOME", "SHORT")]), self.tv.got)

    def test_a_silent_tv_is_noticed_though_keys_are_sent(self):
        c = self.pair()
        before = self.tv.tries
        self.tv.quiet = True
        for _ in range(40):
            try:
                c.keys(["up"])
            except refusals.Refusal:
                pass
            time.sleep(0.1)
        self.assertGreater(self.tv.tries, before)

    def test_mac_restarts_before_cast_finds_the_tv(self):
        self.pair().close()

        def nowhere():
            raise refusals.Refusal("tv_unreachable", "not found yet")

        c = self.new(nowhere)
        self.assertTrue(until(lambda: c.status()["connected"]))

    def test_tv_moves_to_another_address(self):
        c = self.pair()
        self.tv.off()
        until(lambda: not c.status()["connected"])
        c.keep_note(host="127.0.0.9")
        self.tv.on()
        self.assertTrue(until(lambda: c.status()["connected"], 15))
        self.assertEqual(c.known["host"], "127.0.0.1")

    def test_another_device_at_the_address_gets_nothing(self):
        c = self.pair()
        self.tv.off()
        until(lambda: not c.status()["connected"])
        self.tv.new_identity()
        self.tv.got.clear()
        self.tv.on()
        before = self.tv.tries
        self.code("tv_unreachable", c.text, "my password")
        self.assertTrue(until(lambda: self.tv.tries > before))
        self.assertEqual((self.tv.got, c.status()["connected"]), ([], False))

    def test_tv_forgets_us_then_is_paired_again(self):
        c = self.pair()
        self.tv.off()
        self.tv.reject = True
        self.tv.on()
        self.assertTrue(until(lambda: not c.status()["paired"], 12), "three refusals in a row")
        self.code("not_paired", c.text, "x")
        self.tv.off()
        self.tv.reject = False
        self.tv.on()
        c.pair_start()
        c.pair_finish(self.tv.code)
        self.assertTrue(until(lambda: c.status()["connected"]))


class Debugging(Case):
    def test_keys_before_pairing(self):
        log, fake = self.dir / "adb.log", self.dir / "adb"
        # The first shell swallows everything, as one does after the TV has slept.
        fake.write_text(f"""#!/bin/sh
echo "$@" >> {log}
case "$3" in
get-state) echo device;;
shell) if [ -n "$4" ]; then echo up; else
  if [ ! -e {self.dir}/slept ]; then touch {self.dir}/slept; exec cat >/dev/null; fi
  while read -r l; do echo "ran $l" >> {log}; echo done; done; fi;;
esac""")
        fake.chmod(0o755)
        c = self.new()
        c.adb.tool = lambda: str(fake)
        t = time.time()
        c.keys(["down", "ok"])
        self.assertLess(time.time() - t, 0.1)
        self.assertTrue(
            until(
                lambda: "ran " not in log.read_text() and (self.dir / "slept").exists()
                if log.exists()
                else False
            )
        )
        time.sleep(5.5)
        c.keys(["up"])
        c.hold("ok", True)
        c.hold("ok", False)
        self.assertTrue(until(lambda: log.read_text().count("ran ") >= 2), log.read_text())
        ran = [line for line in log.read_text().splitlines() if line.startswith("ran ")]
        self.assertIn("input keyevent KEYCODE_DPAD_UP ", ran[-2])
        self.assertIn("--longpress KEYCODE_DPAD_CENTER", ran[-1])
        self.assertEqual(
            sum(line.endswith(" shell") for line in log.read_text().splitlines()),
            2,
            "one shell, opened again once",
        )
