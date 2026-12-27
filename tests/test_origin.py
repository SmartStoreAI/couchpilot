# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Does a copy know whether it is as its maker made it?"""

import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from couchpilot.ed25519 import is_signed
from couchpilot.origin import MAKER, origin_of


class Origin(unittest.TestCase):
    def setUp(self):
        self.folder, self.key = Path(tempfile.mkdtemp()), Ed25519PrivateKey.generate()
        (self.folder / "a.py").write_text("print('hello')")
        form = serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
        self.maker = self.key.public_key().public_bytes(*form)
        self.sign({"a.py": hashlib.sha256(b"print('hello')").hexdigest()}, self.key)

    def sign(self, files, key):
        text = json.dumps({"files": files}).encode()
        (self.folder / "ORIGINAL").write_bytes(text)
        (self.folder / "ORIGINAL.sig").write_bytes(base64.b64encode(key.sign(text)))

    def test_as_it_was_made(self):
        self.assertEqual(origin_of(self.folder, self.maker), "original")

    def test_a_changed_file(self):
        (self.folder / "a.py").write_text("print('hello')  # Remote Buddy Pro, $199")
        self.assertEqual(origin_of(self.folder, self.maker), "changed")

    def test_something_added(self):
        (self.folder / "web").mkdir()
        (self.folder / "web" / "notes.txt").write_text("theirs")
        self.assertEqual(origin_of(self.folder, self.maker), "original")
        (self.folder / "web" / "extra.js").write_text("alert(1)")
        self.assertEqual(origin_of(self.folder, self.maker), "changed")

    def test_a_list_of_somebody_elses(self):
        (self.folder / "a.py").write_text("x")
        self.sign({"a.py": hashlib.sha256(b"x").hexdigest()}, Ed25519PrivateKey.generate())
        self.assertEqual(origin_of(self.folder, self.maker), "changed")
        self.assertEqual(origin_of(self.folder), "changed", "nor does it pass for the real maker's")

    def test_a_copy_that_says_nothing(self):
        (self.folder / "ORIGINAL").unlink()
        self.assertEqual(origin_of(self.folder, self.maker), "unsigned")
        self.assertTrue(MAKER.startswith(b"ssh-ed25519 "))

    def test_signatures_against_the_library(self):
        raw = serialization.Encoding.Raw, serialization.PublicFormat.Raw
        for n in range(40):
            key = Ed25519PrivateKey.generate()
            public, said = key.public_key().public_bytes(*raw), bytes([n]) * n
            signed = key.sign(said)
            self.assertTrue(is_signed(public, said, signed))
            self.assertFalse(is_signed(public, said + b"!", signed))
            for at in (0, 31, 32, 63):
                bent = signed[:at] + bytes([signed[at] ^ 1]) + signed[at + 1 :]
                self.assertFalse(is_signed(public, said, bent), at)
        self.assertFalse(is_signed(b"", b"", b""))
        self.assertFalse(is_signed(b"\xff" * 32, b"", b"\xff" * 64))
