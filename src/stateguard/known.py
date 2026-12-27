"""``stateguard known``: what is on record about popular MCP servers.

Most servers do not say which of their tools change something: PayPal's own has 47 tools,
``create_refund`` among them, and marks none. ``known.json`` says it for them. Every entry was
read from the published package's source (or, where ``basis`` is ``docs``, from the vendor's own
documentation) at the version it names; nothing in it is a guess, and a tool that is not listed
stays undecided.

The relay (``--known``, on in ``stateguard guard``) uses it where the server's own annotations
leave a tool undecided, and what the operator declares always wins:

- ``write``: a repeat does it again. Held only while the first call has no answer, as for a tool
  the server itself marks (``--hold-hinted``).
- ``keys``: a write whose provider deduplicates on that argument (``data.uuid`` for a nested
  one). A repeat is sent on with the first call's key instead of being held, if the running
  server's schema has the argument.
- ``read``: changes nothing, so a lost answer can be asked for again.
- ``repeatable``: changes something, but a repeat changes nothing more, or the service refuses it.
- ``shown_by``: for a write, the tool of the same server that shows whether it ran, from what the
  caller already knows. The answer to a call that may have run names it, if the server lists it.
- ``lags``: of those, the ones that search an index, which may not have it yet.
- ``corrects``: tools the server marks wrongly (Notion's marks its searches as destructive).
- ``runners``: tools that run another tool of the server, named in one of their arguments
  (Atlassian's ``executeWrite``). What counts is the tool inside.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

__all__ = ["Known", "decides", "identify", "look_up", "main", "servers"]

_READ = {"readOnlyHint": True}
_WRITE = {"readOnlyHint": False, "destructiveHint": True}
_REPEATABLE = {"readOnlyHint": False, "idempotentHint": True}
_HINTS = {"read": _READ, "write": _WRITE, "repeatable": _REPEATABLE}

#: Runners whose first plain argument is the package, and the words that may come before it.
_NPM = {"npx": (), "pnpx": (), "bunx": (), "npm": ("exec", "x"), "pnpm": ("dlx", "exec"),
        "yarn": ("dlx",), "bun": ("x",)}  # fmt: skip
_PYPI = {"uvx": (), "uv": ("tool", "run", "x"), "pipx": ("run",)}
#: Their options that take a value, so that the value is not mistaken for the package.
_VALUED = frozenset(
    re.split(
        r"\s+",
        "-c --call -w --workspace --cache --registry --userconfig --prefix --python -p --with "
        "--with-editable --with-requirements --index --index-url --extra-index-url "
        "--default-index --directory --project --env-file --constraints --overrides "
        "--refresh-package --config-file --cache-dir --pip-args --fetch-retries --loglevel",
    )
)


@dataclass(frozen=True)
class Known:
    """One server on record."""

    names: tuple[str, ...]
    version: str
    basis: str
    kinds: Mapping[str, str]
    keys: Mapping[str, str] = field(default_factory=dict)
    corrects: frozenset[str] = frozenset()
    shown_by: Mapping[str, str] = field(default_factory=dict)
    lags: frozenset[str] = frozenset()
    runners: frozenset[str] = frozenset()
    note: str = ""

    def hints(self, tool: str, own: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
        """The annotations to go by: the server's *own* where they decide, else these."""
        kind = self.kinds.get(tool)
        if kind is None or (decides(own) and tool not in self.corrects):
            return own
        return {**(own or {}), "destructiveHint": False, "idempotentHint": False, **_HINTS[kind]}

    def repeats(self, tool: str) -> bool:
        """Calling *tool* again does the same thing again."""
        return self.kinds.get(tool) == "write" or tool in self.keys

    def runs(self, tool: str, arguments: Any) -> str | None:
        """The tool on record that this call of a runner names, if it names exactly one."""
        if tool not in self.runners or not isinstance(arguments, Mapping):
            return None
        texts = {value for value in arguments.values() if isinstance(value, str)}
        inside = (texts & self.kinds.keys()) - self.runners
        return inside.pop() if len(inside) == 1 else None

    def runner(self, kind: str) -> str | None:
        """The runner for tools of that *kind*, if there is one."""
        return next((r for r in sorted(self.runners) if self.kinds.get(r) == kind), None)

    def key(self, tool: str, schema: Any) -> str | None:
        """The argument path the provider deduplicates on (``data.uuid``), if *schema* has it."""
        path = self.keys.get(tool)
        if path is None:
            return None
        for part in path.split("."):
            properties = schema.get("properties") if isinstance(schema, Mapping) else None
            if not isinstance(properties, Mapping) or part not in properties:
                return None
            schema = properties[part]
        return path


def decides(own: Mapping[str, Any] | None) -> bool:
    """Whether a server's *own* annotations say what repeating the tool does."""
    hints = own or {}
    return (
        isinstance(hints.get("readOnlyHint"), bool)
        or hints.get("destructiveHint") is True
        or hints.get("idempotentHint") is True
    )


@cache
def servers() -> tuple[Known, ...]:
    """Everything in ``known.json``."""
    raw = json.loads(Path(__file__).with_name("known.json").read_text(encoding="utf-8"))
    return tuple(
        Known(
            names=tuple(entry["names"]),
            version=entry["version"],
            basis=entry.get("basis", "source"),
            kinds={tool: kind for kind in _HINTS for tool in entry.get(kind, ())},
            keys=entry.get("keys", {}),
            corrects=frozenset(entry.get("corrects", ())),
            shown_by=entry.get("shown_by", {}),
            lags=frozenset(entry.get("lags", ())),
            runners=frozenset(entry.get("runners", ())),
            note=entry.get("note", ""),
        )
        for entry in raw["servers"]
    )


def look_up(name: str) -> Known | None:
    """The server on record under *name*, such as ``npm:@paypal/mcp`` or ``url:mcp.stripe.com``."""
    return next((known for known in servers() if name in known.names), None)


def identify(command: list[str]) -> Known | None:
    """The server that *command* starts, if it is on record."""
    return next((k for name in _names(command) if (k := look_up(name)) is not None), None)


def _names(command: list[str]) -> list[str]:
    """What *command* runs, as names a record may have. Only what runs, not what it is given."""
    if len(command) > 2 and program_name(command[0]) == "cmd" and command[1].lower() == "/c":
        command = command[2:]
    if not command:
        return []
    program, rest = program_name(command[0]), command[1:]
    if "://" in command[0]:
        return _addresses(command[0])
    if program in _NPM:
        name = _package(rest, _NPM[program], ("-p", "--package"))
        if name is None:
            return []
        if _unversioned(name) == "mcp-remote":  # a bridge: what counts is where it leads
            return next((_addresses(part) for part in rest if "://" in part), [])
        return ["npm:" + _unversioned(name)]
    if program in _PYPI:
        name = _package(rest, _PYPI[program], ("--from", "--spec"))
        return [] if name is None else ["pypi:" + _normal(name)]
    if program in ("docker", "podman") and "run" in rest:
        return ["docker:" + re.sub(r"(@sha256:.*|:[\w.-]+)$", "", part) for part in rest]
    if re.fullmatch(r"python[\d.]*|py", program):
        module = rest[rest.index("-m") + 1 :][:1] if "-m" in rest else []
        return ["pypi:" + _normal(part) for part in module]
    if program in ("node", "bun", "deno", "tsx"):
        found = [
            re.findall(r"node_modules[\\/]((?:@[^\\/]+[\\/])?[^\\/]+)", part) for part in rest[:3]
        ]
        return ["npm:" + names[-1].replace("\\", "/") for names in found if names]
    return ["program:" + program, "pypi:" + _normal(program), "npm:" + program]


def _package(rest: list[str], words: tuple[str, ...], named: tuple[str, ...]) -> str | None:
    """The package a runner is asked for: the one *named* by an option, or the first argument."""
    first: str | None = None
    skip = False
    for at, part in enumerate(rest):
        if skip:
            skip = False
        elif part in named and at + 1 < len(rest):
            return rest[at + 1]
        elif part.startswith(tuple(f"{option}=" for option in named if option[:2] == "--")):
            return part.partition("=")[2]
        elif part in _VALUED:
            skip = True
        elif part == "--" or part.startswith("-") or (first is None and part in words):
            continue
        else:
            first = part
            break
    return first


def program_name(program: str) -> str:
    """``npx`` for ``npx``, ``C:\\nodejs\\npx.CMD`` and the like."""
    name = re.split(r"[\\/]", program)[-1]
    return re.sub(r"\.(cmd|exe|bat|ps1)$", "", name, flags=re.IGNORECASE).lower()


def _unversioned(name: str) -> str:
    at = name.rfind("@")
    return name[:at] if at > 0 else name


def _normal(name: str) -> str:
    """A PyPI name without version and extras, as PyPI compares names."""
    return re.sub(r"[-_.]+", "-", re.split(r"[\[@=<>~! ;]", name.strip())[0]).lower()


def _addresses(url: str) -> list[str]:
    """The address and those above it: vendors put options in the path (``/mcp/x/issues``)."""
    parts = urlsplit(url)
    path = [part for part in parts.path.split("/") if part]
    return ["url:" + "/".join([parts.hostname or "", *path[:n]]) for n in range(len(path), -1, -1)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="stateguard known",
        description="The MCP servers whose tools StateGuard already knows. Starts nothing.",
    )
    parser.add_argument("name", nargs="?", help="Show one: a package name or part of it.")
    parser.add_argument("--json", action="store_true", help="Print it as JSON.")
    args = parser.parse_args(argv)
    wanted = [k for k in servers() if not args.name or any(args.name in n for n in k.names)]
    if args.json:
        rows = [
            {"names": k.names, "version": k.version, "basis": k.basis, "tools": dict(k.kinds),
             "keys": dict(k.keys), "shown_by": dict(k.shown_by), "lags": sorted(k.lags),
             "corrects": sorted(k.corrects), "runners": sorted(k.runners), "note": k.note}
            for k in wanted
        ]  # fmt: skip
        print(json.dumps(rows, indent=2))
        return 0
    if not wanted:
        print(f"Nothing on record for {args.name!r}. `stateguard tools` asks the server itself.")
        return 1
    for known in wanted:
        kinds = [kind for kind in _HINTS if kind in known.kinds.values()]
        count = ", ".join(
            f"{sum(k == kind for k in known.kinds.values())} {kind}" for kind in kinds
        )
        print(f"{known.names[0].partition(':')[2]} ({known.basis} of {known.version}): {count}")
        if args.name:
            for kind in kinds:
                tools = sorted(t for t, k in known.kinds.items() if k == kind)
                print(f"  {kind}: {', '.join(tools)}")
            for tool, key in sorted(known.keys.items()):
                print(f"  {tool} takes a key: {key}")
            for tool, reader in sorted(known.shown_by.items()):
                late = ", after a while" if reader in known.lags else ""
                print(f"  {tool}: {reader} shows whether it ran{late}")
            if known.runners:
                print(f"  {', '.join(sorted(known.runners))}: the tool it is told to run counts")
            if known.note:
                print(f"  {known.note}")
    return 0
