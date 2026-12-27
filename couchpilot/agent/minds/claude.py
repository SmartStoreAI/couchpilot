# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Claude Code: one process for the whole talk, spoken to in lines of JSON."""

import base64
import json
import os
import subprocess
from collections.abc import Iterator
from typing import IO

from ... import settings
from .mind import Said
from .program import clean_env, folder, found, lines

PIPES = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "text": True}
JSON_LINES = ["-p", "--input-format", "stream-json", "--output-format", "stream-json"]
# Nothing of the person's own settings, projects or commands.
BARE = ["--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands"]


class Claude:
    id, label, maker = "claude", "Claude", "Anthropic"
    keeps = True
    install = "curl -fsSL https://claude.ai/install.sh | bash"
    login = "claude auth login"
    MODEL, SMALL = os.environ.get("TV_MODEL", "claude-sonnet-5-6"), "claude-haiku-5-5"

    def exe(self) -> str | None:
        return found("claude")

    def key(self) -> str | None:
        """An Anthropic key of the person's own, used instead of their plan."""
        try:
            return (settings.state_dir() / "anthropic.key").read_text().strip() or None
        except OSError:
            return None

    def env(self) -> dict[str, str]:
        key = self.key()
        own = {"ANTHROPIC_API_KEY": key} if key else {}
        return clean_env(CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", **own)

    def ready(self) -> str:
        exe = self.exe()
        if not exe:
            return "missing"
        if self.key():
            return "ready"
        try:
            r = subprocess.run(
                [exe, "auth", "status"],
                capture_output=True,
                text=True,
                timeout=15,
                stdin=subprocess.DEVNULL,
                env=clean_env(),
            )
        except (OSError, subprocess.TimeoutExpired):
            return "signed_out"
        signed_in = r.returncode == 0 and '"loggedIn": false' not in r.stdout
        return "ready" if signed_in else "signed_out"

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
        config = settings.state_dir() / "mcp.json"
        config.touch(0o600)
        server = {"type": "http", "url": url, "headers": {"X-Key": key, "X-TV": "1"}}
        config.write_text(json.dumps({"mcpServers": {"tv": server}}))
        command = [
            str(self.exe()),
            *JSON_LINES,
            "--include-partial-messages",
            "--verbose",
            *("--model", self.MODEL),
            *("--effort", "low"),
            *("--tools", "WebSearch"),
            *("--allowedTools", "WebSearch,mcp__tv"),
            *("--mcp-config", str(config)),
            *BARE,
            *("--permission-mode", "dontAsk"),
            *("--system-prompt-snapshot", "off"),
            *("--system-prompt", prompt),
            *(("--resume", talk) if begun else ("--session-id", talk)),
        ]
        env = {**self.env(), "MCP_TOOL_TIMEOUT": "600000"}  # some tools wait for a tap on the phone
        return subprocess.Popen(command, **PIPES, stderr=log, cwd=folder("agent"), env=env)  # type: ignore[call-overload]

    def say(self, proc: subprocess.Popen, words: str, shot: bytes | None = None) -> None:
        self.tell(proc, message(words, shot))

    def tell(self, proc: subprocess.Popen, line: dict) -> None:
        assert proc.stdin
        proc.stdin.write(json.dumps(line) + "\n")
        proc.stdin.flush()

    def hear(self, m: dict) -> Iterator[Said]:
        if m["type"] == "system":
            yield "begun", None
        elif m["type"] == "stream_event" and not m.get("parent_tool_use_id"):
            event = m["event"]
            if event["type"] == "content_block_start":
                block = event["content_block"]
                if block["type"] == "tool_use":
                    yield "doing", block["name"].removeprefix("mcp__tv__")
                if block["type"] == "text":
                    yield "new", None
            elif event["type"] == "content_block_delta" and event["delta"]["type"] == "text_delta":
                yield "text", event["delta"]["text"]
        elif m["type"] == "result":
            trouble = None
            if m.get("is_error"):
                lost = "No conversation found" in json.dumps(m)
                trouble = "lost" if lost else str(m.get("result") or m.get("subtype"))[:200]
            yield "done", trouble, size_of(m)

    def hush(self, proc: subprocess.Popen) -> bool:
        interrupt = {"subtype": "interrupt"}
        request = {"type": "control_request", "request_id": os.urandom(8).hex()}
        self.tell(proc, {**request, "request": interrupt})
        return True

    def quick(
        self,
        ask: str,
        system: str,
        image: bytes | None = None,
        small: bool = True,
        timeout: float = 60,
    ) -> str | None:
        command = [
            str(self.exe()),
            *JSON_LINES,
            "--verbose",
            *("--model", self.SMALL if small else self.MODEL),
            *("--effort", "low"),
            *("--tools", ""),
            *BARE,
            *("--permission-mode", "dontAsk"),
            "--no-session-persistence",
            *("--system-prompt", system),
        ]
        r = subprocess.run(
            command,
            input=json.dumps(message(ask, image)) + "\n",
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=folder("agent"),
            env={**self.env(), "MAX_THINKING_TOKENS": "0"},
        )
        for m in lines(r.stdout):
            if m.get("type") == "result":
                return None if m.get("is_error") else m["result"].strip()
        return None


def message(words: str, picture: bytes | None) -> dict:
    content: list[dict] = [{"type": "text", "text": words}]
    if picture:
        data = base64.b64encode(picture).decode()
        source = {"type": "base64", "media_type": "image/jpeg", "data": data}
        content.append({"type": "image", "source": source})
    return {"type": "user", "message": {"role": "user", "content": content}}


def size_of(result: dict) -> int:
    """How long the talk has become. The result gives the sum over the turn's calls, and each read the whole talk."""
    usage, calls = result.get("usage") or {}, max(1, result.get("num_turns") or 1)
    read = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return sum(usage.get(k) or 0 for k in read) // calls
