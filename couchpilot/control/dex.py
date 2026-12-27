# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Reading constants out of an Android library, without Android's tools. The format is described at
source.android.com/docs/core/runtime/dex-format; this knows just enough of it to find one class's numbers."""

import io
import re
import struct
import zipfile

# Where in the header it says where they are.
STRINGS, TYPES, FIELDS = 0x3C, 0x44, 0x54
CLASS_COUNT, CLASSES = 0x60, 0x64
CLASS_SIZE = 32
INT, NULL, BOOLEAN = 4, 0x1E, 0x1F  # kinds of value; the last two have no bytes of their own


class Dex:
    def __init__(self, data: bytes):
        self.data = data

    def number(self, at: int) -> int:
        return struct.unpack_from("<I", self.data, at)[0]

    def uleb(self, at: int) -> tuple[int, int]:
        """A number of as many bytes as it needs, and where the next thing starts."""
        n = shift = 0
        while True:
            byte = self.data[at]
            at += 1
            n |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return n, at

    def string(self, i: int) -> str:
        _, at = self.uleb(self.number(self.number(STRINGS) + 4 * i))
        return self.data[at : self.data.index(b"\0", at)].decode("utf-8", "replace")

    def type_name(self, i: int) -> str:
        return self.string(self.number(self.number(TYPES) + 4 * i))

    def field_name(self, i: int) -> str:
        return self.string(self.number(self.number(FIELDS) + 8 * i + 4))

    def find_class(self, name: str) -> int | None:
        for i in range(self.number(CLASS_COUNT)):
            at = self.number(CLASSES) + CLASS_SIZE * i
            if self.type_name(self.number(at)) == name:
                return at
        return None

    def constants(self, class_at: int) -> dict[str, int]:
        """{name: value} of a class's static fields that are whole numbers."""
        data, values = self.number(class_at + 24), self.number(class_at + 28)
        if not data or not values:
            return {}
        names = self.static_fields(data)
        found = {}
        count, at = self.uleb(values)
        for name in names[:count]:
            head = self.data[at]
            at += 1
            kind = head & 31
            size = 0 if kind in (NULL, BOOLEAN) else (head >> 5) + 1
            if kind == INT:
                found[name] = int.from_bytes(self.data[at : at + size], "little", signed=True)
            at += size
        return found

    def static_fields(self, at: int) -> list[str]:
        count, at = self.uleb(at)
        for _ in range(3):  # how many other fields and methods there are
            _, at = self.uleb(at)
        names, i = [], 0
        for _ in range(count):
            # Each field's number is told as the distance from the one before.
            step, at = self.uleb(at)
            _, at = self.uleb(at)
            i += step
            names.append(self.field_name(i))
        return names


def constants(jar: bytes, class_name: str) -> dict[str, int]:
    """The whole-number constants of one class in a library. Nothing when it is not there."""
    archive = zipfile.ZipFile(io.BytesIO(jar))
    for name in archive.namelist():
        if re.fullmatch(r"classes\d*\.dex", name):
            dex = Dex(archive.read(name))
            at = dex.find_class(class_name)
            if at is not None:
                return dex.constants(at)
    return {}
