# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Antigravity: one process for the whole talk, with an agent of its own that is written to a file each time."""

import json
import os
import pwd
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import IO

from .mind import Said
from .program import cage, clean_env, folder, found, lines, signatures

HOME, ROOM = "antigravity", "antigravity-room"
# What it would have by nature. The first lock; the cage is the second.
DENY = [f"{tool}(*)" for tool in ("command", "write_file", "read_url", "execute_url")]
HOW_TO_CALL = (
    '\nYour tools are on the MCP server `tv`. Call them with call_mcp_tool, ServerName "tv", by these exact names; '
    "there is no need to look them up first:\n"
)
SCRIBE = "You turn what you are given into exactly what the orders ask for, and write nothing else."
OUR_NAMES = {"search_web": "WebSearch", "view_file": "look"}
PICTURES_KEPT = 12


class Antigravity:
    id, label, maker = "antigravity", "Antigravity", "Google"
    keeps = True
    install = "curl -fsSL https://antigravity.google/cli/install.sh | bash"
    login = "agy login"
    MODEL = os.environ.get("TV_AGY_MODEL", "gemini-helium-low")

    def exe(self) -> str | None:
        return found("agy")

    def ready(self) -> str:
        exe = self.exe()
        if not exe:
            return "missing"
        try:
            r = subprocess.run(
                [exe, "login", "--status"],
                capture_output=True,
                timeout=20,
                stdin=subprocess.DEVNULL,
                env=clean_env(),
            )
        except (OSError, subprocess.TimeoutExpired):
            return "signed_out"
        return "ready" if r.returncode == 0 else "signed_out"

    def picture(self, data: bytes) -> str:
        """It sees only pictures it opens itself: one folder in its room is for that."""
        pictures = folder(ROOM) / "pictures"
        pictures.mkdir(exist_ok=True)
        for old in sorted(pictures.iterdir())[:-PICTURES_KEPT]:
            old.unlink(missing_ok=True)
        file = pictures / f"{int(time.time() * 1000)}.jpg"
        file.write_bytes(data)
        return f"The picture is in the file {os.path.realpath(file)} . Open it with view_file to see it."

    def command(
        self, name: str, prompt: str, servers: dict | None, *more: str, eyes: bool = False
    ) -> list[str]:
        """`servers`: where its tools are, or None for one question without any. `eyes`: it may open a picture."""
        exe, home, room = str(self.exe()), folder(HOME), folder(ROOM)
        self.write_agent(name, prompt, servers, eyes)
        login = Path(pwd.getpwuid(os.getuid()).pw_dir)
        # It asks the Keychain for its sign-in through Apple's own small program, which reads the (encrypted) keychain
        # file.
        credentials = login / "Library/Application Support/Antigravity/credential-user-scope"
        own = [home, room, login / "Library/Keychains", credentials]
        allow = ["mcp(tv/*)", "search_web(*)"] if servers else []
        deny = list(DENY)
        if servers or eyes:
            allow.append(f"read_file({os.path.realpath(room)}/pictures/*)")
        else:
            deny.append("read_file(*)")
        return [
            *cage(exe, own, ("/usr/bin/security", "/usr/sbin/scutil")),
            exe,
            "--no-server",
            "-p=",
            f"--gemini_dir={home}",
            *("--agent", name),
            *("--model", self.MODEL),
            "--sandbox",
            "--disable-slash-commands",
            *("--input-format", "stream-json"),
            *("--output-format", "stream-json"),
            *("--settings", json.dumps({"permissions": {"allow": allow, "deny": deny}})),
            *more,
        ]

    def write_agent(self, name: str, prompt: str, servers: dict | None, eyes: bool) -> None:
        """It looks for agents and servers in two places, so both say the same."""
        home, room = folder(HOME), folder(ROOM)
        tools = "search_web, view_file" if servers else "view_file" if eyes else ""
        body = (
            f"---\nname: {name}\ndescription: {name}\ntools: [{tools}]\nexcludeDefaultComponents: true\n---\n"
            f"{prompt}\n"
        )
        for agents in (home / "agents", room / ".agents/agents"):
            agents.mkdir(parents=True, exist_ok=True)
            (agents / f"{name}.md").write_text(body)
        (home / "config").mkdir(exist_ok=True)
        if servers:
            for config in (home / "config/mcp_config.json", room / ".agents/mcp_config.json"):
                config.touch(0o600)
                config.write_text(json.dumps({"mcpServers": servers}))

    def open(
        self,
        prompt: str,
        tools: list[dict],
        talk: str,
        begun: bool,
        url: str,
        key: str,
        log: IO,
    ) -> subprocess.Popen:
        servers = {"tv": {"serverUrl": url, "headers": {"X-Key": key, "X-TV": "1"}}}
        orders = prompt + HOW_TO_CALL + signatures(tools)
        again = ("--conversation", talk) if begun else ()
        return subprocess.Popen(
            self.command("spudnik", orders, servers, *again),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            cwd=folder(ROOM),
            env=clean_env(),
        )

    def say(self, proc: subprocess.Popen, words: str, shot: bytes | None = None) -> None:
        assert proc.stdin
        proc.stdin.write(message(words + (f"\n({self.picture(shot)})" if shot else "")))
        proc.stdin.flush()

    def hear(self, m: dict) -> Iterator[Said]:
        step, result = m.get("step_update") or {}, m.get("result") or {}
        kind, state = step.get("step_type"), step.get("state")
        if m.get("event") == "init":
            yield "begun", m.get("conversation_id")
        elif kind == "tool" and state == "ACTIVE":
            tool = step.get("tool_info") or {}
            if tool.get("name") == "call_mcp_tool":
                yield "doing", (tool.get("parameters") or {}).get("ToolName")
            else:
                yield "doing", OUR_NAMES.get(tool.get("name", ""), "")
        elif kind == "agent_response" and step.get("text_delta"):
            yield "text", step["text_delta"]
        elif kind == "agent_response" and state == "DONE":
            yield "new", None
        elif m.get("event") == "result":
            trouble = None
            if result.get("status") != "SUCCESS":
                trouble = str(result.get("error") or result.get("status"))[:200]
            yield "done", trouble, (result.get("usage") or {}).get("input_tokens") or 0

    def hush(self, proc: subprocess.Popen) -> bool:
        return False

    def quick(
        self,
        ask: str,
        system: str,
        image: bytes | None = None,
        small: bool = True,
        timeout: float = 60,
    ) -> str | None:
        if image:
            ask += f"\n{self.picture(image)}"
        r = subprocess.run(
            self.command("scribe", SCRIBE, None, eyes=bool(image)),
            input=message(f"<orders>\n{system}\n</orders>\n<given>\n{ask}\n</given>"),
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=folder(ROOM),
            env=clean_env(),
        )
        for m in lines(r.stdout):
            if m.get("event") == "result" and m["result"].get("status") == "SUCCESS":
                return (m["result"].get("response") or "").strip() or None
        return None


def message(words: str) -> str:
    return json.dumps({"event": "user", "message": {"content": words}}) + "\n"
