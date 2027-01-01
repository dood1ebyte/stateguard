"""
``stateguard.lock``: the tools that the agents of a project may use, as somebody read them.

A tool's description is an instruction to the agent, and it comes from the server anew each time.
``--pause-changed`` notices another one, but on a computer that has seen the server before. A
container, a CI job or a colleague's laptop sees it for the first time and takes what it is given.

``stateguard lock`` writes what the project's servers say of themselves (their general instructions,
and the text and the arguments of each tool) into a file that is committed with the code, where a
change to it is read like any other. ``stateguard guard --locked NAME`` then holds the server to it
everywhere: a tool that is not in the file is not shown to the agent and cannot be called, and one
that changed is shown as it is in the file and waits (:mod:`stateguard.approvals` says what counts
as a change). Without the file, or without the server in it, the guard does not start.

It holds a server to what it says, not to what it does: for that, its version has to be pinned too.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from stateguard import approvals, changes
from stateguard.approvals import READ, WRITE, Change, compared, for_agent, unseen
from stateguard.bridge import how_to_run

if TYPE_CHECKING:
    from stateguard.install import Server

__all__ = ["FILE", "LockError", "Locked", "entry", "find", "main", "read"]

#: Says of a definition whether the tool reads, writes, or None.
Kind = Callable[[Mapping[str, Any]], str | None]

FILE = "stateguard.lock"
_ABOUT = (
    "The MCP tools that agents may use here, as they were approved. Written by 'stateguard lock'. "
    "Each text is an instruction to an agent: read a change to it like a change to the code."
)
_VERSION = 1
#: What an agent or its client goes by. The rest (icons, _meta) is as the server sends it.
_PARTS = ("title", "description", "inputSchema", "outputSchema", "annotations")
#: The name under which the general instructions are asked about. No tool can be called that.
_GENERAL = "(general instructions)"


class LockError(Exception):
    """The lock file is not there, cannot be read, or does not have the server."""


# -- the file ----------------------------------------------------------------------------------


def find(given: str | None = None) -> Path:
    """The lock file: *given*, or the nearest one from the current folder upwards."""
    # An editor that does not know a variable such as ${workspaceFolder} passes it on as it is.
    if given is not None and "${" not in given:
        return Path(given)
    # Claude Code says where the project is. Others start a server in it, or in the home folder.
    starts = [Path.cwd(), *(Path(p) for p in [os.environ.get("CLAUDE_PROJECT_DIR", "")] if p)]
    for start in starts:
        for folder in (start, *start.parents):
            if (folder / FILE).is_file():
                return folder / FILE
    raise LockError(
        f"there is no {FILE} in {Path.cwd()} or above it. 'stateguard lock' makes one; "
        "if it is elsewhere, give its path with --lock-file"
    )


def _joined(text: Any) -> Any:
    """A text of several lines is a list of them in the file, so that a diff shows the line."""
    lines = isinstance(text, list) and all(isinstance(line, str) for line in text)
    return "\n".join(text) if lines else text


def _split(text: Any) -> Any:
    return text.split("\n") if isinstance(text, str) and "\n" in text else text


class Entry(NamedTuple):
    """One server in the lock file."""

    tools: dict[str, dict[str, Any]]  # each with its name, as a server lists it
    instructions: str = ""


def read(path: Path) -> dict[str, Entry]:
    """Every server in the lock file at *path*."""
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        version = kept["version"]
        if version != _VERSION:
            raise LockError(f"{path} was written by a newer StateGuard (version {version})")
        out = {}
        for server, entry in kept["servers"].items():
            tools = {
                name: {"name": name, **tool, "description": _joined(tool.get("description", ""))}
                for name, tool in entry["tools"].items()
            }
            said = _joined(entry.get("instructions", ""))
            out[server] = Entry(tools, said if isinstance(said, str) else "")
        return out
    except OSError as exc:
        raise LockError(f"{path} cannot be read: {exc.strerror}") from exc
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise LockError(f"{path} is damaged ({exc!r}); was it merged by hand?") from exc


def entry(path: Path, server: str) -> Entry:
    """What the file at *path* has of one server."""
    servers = read(path)
    if server not in servers:
        raise LockError(f"{path} has no server {server!r}. Run 'stateguard lock' in the project")
    return servers[server]


def _spelled(found: re.Match[str]) -> str:
    return "".join(json.dumps(c)[1:-1] for c in found[0])


def write(path: Path, servers: Mapping[str, Entry]) -> None:
    """Write the file so that a diff can be read, and nothing in it is invisible."""
    table = {}
    for server, entry in sorted(servers.items()):
        tools = {
            name: {
                key: _split(tool[key]) if key == "description" else tool[key]
                for key in _PARTS
                if tool.get(key) is not None
            }
            for name, tool in sorted(entry.tools.items())
        }
        said = {"instructions": _split(entry.instructions)} if entry.instructions else {}
        table[server] = {**said, "tools": tools}
    kept = {"about": _ABOUT, "version": _VERSION, "servers": table}
    text = changes.UNSEEN.sub(_spelled, json.dumps(kept, indent=2, ensure_ascii=False))
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{FILE}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text + "\n")
        os.chmod(name, mode)
        os.replace(name, path)
    except OSError:
        Path(name).unlink(missing_ok=True)
        raise


# -- holding a server to it --------------------------------------------------------------------


class Locked:
    """One relay's view of the lock file. Takes the place of :class:`approvals.Approvals`."""

    def __init__(self, path: Path, server: str, kind: Kind) -> None:
        self._path = path
        self._server = server
        self._kind = kind
        self._stamp = approvals.stamp(path)
        self._entry = entry(path, server)
        self._listed: list[Any] = []
        self._waiting: dict[str, Change] = {}

    def _new_in(self, tool: dict[str, Any]) -> Change:
        locked = self._entry.tools.get(tool["name"])
        if locked is None:
            return Change([f"is not in {FILE}"], True)
        return compared(locked, tool, self._kind)

    def listed(self, server: str, tools: list[Any]) -> dict[str, Change]:
        """The server's tools as it lists them now. Returns what waits, and why."""
        self._listed = tools
        waiting: dict[str, Change] = {}
        for tool in changes.with_names(tools):
            new, had = self._new_in(tool), waiting.get(tool["name"])
            if new.what and not (had is not None and had.stops):
                waiting[tool["name"]] = new
        self._waiting = waiting
        return dict(waiting)

    def general(self, server: str, text: str) -> str:
        """The server's general instructions, as the agent may see them."""
        if not text.strip() or approvals.same_text(self._entry.instructions, text):
            return text
        return (
            f"{self._entry.instructions}{approvals.OURS} The server has newer general "
            f"instructions. The user can read and allow them with '{how_to_run()} lock'."
        ).lstrip()

    def shown(self, tools: list[Any]) -> list[Any]:
        """A page of the server's list as the agent may see it: as locked, and nothing else."""
        out = []
        for tool in changes.with_names(tools):
            if (locked := self._entry.tools.get(tool["name"])) is not None:
                new = self._new_in(tool)
                how = f"{how_to_run()} lock"
                out.append(approvals.as_approved(locked, tool, new, how) if new.what else tool)
        return out

    def paused(self, tool: str) -> list[str]:
        """Why calls to *tool* are not sent; empty if they are."""
        if tool not in self._entry.tools:
            return [f"is not in {FILE}"]
        one = self._waiting.get(tool)
        return list(one.what) if one is not None and one.stops else []

    def allowed(self) -> bool:
        """Whether the file says something else since the last look."""
        stamp = approvals.stamp(self._path)
        if stamp == self._stamp:
            return False
        self._stamp, before = stamp, self._entry
        try:
            self._entry = entry(self._path, self._server)
        except LockError:
            return False  # somebody is at it: what it said before counts
        self.listed(self._server, self._listed)
        return self._entry != before

    def message(self, tool: str, what: list[str]) -> str:
        """The answer to a call that is not sent, for the agent."""
        if tool not in self._entry.tools:
            why = (
                f"the tool {tool!r} is not in {FILE}, the list of the tools that may be used in "
                "this project"
            )
        else:
            why = (
                f"the tool {tool!r} is not what it was when it was locked. It "
                f"{for_agent(what)}. What you see of the tool is what is in {FILE}"
            )
        return (
            f"Not sent: {why}. This call did not run. Calling it again will not help, and this is "
            "not yours to approve, to change in the file, or to work around with another tool. "
            "Tell the person you work for. They can read what the server says now, and allow it, "
            f"by running '{how_to_run()} lock' in a terminal in the project's folder."
        )


# -- making it ---------------------------------------------------------------------------------


class _Asked(NamedTuple):
    """What a server says now that the file does not."""

    tool: str
    what: list[str]
    old: dict[str, Any]
    new: dict[str, Any] | None  # None: it is gone


class _Found(NamedTuple):
    """One server of the project, and what it says."""

    key: str
    places: list[Server]
    entry: Entry | None  # None: it could not be asked
    asked: list[_Asked]
    error: str = ""


def _kinds(options: list[str], command: list[str]) -> Kind:
    from stateguard.inspect_tools import classify  # noqa: PLC0415 -- not when a relay starts
    from stateguard.known import identify  # noqa: PLC0415

    known = identify(command)

    def kind(tool: Mapping[str, Any]) -> str | None:
        found = classify(tool, options, known)["kind"]
        return None if found == "undecided" else READ if found == "read" else WRITE

    return kind


def _differs(old: Entry, new: Entry, kind: Kind) -> list[_Asked]:
    out = []
    if not approvals.same_text(old.instructions, new.instructions):
        said = [{"text": entry.instructions} for entry in (old, new)]
        out.append(_Asked(_GENERAL, ["are not what they were"], said[0], said[1]))
    for name in sorted(old.tools.keys() | new.tools.keys()):
        was, now = old.tools.get(name), new.tools.get(name)
        if now is None:
            out.append(_Asked(name, ["is gone"], was or {}, None))
        elif was is None:
            hidden = ["has text in characters that cannot be seen"] if unseen(now) else []
            out.append(_Asked(name, ["is new", *hidden], {}, now))
        elif what := compared(was, now, kind).what:
            out.append(_Asked(name, what, was, now))
    return out


def _first(entry: Entry) -> Entry:
    """What of a server that is new to the file is taken without a question."""
    plain = {name: tool for name, tool in entry.tools.items() if not unseen(tool)}
    hidden = changes.UNSEEN.search(entry.instructions) is not None
    return Entry(plain, "" if hidden else entry.instructions)


def _taken(old: Entry, asked: list[_Asked]) -> Entry:
    """*old* with what somebody said yes to."""
    tools, said = dict(old.tools), old.instructions
    for one in asked:
        if one.tool == _GENERAL:
            said = (one.new or {}).get("text", "")
        elif one.new is None:
            tools.pop(one.tool, None)
        else:
            tools[one.tool] = one.new
    return Entry(tools, said)


def _options(server: Server) -> tuple[list[str], list[str], list[str]]:
    from stateguard.install import split_guard  # noqa: PLC0415

    parts = split_guard(server.argv)
    assert parts is not None
    return parts


def _lock_options(options: list[str]) -> tuple[str | None, list[str]]:
    """The name that a guard is locked to, and its other options."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--locked")
    parser.add_argument("--lock-file")
    found, rest = parser.parse_known_args(options)
    return found.locked, rest


def _keys(servers: list[Server], root: Path) -> dict[str, list[Server]]:
    """The project's servers by their name in the file. One in two configs is one server."""
    by_name: dict[str, list[Server]] = {}
    for server in servers:
        by_name.setdefault(server.name, []).append(server)
    out: dict[str, list[Server]] = {}
    for name, same in by_name.items():
        commands = {json.dumps(changes.without_version(_options(s)[2])) for s in same}
        for server in same:
            locked, _ = _lock_options(_options(server)[1])
            file = server.file.relative_to(root).as_posix()
            key = locked or (name if len(commands) == 1 else f"{name}@{file}")
            out.setdefault(key, []).append(server)
    return out


def _ask(server: Server, options: list[str], command: list[str]) -> Entry | str:
    """What the server says of itself now, or why it did not."""
    from stateguard.inspect_tools import listing  # noqa: PLC0415

    found = listing(server.spec, server.folder, command)
    if "error" in found:
        return str(found["error"])
    tools: dict[str, dict[str, Any]] = {}
    for tool in changes.with_names(found["tools"]):
        kept = {key: tool[key] for key in _PARTS if tool.get(key) is not None}
        tools.setdefault(tool["name"], {"name": tool["name"], "description": "", **kept})
    return Entry(tools, str(found.get("instructions") or ""))


def _look(key: str, places: list[Server], servers: Mapping[str, Entry]) -> _Found:
    _, options, command = _options(places[0])
    now = _ask(places[0], options, command)
    if isinstance(now, str):
        return _Found(key, places, None, [], now)
    old = servers[key] if key in servers else _first(now)
    return _Found(key, places, old, _differs(old, now, _kinds(options, command)))


def _say_yes(question: str) -> str:
    try:
        return input(question).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""


def _show(one: _Asked) -> None:
    print(changes.plain(f"  {one.tool} {', and '.join(one.what)}"))
    if one.new is not None:
        for line in changes.text_diff(one.old, one.new):
            print(f"    {line}")


def _decide(found: _Found) -> list[_Asked]:
    """What of a server's differences a person says yes to, at a terminal."""
    many = len(found.asked) > 1
    which = " (y: all of it, o: one by one)" if many else ""
    answer = _say_yes(f"Take this into {FILE} for {found.key}?{which} [y/N{'/o' if many else ''}] ")
    if answer in ("y", "yes"):
        return found.asked
    if not many or answer not in ("o", "one"):
        return []
    yes = ("y", "yes")
    return [one for one in found.asked if _say_yes(f"  {changes.plain(one.tool)}? [y/N] ") in yes]


def _into_configs(found: list[_Found], root: Path) -> list[str]:
    """Have each guard hold its server to the file. Returns the configs that were changed."""
    from stateguard.install import _apply, _repinned, _with_argv  # noqa: PLC0415

    new, files = [], set()
    for one in found:
        for server in one.places:
            runs, options, command = _options(server)
            if _lock_options(options)[0] is not None:
                continue
            lock = ["--locked", one.key]
            if server.client in ("Cursor", "VS Code") and server.folder == root:
                lock += ["--lock-file", "${workspaceFolder}/" + FILE]
            # An older StateGuard would not know the option, and not start.
            argv = [*_repinned(runs), *options, *lock, "--", *command]
            new.append((server, _with_argv(server.spec, argv)))
            files.add(server.file.relative_to(root).as_posix())
    _apply(new)
    return sorted(files)


def _remove(name: str, path: Path, places: dict[str, list[Server]]) -> int:
    from stateguard.install import _apply, _with_argv  # noqa: PLC0415

    servers = read(path) if path.exists() else {}
    if name not in servers and name not in places:
        print(f"stateguard lock: {FILE} has no server {name!r}", file=sys.stderr)
        return 2
    new = []
    for server in places.get(name, []):
        runs, options, command = _options(server)
        rest = _lock_options(options)[1]
        new.append((server, _with_argv(server.spec, [*runs, *rest, "--", *command])))
    _apply(new)
    if servers.pop(name, None) is not None:
        write(path, servers)
    print(f"{name} is no longer held to {FILE}.")
    return 0


def _report(found: list[_Found], *, check: bool) -> list[dict[str, Any]]:
    out = []
    for one in found:
        locked = all(_lock_options(_options(s)[1])[0] is not None for s in one.places)
        out.append(
            {
                "server": one.key,
                "files": [str(s.file) for s in one.places],
                "tools": len(one.entry.tools) if one.entry is not None else None,
                "held": locked,
                **({"error": one.error} if one.error else {}),
                "differences": [{"tool": a.tool, "what": a.what} for a in one.asked],
            }
        )
    return out


def _parsed(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="stateguard lock",
        description="Writes what this project's guarded MCP servers say of themselves into "
        f"{FILE}, and has StateGuard hold them to it, on every computer: commit the file. A tool "
        "that is not in it cannot be called, and one that changed waits. Run it again to read "
        "what is new: it shows the old and the new text and asks. That needs a terminal, because "
        "the answer has to be a person's. It starts the servers to ask them.",
        allow_abbrev=False,
    )
    parser.add_argument("server", nargs="*", help="Only these servers.")
    parser.add_argument("--dir", default=".", help="The project (default: this directory).")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Change nothing. Exit 1 if a server says something else than the file, or is not "
        "held to it. For CI.",
    )
    parser.add_argument("--remove", metavar="SERVER", help="No longer hold this server to it.")
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    args = parser.parse_args(argv)
    if not Path(args.dir).is_dir():
        parser.error(f"--dir {args.dir}: not a directory")
    return args


def _locked(args: argparse.Namespace) -> int:
    from stateguard.install import scan  # noqa: PLC0415

    root = Path(args.dir).resolve()
    path = root / FILE
    everything = scan(root, code=False).servers
    places = _keys([s for s in everything if s.state == "guarded"], root)
    if args.remove:
        return _remove(args.remove, path, places)
    if unknown := [name for name in args.server if name not in places]:
        print(f"stateguard lock: no guarded server {unknown[0]!r} here", file=sys.stderr)
        return 2
    if not places:
        print(
            f"stateguard lock: no guarded MCP server in {root}. Run 'stateguard install' first",
            file=sys.stderr,
        )
        return 2
    servers = read(path) if path.exists() else {}
    wanted = [key for key in places if not args.server or key in args.server]
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda key: _look(key, places[key], servers), wanted))
    asks = approvals.somebody_there() and not args.json and not args.check
    left, now = [], dict(servers)
    for one in found:
        fresh = one.key not in servers
        if not args.json:
            _tell(one, fresh=fresh, check=args.check)
        if one.entry is None:
            left.append(one.key)
            continue
        taken = _decide(one) if asks and one.asked else []
        if len(taken) < len(one.asked) or (args.check and fresh):
            left.append(one.key)
        now[one.key] = _taken(one.entry, taken)
    held: list[str] = []
    if not args.check:
        if now != servers:
            write(path, now)
        held = _into_configs([one for one in found if one.key in now], root)
    else:
        loose = [r["server"] for r in _report(found, check=True) if not r["held"]]
        left += [key for key in loose if key not in left]
    return _told(args, found, left, held, path, written=not args.check and now != servers)


def _tell(one: _Found, *, fresh: bool, check: bool) -> None:
    where = ", ".join(str(s.file.name) for s in one.places)
    if one.entry is None:
        print(f"{one.key} ({where}): could not be asked: {one.error}")
        return
    count = len(one.entry.tools)
    if fresh:
        state = f"is not in {FILE}" if check else f"new in {FILE}, {count} tool(s)"
    elif one.asked:
        state = f"{len(one.asked)} difference(s) from {FILE}"
    else:
        state = f"as in {FILE}, {count} tool(s)"
    print(f"{one.key} ({where}): {state}")
    for asked in one.asked:
        _show(asked)


def _told(
    args: argparse.Namespace,
    found: list[_Found],
    left: list[str],
    held: list[str],
    path: Path,
    *,
    written: bool,
) -> int:
    steps = []
    if written or held:
        where = f" with {', '.join(held)}" if held else ""
        steps.append(f"Read {FILE} and commit it{where}. Then restart your MCP client.")
    if any(one.asked and one.key in left for one in found) and not args.check:
        steps.append(
            f"A person has to read what is new: run '{how_to_run()} lock' in a terminal in "
            f"{path.parent}."
        )
    if args.json:
        rows = [
            {**row, "done": row["server"] not in left} for row in _report(found, check=args.check)
        ]
        print(json.dumps({"lock": str(path), "servers": rows, "next": steps}, indent=1))
        return 1 if left else 0
    print()
    if left:
        print(f"Not as in {FILE}: {', '.join(left)}.")
    elif args.check:
        print(f"Every server says what is in {FILE}.")
    for step in steps:
        print(step)
    return 1 if left else 0


def main(argv: list[str]) -> int:
    """``stateguard lock``: 0 if all is as in the file, 1 if something waits, 2 if it cannot be."""
    from stateguard.configs import ConfigError  # noqa: PLC0415

    args = _parsed(argv)
    try:
        return _locked(args)
    except (LockError, ConfigError, OSError) as exc:
        print(f"stateguard lock: {exc}", file=sys.stderr)
        return 2
