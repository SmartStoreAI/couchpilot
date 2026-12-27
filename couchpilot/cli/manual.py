# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The help pages, all written from TREE."""

from ..refusals import EXITS
from .grammar import TREE

SHAPE = {
    "video": "video",
    "subs": "path|auto|embedded|off",
    "enum": "on|off",
    "int": "n",
    "list": "a,b",
    "time": "time",
    "rev": "rev",
    "string": "text",
}


def flag_shape(flag: dict) -> str:
    return flag["name"] + ("" if flag["type"] == "boolean" else " " + SHAPE[flag["type"]])


def flag_line(flag: dict) -> str:
    return f"  {flag_shape(flag):<17} {flag['help']}" + default(flag)


def default(spec: dict) -> str:
    return f" (default {spec['default']})" if "default" in spec else ""


def signature(cmd: dict) -> str:
    args = [f"<{a['name']}>" for a in cmd.get("args", [])]
    flags = [f"[{flag_shape(f)}]" for f in cmd.get("flags", [])]
    return " ".join([cmd["path"], *args, *flags])


def root_help() -> str:
    commands = [
        line for c in TREE["commands"] for line in (f"  {signature(c)}", f"      {c['summary']}")
    ]
    environment = [
        f"  {e['name']:<13} {e['help']}" + default(e) for e in TREE["env"] if "tree_only" not in e
    ]
    lines = [
        f"tv {TREE['version']}: {TREE['summary']}",
        "",
        "Start here: `tv list` for the files, `tv status` for the TV.",
        "Usage: tv <command> [arguments] [flags]",
        "",
        "Commands:",
        *commands,
        "",
        "Flags for every command:",
        *map(flag_line, TREE["globals"]),
        "",
        "Exit codes:",
        *(f"  {code:<4} {meaning}" for code, meaning in TREE["exits"].items()),
        "",
        "Environment:",
        *environment,
        "",
        "Examples:",
        *(f"  {line}" for line in TREE["start"]),
        "",
        "One command: tv <command> --help    The whole tree as data: tv --help --json",
    ]
    return "\n".join(lines)


def command_help(cmd: dict) -> str:
    lines = [f"Usage: tv {signature(cmd)}", "", cmd["summary"]]
    if "when" in cmd:
        lines.append(cmd["when"])
    lines += [f"Prints {cmd['prints']}.", "", "Examples:", *(f"  {e}" for e in cmd["examples"])]
    if cmd.get("args"):
        lines += ["", "Arguments:"]
        lines += [f"  {'<' + a['name'] + '>':<17} {a['help']}" for a in cmd["args"]]
    if cmd.get("flags"):
        lines += ["", "Flags:", *map(flag_line, cmd["flags"])]
    lines.append("")
    if "effects" in cmd:
        lines.append(f"Reports: {', '.join(cmd['effects'])}.")
    lines += [
        "Can fail with: " + ", ".join(f"{f} (exit {EXITS[f]})" for f in cmd["fails"]) + ".",
        f"Changes the TV: {'yes' if cmd['mutates'] else 'no'}.    "
        "Flags for every command, and exit codes: tv --help",
    ]
    return "\n".join(lines)
