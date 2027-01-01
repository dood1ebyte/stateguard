"""
One memory for several computers.

StateGuard remembers the calls that change something, so that a job that is stopped and started
again does not do them twice. It remembers them on one computer. Computers that are given the
address of the same Redis share that memory: see ``stateguard.adapters.mcp.shared_record``.

Where the address comes from, never from a command line, where others could read its password:

* ``STATEGUARD_MEMORY=redis://...``, for containers and jobs. ``off`` switches the memory off.
* ``stateguard memory set``, which keeps it in ``~/.stateguard/memory``, for its owner alone. Many
  MCP clients hand a server only a few variables, and this one would be missing without a word.

``stateguard memory`` shows whether it can be reached, and which servers share it from where.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from stateguard import bridge
from stateguard.adapters.mcp.hold_record import HoldRecord, HoldRecordError
from stateguard.changes import without_version
from stateguard.known import program_name

if TYPE_CHECKING:
    from stateguard.adapters.mcp.shared_record import SharedRecord

__all__ = ["SHARED", "address", "in_words", "main", "open_record", "same_server"]

VARIABLE = "STATEGUARD_MEMORY"
#: ``--hold-record shared``: the address that is set here.
SHARED = "shared"
#: How long a relay waits at its start for a Redis that is starting too.
PATIENCE = 5.0
_ABSOLUTE = re.compile(r"^(/|[A-Za-z]:[\\/]|~)")
_PYTHON = re.compile(r"^python[\d.]*$")


def _last(path: str) -> str:
    return re.split(r"[\\/]", path.rstrip("\\/"))[-1]


def same_server(command: list[str]) -> str:
    """
    What is the same about a server on two computers: its command, without versions and without
    the folders that things are in. The folder it is started in does not count.
    """
    first, *rest = without_version(command)
    program = first if bridge.is_url(first) else _PYTHON.sub("python", program_name(first))
    return json.dumps([program, *(_last(p) if _ABSOLUTE.match(p) else p for p in rest)])


def in_words(command: list[str]) -> str:
    """A name for people: never an argument that could be a secret, only the first plain word."""
    first, *rest = without_version(command)
    if bridge.is_url(first):
        return urlsplit(first).hostname or ""
    plain = next((p for p in rest if not p.startswith("-") and "=" not in p), "")
    return f"{program_name(first)} {_last(plain) if _ABSOLUTE.match(plain) else plain}".strip()


def _saved() -> Path:
    return Path.home() / ".stateguard" / "memory"


def address() -> str | None:
    """The address of the shared memory, if one is set for this process or this computer."""
    given = os.environ.get(VARIABLE, "").strip()
    if not given:
        try:
            given = _saved().read_text("utf-8").strip()
        except ValueError as exc:
            raise HoldRecordError(f"~/.stateguard/memory: {exc}") from exc
        except (OSError, RuntimeError):  # none, or a home folder that is not this user's
            return None
    return None if given.lower() in ("", "0", "off", "false", "no") else given


def open_record(where: str, window: float, command: list[str]) -> HoldRecord | SharedRecord:
    """The record of guarded calls at *where*: a file, or a Redis that computers share."""
    if where == SHARED:
        found = address()
        if found is None:
            raise HoldRecordError(f"none is set: {VARIABLE}, or 'stateguard memory set'")
        where = found
    if not where.startswith(("redis://", "rediss://")):
        if "://" in where:
            raise HoldRecordError("is a file or a redis:// or rediss:// address")
        return HoldRecord(where, window)
    # Not at the top: most relays need neither its TLS nor its sockets.
    from stateguard.adapters.mcp.shared_record import SharedRecord, SharedRecordError  # noqa: PLC0415

    give_up = time.monotonic() + PATIENCE
    while True:
        try:
            return SharedRecord(where, window, server=same_server(command), name=in_words(command))
        except SharedRecordError:
            if time.monotonic() > give_up:
                raise
            time.sleep(0.25)


def _ago(seconds: float) -> str:
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            count = int(seconds // size)
            return f"{count} {name}{'s' if count > 1 else ''} ago"
    return "just now"


def _save(given: str) -> None:
    path = _saved()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    new = path.with_name(f"memory.{os.getpid()}")
    new.unlink(missing_ok=True)
    with open(
        os.open(new, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8"
    ) as f:
        f.write(given + "\n")
    new.replace(path)


def _set() -> int:
    given = os.environ.get(VARIABLE, "").strip()
    if not given and sys.stdin.isatty():
        given = getpass.getpass("Address (redis://user:password@host:6379, not shown): ").strip()
    elif not given:
        given = sys.stdin.readline().strip()
    from stateguard.adapters.mcp.shared_record import look_around  # noqa: PLC0415

    try:
        where, _ = look_around(given)
        _save(given)
    except (HoldRecordError, OSError) as exc:
        print(f"Nothing was saved: {exc}", file=sys.stderr)
        return 1
    print(
        f"The shared memory works: {where}. Its address is kept in ~/.stateguard/memory, for you "
        "alone. Guarded servers use it from their next start: restart your MCP client, and do the "
        "same on the other computers."
    )
    return 0


def main(argv: list[str]) -> int:
    """``stateguard memory``: 0 if the shared memory works, 1 if not, 2 if none is set."""
    parser = argparse.ArgumentParser(
        prog="stateguard memory",
        description="The memory that computers share, so that a job that starts again on another "
        "one does not do things twice. It is a Redis (5 or later) that each of them reaches. "
        "Without a word: whether it works, and which servers use it from where.",
        epilog=f"For containers and jobs, set {VARIABLE} to the address instead.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "do",
        nargs="?",
        choices=("set", "forget"),
        help="set: ask for the address (or read a line of standard input), check it, and keep it "
        "for this computer. It may hold a password, so it is not an argument. forget: remove it.",
    )
    parser.add_argument("--json", action="store_true", help="For programs.")
    args = parser.parse_args(argv)
    if args.do == "set":
        return _set()
    if args.do == "forget":
        with contextlib.suppress(FileNotFoundError):
            _saved().unlink()
        print("This computer no longer uses a shared memory. What is in it stays for a day.")
        return 0
    found: dict[str, Any] = {"set": False, "works": False, "servers": []}
    try:
        given = address()
        found["set"] = given is not None
        if given is not None:
            from stateguard.adapters.mcp.shared_record import look_around  # noqa: PLC0415

            found["where"], found["servers"] = look_around(given)
            found["works"] = True
    except HoldRecordError as exc:
        found["set"], found["error"] = True, str(exc)
    if args.json:
        print(json.dumps(found, indent=2))
    elif not found["set"]:
        print(
            "No shared memory is set here: what was done is remembered on this computer only. "
            f"'stateguard memory set' sets one, or the variable {VARIABLE}."
        )
    elif not found["works"]:
        print(f"The shared memory does not work: {found['error']}", file=sys.stderr)
    else:
        print(f"The shared memory works: {found['where']}.")
        for one in found["servers"]:
            project = f" ({one['project']})" if one["project"] else ""
            print(f"  {one['name']}{project}")
            for computer, when in one["computers"].items():
                print(f"     started on {computer} {_ago(time.time() - when)}")
        if not found["servers"]:
            print("  No server has used it in the last day.")
        elif all(len(one["computers"]) == 1 for one in found["servers"]):
            print(
                "  Each server was on one computer so far. Once it has run on another, both are "
                "listed under it. If it is listed twice instead, its command differs between them."
            )
    return 0 if found["works"] else 1 if found["set"] else 2
