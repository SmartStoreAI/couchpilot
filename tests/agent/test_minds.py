# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The three AIs, and the cage two of them work in."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from couchpilot import refusals, settings
from couchpilot.agent import minds, tools
from couchpilot.agent.minds import program
from tests.support import BASE, LivingRoom, make_films

setUpModule = make_films


class Minds(LivingRoom):
    def test_the_cage(self):
        """Whatever an AI is talked into, macOS itself says no. With real programs in it, not a stand-in."""

        home, own = Path(tempfile.mkdtemp(dir=Path.home())), Path(tempfile.mkdtemp(dir=BASE))
        try:
            (home / "secret").write_text("canary")
            (own / "mine").write_text("fine")

            def run(exe, *a, others=()):
                r = subprocess.run(
                    [*program.cage(exe, [own], others), exe, *map(str, a)],
                    capture_output=True,
                    text=True,
                )
                return r.returncode, r.stdout

            self.assertEqual(run("/bin/cat", own / "mine"), (0, "fine"))
            self.assertEqual(run("/usr/bin/touch", own / "new")[0], 0)
            self.assertNotEqual(run("/bin/cat", home / "secret")[0], 0)
            self.assertNotIn("canary", run("/bin/cat", home / "secret")[1])
            self.assertNotEqual(run("/bin/ls", home)[0], 0)
            for f in (home / "x", Path("/private/tmp/couch-cage")):
                self.assertNotEqual(run("/usr/bin/touch", f)[0], 0)
                self.assertFalse(f.exists())
            self.assertNotEqual(
                run("/usr/bin/env", "/bin/cat", own / "mine")[0], 0, "no other program"
            )
            self.assertEqual(
                run("/usr/bin/env", "/bin/cat", own / "mine", others=("/bin/cat",)), (0, "fine")
            )
            (own / "way").symlink_to(home / "secret")
            self.assertNotIn("canary", run("/bin/cat", own / "way")[1], "nor by a link")
        finally:
            shutil.rmtree(home)

    def test_three_minds_say_the_same(self):
        said = lambda m, *rows: [e for r in rows for e in minds.ALL[m].hear(r)]
        self.assertEqual(
            said(
                "codex",
                {"type": "thread.started", "thread_id": "t"},
                {"type": "item.started", "item": {"type": "mcp_tool_call", "tool": "look"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "Hi"}},
                {"type": "turn.completed", "usage": {"input_tokens": 7}},
                {"type": "turn.failed", "error": {"message": "limit"}},
            ),
            [
                ("begun", "t"),
                ("doing", "look"),
                ("new", None),
                ("text", "Hi"),
                ("done", None, 7),
                ("done", "limit", 0),
            ],
        )
        step = lambda **k: {"event": "step_update", "step_update": k}
        self.assertEqual(
            said(
                "antigravity",
                {"event": "init", "conversation_id": "c"},
                step(
                    step_type="tool",
                    state="ACTIVE",
                    tool_info={"name": "call_mcp_tool", "parameters": {"ToolName": "play"}},
                ),
                step(step_type="agent_response", state="ACTIVE", text_delta="Hi"),
                {"event": "result", "result": {"status": "ERROR", "error": "x"}},
            ),
            [("begun", "c"), ("doing", "play"), ("text", "Hi"), ("done", "x", 0)],
        )
        self.assertEqual(
            said(
                "claude",
                {"type": "system"},
                {
                    "type": "stream_event",
                    "event": {
                        "type": "content_block_delta",
                        "delta": {"type": "text_delta", "text": "Hi"},
                    },
                },
                {"type": "result", "is_error": True, "result": "No conversation found"},
            ),
            [("begun", None), ("text", "Hi"), ("done", "lost", 0)],
        )
        both = program.signatures(tools.TOOLS)
        self.assertIn("- control(action: string one of pause|", both)
        self.assertIn("value?: string", both)
        with self.assertRaises(refusals.Refusal):
            minds.choose("skynet")
        with self.assertRaises(refusals.Refusal):
            minds.set_key("hunter2; rm -rf")
        minds.set_key("sk-ant-" + "a" * 40)
        f = settings.state_dir() / "anthropic.key"
        self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600")
        self.assertIn("ANTHROPIC_API_KEY", minds.ALL["claude"].env())
        minds.set_key("")
        self.assertFalse(f.exists())
        self.assertNotIn("ANTHROPIC_API_KEY", minds.ALL["claude"].env())
