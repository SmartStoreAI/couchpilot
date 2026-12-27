# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What `tv` says about itself."""

import os
import pty
import subprocess

from tests.support import FILM, TV, Command, make_films

setUpModule = make_films


class Surfaces(Command):
    def test_tree_help_and_budgets(self):
        t = self.js("--help")
        self.assertLessEqual(len(self.tv("--help").stdout.splitlines()), 60)
        self.assertLessEqual(len(self.tv().stdout.splitlines()), 15)
        for c in t["commands"]:
            self.assertLessEqual(len(self.tv(c["path"], "--help").stdout.splitlines()), 40)
            for f in c["fails"]:
                self.assertIn(str(t["errors"][f]), t["exits"])
            for name in c["aliases"]:
                self.assertEqual(
                    self.tv(name, "--help").stdout, self.tv(c["path"], "--help").stdout
                )

    def test_a_terminal_changes_nothing(self):
        ours, theirs = pty.openpty()
        env = {
            **os.environ,
            "TV_FAKE": str(self.fake),
            "TV_STATE_DIR": str(self.dir / "state"),
            "TV_DIRS": str(FILM.parent),
        }
        subprocess.run(
            [TV, "status"],
            stdin=theirs,
            stdout=theirs,
            stderr=theirs,
            env=env,
            timeout=20,
            check=True,
        )
        self.assertEqual(os.read(ours, 4096).decode().replace("\r", ""), self.tv("status").stdout)
        os.close(ours)
        os.close(theirs)
