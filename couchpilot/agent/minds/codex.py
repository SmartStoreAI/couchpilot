# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Codex. Runs once for every question: its quiet mode takes no second one. In a home of its own, so that neither the
person's own Codex instructions nor their sign-in are touched."""

import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import IO

from .mind import Said
from .program import cage, clean_env, folder, found, lines, signatures

ROOM = "codex-room"
# What it would have by nature, and Spudnik has no use for.
OFF = (
    "shell_tool",
    "unified_exec",
    "view_image",
    "apps",
    "plugins",
    "hooks",
    "memories",
    "multi_agent",
    "goals",
    "browser_use",
    "computer_use",
)
HOW_TO_CALL = (
    "\nYour tools are on the MCP server `tv`; inside `exec` they are `await tools.mcp__tv__NAME({...})`, "
    "and `text(...)` or `image(...)` hands their answer to you:\n"
)
ORDERS_KEPT = 6


class Codex:
    id, label, maker = "codex", "Codex", "OpenAI"
    keeps = False
    install = "curl -fsSL https://chatgpt.com/codex/install.sh | sh"
    login = 'CODEX_HOME="{home}" codex login'
    MODEL = os.environ.get("TV_CODEX_MODEL", "gpt-6.2-sol")

    def exe(self) -> str | None:
        """The program itself: installed with npm, `codex` is a script that starts it."""
        at = found("codex")
        if not at or not os.path.realpath(at).endswith(".js"):
            return at
        package = Path(os.path.realpath(at)).parent.parent
        inside = package.glob("node_modules/@openai/codex-*/vendor/*/bin/codex")
        beside = package.parent.glob("codex-*/vendor/*/bin/codex")
        program = next(inside, None) or next(beside, None)
        return str(program) if program else None

    def home(self) -> Path:
        return folder("codex")

    def env(self, **more: str) -> dict[str, str]:
        return clean_env(CODEX_HOME=str(self.home()), CODEX_EXEC_SERVER_URL="none", **more)

    def ready(self) -> str:
        exe = self.exe()
        if not exe:
            return "missing"
        try:
            r = subprocess.run(
                [exe, "login", "status"],
                capture_output=True,
                timeout=15,
                stdin=subprocess.DEVNULL,
                env=self.env(),
            )
        except (OSError, subprocess.TimeoutExpired):
            return "signed_out"
        return "ready" if r.returncode == 0 else "signed_out"

    def command(self, prompt: str, *more: str) -> list[str]:
        exe, room, orders = str(self.exe()), folder(ROOM), self.write_orders(prompt)
        # Through this one it calls any tool at all; it lives in the same cage.
        helper = Path(os.path.realpath(exe)).with_name("codex-code-mode-host")
        return [
            *cage(exe, [self.home(), room], (str(helper),) if helper.exists() else ()),
            exe,
            "exec",
            "--json",
            "--skip-git-repo-check",
            "--ignore-user-config",
            "--ignore-rules",
            *("-s", "read-only"),
            *("-C", str(room)),
            *("-m", self.MODEL),
            *("-c", 'model_reasoning_effort="low"'),
            *("-c", 'approval_policy="never"'),
            *("-c", f"model_instructions_file={json.dumps(str(orders))}"),
            *("-c", "project_doc_max_bytes=0"),
            *("-c", "skills.include_instructions=false"),
            *(word for feature in OFF for word in ("--disable", feature)),
            *more,
        ]

    def write_orders(self, prompt: str) -> Path:
        orders = self.home() / f"orders-{os.urandom(4).hex()}.md"
        before = sorted(self.home().glob("orders-*.md"), key=lambda f: f.stat().st_mtime)
        for old in before[:-ORDERS_KEPT]:
            old.unlink(missing_ok=True)
        orders.write_text(prompt)
        return orders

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
        command = self.command(
            prompt + HOW_TO_CALL + signatures(tools),
            *("-c", 'web_search="live"'),
            *("-c", f"mcp_servers.tv.url={json.dumps(url)}"),
            *("-c", 'mcp_servers.tv.env_http_headers={"X-Key"="COUCH_KEY"}'),
            *("-c", 'mcp_servers.tv.http_headers={"X-TV"="1"}'),
            *("-c", 'mcp_servers.tv.default_tools_approval_mode="approve"'),
            *("-c", "mcp_servers.tv.tool_timeout_sec=600"),
            *(("resume", talk) if begun else ()),
            "-",
        )
        return subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            cwd=folder(ROOM),
            # The key goes by the environment: a command line can be read by any program on the Mac.
            env=self.env(COUCH_KEY=key),
        )

    def say(self, proc: subprocess.Popen, words: str, shot: bytes | None = None) -> None:
        # A picture could only be given on the command line, before the question is known; it can ask for one with
        # `look`.
        assert proc.stdin
        proc.stdin.write(words + ("\n(Use `look` to see that moment.)" if shot else ""))
        proc.stdin.close()

    def hear(self, m: dict) -> Iterator[Said]:
        kind, item = m.get("type"), m.get("item") or {}
        match kind, item.get("type"):
            case "thread.started", _:
                yield "begun", m.get("thread_id")
            case "item.started", "mcp_tool_call":
                yield "doing", item.get("tool")
            case "item.started", "web_search":
                yield "doing", "WebSearch"
            case "item.completed", "agent_message":
                yield "new", None
                yield "text", item.get("text") or ""
            case "turn.completed", _:
                yield "done", None, (m.get("usage") or {}).get("input_tokens") or 0
            case "turn.failed", _:
                yield "done", str((m.get("error") or {}).get("message") or "it stopped")[:200], 0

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
        shot = None
        if image:
            shot = folder(ROOM) / f"{os.urandom(4).hex()}.jpg"
            shot.write_bytes(image)
        try:
            r = subprocess.run(
                self.command(system, "--ephemeral", *(("-i", str(shot)) if shot else ()), "-"),
                input=ask,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=folder(ROOM),
                env=self.env(),
            )
        finally:
            if shot:
                shot.unlink(missing_ok=True)
        for m in lines(r.stdout):
            if m.get("type") == "item.completed" and m["item"].get("type") == "agent_message":
                return m["item"]["text"].strip()
        return None
