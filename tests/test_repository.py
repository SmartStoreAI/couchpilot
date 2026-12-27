# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Things about the files themselves that are easy to forget when one is added."""

import re
import subprocess
import tomllib
import unittest

from couchpilot.service import pages
from tests.support import ROOT

OWNER = "Copyright 2026 Kanata Juichiro | SmartFront AI."
LICENSE = "SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0"  # for the programs that read licenses
SOURCES = (".py", ".js", ".css", ".html", ".sh", ".m", ".toml", ".yml")


def files() -> list[str]:
    ask = ["git", "ls-files", "-co", "--exclude-standard"]
    return subprocess.run(
        ask, cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()


class Repository(unittest.TestCase):
    def test_every_source_file_says_whose_it_is(self):
        for name in files():
            if name.endswith(SOURCES) and (ROOT / name).exists():
                start = (ROOT / name).read_text().split("\n")[:2]  # after `#!` or the doctype
                self.assertIn(OWNER, "".join(start), name)
                top = "".join((ROOT / name).read_text().split("\n")[:3])
                self.assertIn(LICENSE, top, name)

    def test_the_page_is_made_of_all_its_parts_and_nothing_from_elsewhere(self):
        app = ROOT / "web/app"
        named = set(pages.PART.findall((app / "app.html").read_text()))
        there = {str(f.relative_to(app)) for f in app.rglob("*.*") if f.suffix in (".css", ".js")}
        self.assertEqual(named, there, "a file that app.html does not name never reaches a phone")
        page = pages.join(app / "app.html")
        self.assertEqual((page.count("<style>"), page.count("<script>")), (1, 1))
        self.assertIsNone(re.search(r'(src|href)="(https?:|//|css/|js/)', page))

    def test_both_lists_of_libraries_agree(self):
        """tv.py names them for uv, so that it runs anywhere; pyproject.toml for whoever works on it."""
        wanted = re.search(r"# dependencies = (\[.*\])", (ROOT / "tv.py").read_text())
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        self.assertEqual(wanted and wanted[1], str(project["dependencies"]).replace("'", '"'))
