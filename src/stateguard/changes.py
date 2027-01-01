"""
A server that changed its tools since you last used it: ``stateguard changes``.

A client asks an MCP server for its tools each time it starts, and the agent acts on whatever the
answer says today. Most servers are fetched fresh (``npx -y package``), so a tool can get another
description, other arguments or a new neighbour overnight, and nobody is told.

A guarded server's first list of tools in each run is compared with the one of the run before, and
what differs is a line in ``stateguard summary``. The list itself (names, descriptions, schemas) is
kept in ``~/.stateguard/tools``, one file for each server and folder it runs in. It stays on this
machine, and ``STATEGUARD_ACTIVITY=off`` keeps nothing.
"""

from __future__ import annotations

import argparse
import contextlib
import difflib
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterator, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from stateguard.adapters.jsonschema.diff import SchemaChangeStatus
from stateguard.adapters.mcp.registry import ToolChange, ToolRegistry

__all__ = ["last_list", "main", "since_last_time", "told"]

#: The version at the end of a package's name (npm, PyPI). ``me@host`` has none.
_VERSION = re.compile(r"(?<=[\w\]])(@([\^~]?\d[\w.*-]*|latest|next|beta|alpha|canary)|==[\w.*]+)$")
#: The tag or digest at the end of an image's name.
_TAG = re.compile(r"(?<=\w)(@sha256:\w+|:[\w.-]+)$")
#: Characters that nobody sees and a model reads: a whole sentence can be written in them. One
#: joiner or variation selector is part of many emoji; several in a row are not.
UNSEEN = re.compile(
    "[\u200b\u200c\u2060-\u2064\u206a-\u206f\u202a-\u202e\u2066-\u2069\ufeff\ue000-\uf8ff"
    "\U000e0000-\U000e01ef\U000f0000-\U0010fffd]|[\u200d\ufe00-\ufe0f]{2}"
)
_UNSEEN_RUN = re.compile(rf"(?:{UNSEEN.pattern}|[\u200d\ufe00-\ufe0f])+")
#: A letter that is not Latin in a word that has Latin ones can pass for one of them.
_MIXED = re.compile(r"\w*[A-Za-z]\w*")
#: How many tools of each kind a line names.
_NAMED = 20
_READS = "readOnlyHint"
_SAME = (SchemaChangeStatus.UNCHANGED, SchemaChangeStatus.EQUIVALENT)


def _folder() -> Path:
    return Path.home() / ".stateguard" / "tools"


def without_version(command: list[str]) -> list[str]:
    program = re.split(r"[\\/]", command[0])[-1].lower()
    version = _TAG if program.startswith(("docker", "podman")) else _VERSION
    return [version.sub("", part) for part in command]


def server_id(command: list[str], *, anywhere: bool = False) -> str:
    """
    A file name for a server, whatever its version. Hashed: arguments can be keys. The folder it
    is started in counts, unless the command means the same server *anywhere* and is given no path
    from there.
    """
    here = not anywhere or any(part.startswith(".") for part in command)
    same = [os.getcwd() if here else "", *without_version(command)]
    return hashlib.sha256(json.dumps(same).encode()).hexdigest()[:24]


def _file(command: list[str]) -> Path:
    return _folder() / f"{server_id(command)}.json"


def with_names(tools: Any) -> list[dict[str, Any]]:
    """The entries of a tool list that are tools."""
    tools = tools if isinstance(tools, list) else []
    return [t for t in tools if isinstance(t, dict) and isinstance(t.get("name"), str)]


def last_list(command: list[str]) -> list[dict[str, Any]]:
    """The tools this server had in its last run; empty if that is not known."""
    try:
        return with_names(json.loads(_file(command).read_text(encoding="utf-8"))["tools"])
    except (OSError, ValueError, KeyError, TypeError):
        return []


def since_last_time(command: list[str], server: str, tools: list[Any]) -> dict[str, Any] | None:
    """
    What is different from the list this server gave last time, or None; and remember this one.

    ``{"added": [names], "removed": [names], "changed": {name: [what]}}``.
    """
    path = _file(command)
    named = with_names(tools)
    try:
        before = json.loads(path.read_text(encoding="utf-8"))["tools"]
    except (OSError, ValueError, KeyError, TypeError):
        before = None
    if before == named:
        return None
    found = _compare(before, named) if isinstance(before, list) else None
    kept: dict[str, Any] = {"server": server, "tools": named}
    if found:
        kept |= {"changed": datetime.now().astimezone().isoformat(timespec="seconds")}
        kept |= {"before": before}
    write(path, kept)
    return found


def write(path: Path, kept: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(kept, out)
        os.replace(name, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise


def _compare(before: list[Any], now: list[Any]) -> dict[str, Any] | None:
    registry = ToolRegistry()
    registry.sync(before)
    report = registry.sync(now)
    changed = {c.key.name: what for c in report.updated if (what := _what(c))}
    found = {
        "added": [c.key.name for c in report.added],
        "removed": [c.key.name for c in report.removed],
        "changed": changed,
    }
    return found if any(found.values()) else None


def _what(change: ToolChange) -> list[str]:
    """What is different about one tool, most telling first."""
    if change.previous is None or change.current is None:
        return []
    out = []
    old, new = change.previous.annotations or {}, change.current.annotations or {}
    if old.get(_READS) is True and new.get(_READS) is not True:
        out.append("no longer says that it only reads")
    schemas = change.previous.input_schema or {}, change.current.input_schema or {}
    needs_old, needs_new = (_names(s.get("required")) for s in schemas)
    takes_old, takes_new = (_names(s.get("properties")) for s in schemas)
    needs, takes = needs_new - needs_old, takes_new - takes_old - needs_new
    if needs:
        out.append(f"now needs {', '.join(sorted(needs))}")
    if takes:
        out.append(f"can now be given {', '.join(sorted(takes))}")
    if gone := takes_old - takes_new:
        out.append(f"no longer takes {', '.join(sorted(gone))}")
    same = change.schema is not None and change.schema.status in _SAME
    if "inputSchema" in change.changed_fields and not (needs or takes or gone or same):
        out.append("takes other values")
    # An argument's own description is in the schema, and an agent reads that too.
    if change.description_changed or ("inputSchema" in change.changed_fields and same):
        out.append("has another description")
    rest = {"title", "description", "inputSchema"}
    if not out and not rest.issuperset(change.changed_fields):
        out.append("says something else about itself")
    return out


def _names(part: Any) -> set[str]:
    return {str(name) for name in part} if isinstance(part, (list, dict)) else set()


def told(found: Mapping[str, Any]) -> str:
    """What :func:`since_last_time` found, in a sentence."""

    def some(names: list[Any]) -> str:
        more = f" and {len(names) - _NAMED} more" if len(names) > _NAMED else ""
        return ", ".join(map(str, names[:_NAMED])) + more

    parts = []
    if added := found.get("added"):
        parts.append(f"new: {some(added)}")
    if removed := found.get("removed"):
        parts.append(f"gone: {some(removed)}")
    changed = list(dict(found.get("changed") or {}).items())
    parts += [f"{name} {', and '.join(what)}" for name, what in changed[:_NAMED]]
    if len(changed) > _NAMED:
        parts.append(f"{len(changed) - _NAMED} more changed")
    return "its tools changed since the last time. " + "; ".join(parts)


# -- reading it --------------------------------------------------------------------------------


def _remembered() -> Iterator[dict[str, Any]]:
    """The servers whose tools have changed, latest change first."""
    found = []
    for path in _folder().glob("*.json"):
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            kept = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(kept["before"], list) and datetime.fromisoformat(kept["changed"]):
                found.append(kept)
    yield from sorted(found, key=lambda kept: str(kept["changed"]), reverse=True)


def plain(text: object) -> str:
    """A server's own words, without anything that could steer a terminal."""
    return "".join(c if c.isprintable() else " " for c in str(text))


def visible(text: str) -> str:
    """*text* as a person should read it before saying yes: with what is hidden in it."""

    def named(found: re.Match[str]) -> str:
        run = found[0]
        if UNSEEN.search(run) is None:
            return run
        ascii_tags = "".join(chr(ord(c) - 0xE0000) for c in run if 0xE0020 <= ord(c) <= 0xE007E)
        words = f", they say: {ascii_tags}" if ascii_tags else ""
        return f"<{len(run)} characters that cannot be seen{words}>"

    def spelled(found: re.Match[str]) -> str:
        return "".join(c if ord(c) < 0x250 else f"<U+{ord(c):04X}>" for c in found[0])

    return plain(_MIXED.sub(spelled, _UNSEEN_RUN.sub(named, text)))


def _differences(before: list[Any], now: list[Any], names: Mapping[str, Any]) -> Iterator[str]:
    """The old and new words of each changed tool, line by line."""
    old, new = ({t["name"]: t for t in tools} for tools in (before, now))
    for name in names:
        yield f"    {plain(name)}"
        for line in text_diff(old[name], new[name]):
            yield f"      {line}"


def text_diff(old: Mapping[str, Any], new: Mapping[str, Any]) -> Iterator[str]:
    """The lines of a tool's definition that are not the same, ``-`` before and ``+`` now."""
    texts = [json.dumps(t, indent=1, sort_keys=True, ensure_ascii=False) for t in (old, new)]
    was, is_now = (text.replace("\\n", "\n").splitlines() for text in texts)
    for line in list(difflib.unified_diff(was, is_now, lineterm="", n=0))[2:]:
        if not line.startswith("@@"):
            yield visible(line)


def main(argv: list[str]) -> int:
    """``stateguard changes [SERVER] [--json]``."""
    parser = argparse.ArgumentParser(
        prog="stateguard changes",
        description="Servers whose tools changed since an earlier run: the last change of each, "
        "with the old and the new text. Read from ~/.stateguard/tools, which never leaves here.",
        allow_abbrev=False,
    )
    parser.add_argument("server", nargs="?", help="Only servers with this in their name.")
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    args = parser.parse_args(argv)
    report = []
    for kept in _remembered():
        if args.server and args.server.lower() not in str(kept.get("server")).lower():
            continue
        if found := _compare(kept["before"], kept["tools"]):
            report.append({**kept, "found": found})
    if args.json:
        print(json.dumps(report, indent=1))
        return 0
    if not report:
        print("No guarded server has changed its tools between two runs on this machine.")
        return 0
    for kept in report:
        when = datetime.fromisoformat(kept["changed"]).strftime("%d %b %Y %H:%M")
        print(f"{plain(kept.get('server'))}, {when}: {plain(told(kept['found']))}")
        for line in _differences(kept["before"], kept["tools"], kept["found"]["changed"]):
            print(line)
        print()
    print("A description is an instruction to your agent. Read a changed one before you trust it.")
    return 0
