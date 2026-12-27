"""``stateguard lint -- SERVER``: what an MCP server does not say about its own tools.

For people who write MCP servers. A client that got no answer can only tell whether to ask again
from ``readOnlyHint``, ``destructiveHint`` and ``idempotentHint``. This starts the server (or opens
its URL), lists its tools and names those that leave it open. It calls none of them.

Exit 0 when every tool says it, 1 when one does not, 2 when the server did not list its tools.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from stateguard.inspect_tools import KEY_NAME, listing

__all__ = ["findings", "main"]

USAGE = """\
usage: stateguard lint [--json] -- SERVER...
       stateguard lint [--json] -- https://...

For authors of MCP servers: which of its tools do not say whether they change something, or
whether a repeat is safe. It starts the server and lists its tools; it calls none of them.
Exit 0: every tool says it. 1: some do not. 2: the server did not list its tools.
"""

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
_READS = re.compile(
    "get|list|search|read|fetch|find|query|show|describe|view|check|count|lookup|retrieve|"
    "download|export|preview|validate|inspect|browse|watch|wait"
)
_WRITES = re.compile(
    "create|delete|remove|send|post|update|add|set|cancel|stop|start|run|execute|deploy|merge|"
    "publish|refund|pay|charge|transfer|move|archive|insert|write|upload|invite|submit|approve|"
    "reject|close|reopen|restore|rename|edit|import|trigger|book|buy|sell|reply|forward"
)


def _sounds_like_a_write(name: str) -> bool:
    """Its first verb is one that changes something: ``jira_create_issue``, not ``get_updates``."""
    for word in _WORD.findall(name):
        if _READS.fullmatch(word.lower()):
            return False
        if _WRITES.fullmatch(word.lower()):
            return True
    return False


def findings(tools: list[dict[str, Any]]) -> dict[str, list[str]]:
    """The names of *tools*, by what their annotations leave open."""
    out: dict[str, list[str]] = {
        "change_not_said": [],
        "repeat_not_said": [],
        "read_only_but_sounds_like_a_write": [],
        "takes_a_key": [],
        "complete": [],
    }
    for tool in tools:
        name = str(tool.get("name"))
        raw = tool.get("annotations")
        own: Mapping[str, Any] = raw if isinstance(raw, dict) else {}
        reads = own.get("readOnlyHint")
        if not isinstance(reads, bool) and not isinstance(own.get("destructiveHint"), bool):
            out["change_not_said"].append(name)
        elif reads is not True and not isinstance(own.get("idempotentHint"), bool):
            out["repeat_not_said"].append(name)
        else:
            out["complete"].append(name)
        if reads is True and _sounds_like_a_write(name):
            out["read_only_but_sounds_like_a_write"].append(name)
        schema = tool.get("inputSchema")
        properties = schema.get("properties") if isinstance(schema, dict) else None
        if isinstance(properties, dict) and any(KEY_NAME.search(str(p)) for p in properties):
            out["takes_a_key"].append(name)
    return out


_TITLES = {
    "change_not_said": (
        "do not say whether they change something",
        "Set readOnlyHint: true on the ones that only look. On the others set it to false, with "
        "destructiveHint and idempotentHint.",
    ),
    "repeat_not_said": (
        "change something, but do not say whether a repeat is safe",
        "Set idempotentHint: true if a second identical call changes nothing more, else false.",
    ),
    "read_only_but_sounds_like_a_write": (
        "are marked read-only, but do not sound like it",
        "Look again. Clients may run such tools without asking, and repeat them.",
    ),
}


def _plain(text: str) -> str:
    return "".join(c if c.isprintable() else "?" for c in text)


def main(argv: list[str]) -> int:
    options, server = argv, []
    if "--" in argv:
        options, server = argv[: argv.index("--")], argv[argv.index("--") + 1 :]
    if {"-h", "--help"} & set(options):
        print(USAGE, end="")
        return 0
    if not server or set(options) - {"--json"}:
        print(USAGE, end="", file=sys.stderr)
        return 2
    found = listing({}, Path.cwd(), server)
    if "error" in found:
        if options:
            print(json.dumps({"error": found["error"]}))
        else:
            print(f"stateguard lint: {_plain(found['error'])}", file=sys.stderr)
        return 2
    tools = found["tools"]
    result = findings(tools)
    open_ones = len(result["change_not_said"]) + len(result["repeat_not_said"])
    if options:
        print(json.dumps({"tools": len(tools), **result}, indent=2))
        return 1 if open_ones else 0
    print(f"{len(result['complete'])} of {len(tools)} tools say whether they may be called again.")
    for kind, (title, advice) in _TITLES.items():
        if result[kind]:
            print(f"\n{len(result[kind])} {title}:")
            print("".join(f"  {_plain(name)}\n" for name in result[kind]) + advice)
    if result["takes_a_key"]:
        print(f"\nWith an idempotency key: {', '.join(map(_plain, result['takes_a_key']))}")
    return 1 if open_ones else 0
