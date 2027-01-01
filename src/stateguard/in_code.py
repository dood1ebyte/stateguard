"""
``guarded``: StateGuard in front of an MCP server that your own code starts.

    from stateguard import guarded

    MCPServerStdio(params=guarded({"command": "npx", "args": ["-y", "some-mcp-server"]}))

It takes what you give your agent kit today and gives back the same with ``stateguard guard`` in
front: a dict with ``command`` or ``url``, an object with ``command`` and ``args`` such as the
official SDK's ``StdioServerParameters``, or a list of those, or a table of them by name. It starts
nothing and contacts nothing. What it cannot guard it refuses, rather than hand it back as it was.
"""

from __future__ import annotations

import copy
import dataclasses
import os
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, TypeVar

from stateguard import usage
from stateguard.install import OWN_SIGN_IN, URL_KEYS, Server, by_command

__all__ = ["guarded"]

T = TypeVar("T")

#: What only a connection by URL has: a server that is started knows none of it.
_ONLY_BY_URL = {"timeout", "sse_read_timeout", "terminate_on_close", "sseReadTimeout"}
#: Objects with which the caller's own program makes the connection or signs in.
_OWN_CONNECTION = {"httpx_client_factory", "authProvider", "fetch", "requestInit"}


def _options(
    writes: Iterable[str],
    reads: Iterable[str],
    write_keys: Mapping[str, str] | None,
    options: Iterable[str],
) -> list[str]:
    for name, given in (("writes", writes), ("reads", reads), ("options", options)):
        if isinstance(given, str):
            raise TypeError(f"{name} is a list of strings, not one string: [{given!r}]")
    out = list(options)
    if names := ",".join(writes):
        out += ["--writes", names]
    if names := ",".join(reads):
        out += ["--reads", names]
    for tool, argument in (write_keys or {}).items():
        out += ["--write-key", f"{tool}={argument}"]
    return out


def _settings() -> dict[str, str]:
    """
    This program's own StateGuard settings. The MCP SDKs start a server with a few variables of
    their choice (HOME, PATH, ...), so it would not see that somebody turned something off.
    """
    found = {}
    for name in ("STATEGUARD_ACTIVITY", "STATEGUARD_MEMORY"):
        if (value := os.environ.get(name)) is not None:
            found[name] = value
    if usage.off_because() is not None:
        found["STATEGUARD_TELEMETRY"] = "off"
    return found


def _runs() -> list[str]:
    # -P: a file of the project that is called like a module of Python's own must not be loaded.
    return [sys.executable, "-P", "-m", "stateguard"]


def _by_dict(name: str, spec: Mapping[str, Any], options: list[str]) -> dict[str, Any]:
    server = Server(Path(name), "", name, dict(spec))
    if server.state in ("guarded", "relay"):
        return dict(spec)
    if server.argv:
        out = {**spec, "command": _runs()[0]}
        out["args"] = [*_runs()[1:], "guard", *options, "--", *server.argv]
    else:
        if "command" in spec:
            raise TypeError(f"{name}: 'command' is one string, and 'args' a list")
        if server.url is None:
            what = "runs inside your program" if "instance" in spec else "has no command or URL"
            raise ValueError(f"{name} {what}, so StateGuard cannot stand in front of it")
        own = sorted((OWN_SIGN_IN | _OWN_CONNECTION) & {k for k, v in spec.items() if v})
        if own:
            raise ValueError(
                f"{name}: StateGuard would make the connection, and cannot use your {own[0]!r}. "
                "Give it the request headers, or sign in once with 'stateguard login URL'"
            )
        transport = str(spec.get("transport", spec.get("type", "")))
        if "websocket" in transport:
            raise ValueError(f"{name}: StateGuard does not speak MCP over a WebSocket")
        server.spec = {k: v for k, v in spec.items() if k not in _ONLY_BY_URL}
        if transport == "sse":
            server.spec["type"] = "sse"
        out = by_command(server, _runs(), options)
        if "transport" in spec:
            out["transport"] = "stdio"
    if settings := _settings():
        out["env"] = {**settings, **(out.get("env") or {})}
    return out


def _by_object(name: str, server: Any, options: list[str]) -> Any:
    command, args = getattr(server, "command", None), getattr(server, "args", None)
    if not isinstance(command, str):
        raise TypeError(
            f"{name}: guarded() takes a dict with 'command' or 'url', or an object with 'command' "
            f"and 'args', not {type(server).__name__}"
        )
    spec = {"command": command, "args": list(args or []), "env": getattr(server, "env", None)}
    new = _by_dict(name, spec, options)
    if dataclasses.is_dataclass(server) and not isinstance(server, type):
        return dataclasses.replace(server, **new)
    out = copy.copy(server)
    for key, value in new.items():
        setattr(out, key, value)
    return out


def _one(name: str, server: Any, options: list[str]) -> Any:
    by = _by_dict if isinstance(server, Mapping) else _by_object
    return by(name, server, options)


def guarded(
    server: T,
    *,
    writes: Iterable[str] = (),
    reads: Iterable[str] = (),
    write_keys: Mapping[str, str] | None = None,
    options: Iterable[str] = (),
) -> T:
    """
    *server* with StateGuard in front of it, in the form it came in.

    ``writes`` and ``reads`` name the tools that change something and those that only look;
    ``write_keys`` says which argument of a tool its provider takes as a request id, if it promises
    that a repeat with the same one does nothing again. Without them StateGuard goes by what the
    server says and by what it has on record. ``options`` are more options of ``stateguard guard``.
    """
    own = _options(writes, reads, write_keys, options)
    found: Any = server
    if isinstance(server, Mapping) and "mcpServers" in server:
        found = server["mcpServers"]
    table = isinstance(found, Mapping) and not {"command", *URL_KEYS, "instance"} & found.keys()
    many = (table or isinstance(found, list | tuple)) and len(found) > 1
    if many and (writes or reads or write_keys):
        raise ValueError("writes, reads and write_keys are for one server at a time")
    if table:
        found = {name: _one(str(name), one, own) for name, one in found.items()}
    elif isinstance(found, list | tuple):
        found = [_one(f"Server {at}", one, own) for at, one in enumerate(found, 1)]
    else:
        found = _one("This server", found, own)
    if isinstance(server, Mapping) and "mcpServers" in server:
        found = {**server, "mcpServers": found}
    return found  # type: ignore[no-any-return]
