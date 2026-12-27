# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Finding the videos on this Mac."""

import os
import tempfile
import time
import unittest
from pathlib import Path

from couchpilot.videos import files
from tests.support import BASE


class Folders(unittest.TestCase):
    def test_a_folder_that_waits_for_a_yes_holds_up_nothing(self):
        top = Path(tempfile.mkdtemp(dir=BASE))
        real = os.walk
        for d in ("a", "b", "a/Photos Library.photoslibrary"):
            (top / d).mkdir()
            (top / d / "v.mp4").write_bytes(b"x")
        (top / "same").symlink_to(top / "a")
        old = os.environ.get("TV_DIRS")
        os.environ["TV_DIRS"] = f"{top}/a:{top}/same:{top}/b"
        try:
            self.assertEqual(
                [v["file"] for v in files.videos()],
                sorted(
                    [f"{top}/a/v.mp4", f"{top}/b/v.mp4"], key=lambda f: (-os.stat(f).st_mtime, f)
                ),
                "each once, and nothing out of a photo library",
            )
            os.walk = lambda p: time.sleep(30) if str(p).endswith("/b") else real(p)
            began = time.time()
            self.assertEqual([v["file"] for v in files.videos()], [f"{top}/a/v.mp4"])
            self.assertLess(time.time() - began, 5)
            began = time.time()
            files.videos()
            self.assertLess(time.time() - began, 1, "it is not asked for again meanwhile")
        finally:
            os.walk = real
            os.environ.pop("TV_DIRS")
            old and os.environ.update(TV_DIRS=old)
