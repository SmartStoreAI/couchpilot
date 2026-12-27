# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Another person's agent, with a key of its own."""

import http.client
import json
import threading
import time

from tests.support import FILM, Phone, make_films

setUpModule = make_films


class OutsideAgent(Phone):
    def test_somebody_elses_agent(self):
        new = self.ask("/api/agents", {"name": "Builder"}, X_Key=self.key, X_TV="1")[1]
        key = new["key"]
        self.assertNotIn(key, (self.dir / "state/agents.json").read_text())

        def rpc(method, params=None, key=key, **h):
            c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
            c.request(
                "POST",
                "/agent/mcp",
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}),
                {
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    **{k.replace("_", "-"): v for k, v in h.items()},
                },
            )
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"null")

        use = lambda name, **a: rpc("tools/call", {"name": name, "arguments": a})[1]["result"]
        names = {t["name"] for t in rpc("tools/list")[1]["result"]["tools"]}
        self.assertLessEqual({"status", "play", "control"}, names)
        self.assertFalse(
            names & {"browse", "look", "press", "repair", "remember", "history", "mission"},
            "neither the owner's Chrome nor their living room",
        )
        self.assertEqual(
            [
                rpc("ping", key="cp_" + "x" * 32)[0],
                rpc("ping", Origin="https://evil.example")[0],
                rpc("ping", Host="evil.example")[0],
            ],
            [401, 401, 401],
        )
        self.assertTrue(use("look")["isError"])
        self.assertEqual(
            self.ask("/api/state", None, Authorization=f"Bearer {key}")[0],
            403,
            "the key opens that one door",
        )
        film = str(FILM)
        self.assertFalse(use("play", title="F", file=film).get("isError"), "nothing was on")
        for yes, wrong in ((False, True), (True, False)):
            got = []
            t = threading.Thread(target=lambda: got.append(use("play", title="Other", file=film)))
            t.start()
            asks = None
            for _ in range(100):
                asks = self.ask("/api/state", None, X_Key=self.key)[1]["asks"]
                if asks:
                    break
                time.sleep(0.05)
            self.assertIn("Builder: Play Other instead of", asks["label"])
            self.ask("/api/confirm", {"id": asks["id"], "yes": yes}, X_Key=self.key, X_TV="1")
            t.join(10)
            self.assertEqual(bool(got[0].get("isError")), wrong)
        self.sofa.chat.messages = [{"role": "you", "text": "set volume 90"}]
        use("control", action="volume", value="90")
        self.assertEqual(
            json.loads(self.fake.read_text())["volume"],
            40,
            "what the person told Spudnik does not count for others",
        )
        self.assertFalse(use("control", action="pause").get("isError"))
        self.assertIn("paused", use("status")["content"][0]["text"])
        self.sofa.agents.calls = {a["id"]: [time.time()] * 60 for a in self.sofa.agents.listed()}
        self.assertIn("requests per minute", use("status")["content"][0]["text"])
        self.ask("/api/agents", {"remove": new["agents"][0]["id"]}, X_Key=self.key, X_TV="1")
        self.assertEqual(rpc("ping")[0], 401, "gone at once")
