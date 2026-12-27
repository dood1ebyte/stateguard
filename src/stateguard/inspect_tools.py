"""``stateguard tools``: ask one configured MCP server for its tools and sort them."""

from __future__ import annotations

import argparse
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import stateguard
from stateguard import bridge
from stateguard.adapters.mcp.resend_guard import hinted_write
from stateguard.bridge import expand
from stateguard.known import Known, identify
from stateguard.trial import PROTOCOL, _Session

__all__ = ["classify", "inspect"]

_KEY_NAME = re.compile(r"idempoten", re.IGNORECASE)


def classify(
    tool: Mapping[str, Any], options: list[str], known: Known | None = None
) -> dict[str, Any]:
    """One listed tool: ``kind`` (write, read, repeatable, undecided) and why."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--writes", default="")
    parser.add_argument("--reads", default="")
    parser.add_argument("--write-key", action="append", default=[])
    given, _ = parser.parse_known_args(options)
    name = str(tool.get("name"))
    keyed = {pair.partition("=")[0]: pair.partition("=")[2] for pair in given.write_key}
    raw = tool.get("annotations")
    own: Mapping[str, Any] = raw if isinstance(raw, dict) else {}
    hints = own if known is None else known.hints(name, own) or {}
    says = "the server says" if hints == own else "StateGuard's list says"
    schema = tool.get("inputSchema")
    key = None if known is None else known.key(name, schema)
    if name in keyed:
        kind, why = "write", f"you declared it; a repeat is sent with the first {keyed[name]}"
    elif name in given.writes.split(","):
        kind, why = "write", "you declared it; an identical repeat is held for 2 minutes"
    elif name in given.reads.split(","):
        kind, why = "read", "you declared it"
    elif hints.get("readOnlyHint") is True:
        kind, why = "read", f"{says} so"
    elif hinted_write(hints):
        kind, why = "write", f"{says} so; a repeat is held while the first has no answer"
        if key is not None:
            why = f"{says} so; a repeat of a call with no answer is sent with the same {key}"
    elif hints.get("idempotentHint") is True:
        kind, why = "repeatable", f"{says} a repeat changes nothing more"
    else:
        kind, why = "undecided", "the server does not say; a repeat is not held"
    out: dict[str, Any] = {"name": name, "kind": kind, "why": why}
    if kind == "undecided":
        out["description"] = str(tool.get("description") or "")[:300]
    properties = schema.get("properties") if isinstance(schema, dict) else None
    decided = name in keyed or name in given.writes.split(",") or key is not None
    if not decided and kind != "read" and isinstance(properties, dict):
        for argument in properties:
            if _KEY_NAME.search(argument):
                out["possible_key"] = argument
                break
    return out


def _home_of(file: Path) -> Path:
    """The directory a client runs this config's servers in: the project, not ``.cursor``."""
    return file.parent.parent if file.parent.name.startswith(".") else file.parent


def inspect(
    spec: Mapping[str, Any], file: Path, options: list[str], command: list[str], timeout: float = 60
) -> dict[str, Any]:
    """``{"tools": [...]}``, or ``{"error": why}`` when the server did not list them."""
    declared = spec.get("env")
    env = dict(os.environ)
    for name, value in (declared if isinstance(declared, dict) else {}).items():
        env[str(name)] = expand(str(value), os.environ)
    argv = bridge.command_for([expand(part, os.environ) for part in command])
    unset = sorted(
        {m for part in [*argv, *env.values()] for m in re.findall(r"\$\{input:.*?\}", part)}
    )
    if unset:
        return {"error": f"it needs a value your editor asks for ({', '.join(unset)})"}
    cwd = spec.get("cwd")
    folder = Path(cwd) if isinstance(cwd, str) else _home_of(file)
    try:
        session = _Session(argv, env, cwd=folder)
    except OSError as exc:
        return {"error": f"it did not start: {exc}"}
    try:
        hello = session.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "stateguard-tools", "version": stateguard.__version__},
            },
            timeout=timeout,
        )
        if hello is not None and isinstance(hello.get("error"), dict):
            return {"error": f"it refused: {hello['error'].get('message')}"}
        if hello is None or "result" not in hello:
            return {"error": "it did not answer; does it need a login or a setting?"}
        session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(100):
            page = session.request(
                "tools/list", {"cursor": cursor} if cursor else {}, timeout=timeout
            )
            if page is None or not isinstance(page.get("result"), dict):
                return {"error": "it did not list its tools"}
            listed = page["result"].get("tools")
            tools += [t for t in listed if isinstance(t, dict)] if isinstance(listed, list) else []
            cursor = page["result"].get("nextCursor")
            if not cursor:
                break
        known = identify(command)
        return {"tools": [classify(tool, options, known) for tool in tools]}
    except OSError as exc:
        return {"error": f"it stopped: {exc}"}
    finally:
        session.close(timeout=5)
