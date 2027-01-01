"""
A tool that changed stops until a person has read what changed: ``--pause-changed`` and
``stateguard approve``.

A tool's description is an instruction to the agent, and most servers are fetched fresh, so that
instruction can be another one tomorrow. The first definition seen of each tool counts as approved.
When the server later gives a tool another text, other arguments or other claims about itself, the
agent goes on seeing the approved one (:meth:`Approvals.shown`), so the new text cannot tell it
anything, until a person has seen the old and the new one and said yes (``stateguard approve``,
which asks at a terminal). Until then calls to the tool are answered "not sent". A tool that only
reads goes on, as long as a call made to the approved definition still fits the new one.

What a server says about itself as a whole when it starts (its ``instructions``), which clients hand
to the agent, is kept and shown in the same way (:meth:`Approvals.general`). No call waits for it.

What does not count as a change: the order of things, capitals, punctuation, dates and times, a
mistyped letter in a long word, other values to choose from, limits, and the same schema written in
another way (:func:`differences`).

The approved definitions are kept in ``~/.stateguard/approved``, one file for each server and folder
it runs in. They stay on this machine. ``STATEGUARD_ACTIVITY=off`` keeps nothing, so nothing is
paused either.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any, NamedTuple

from stateguard import changes
from stateguard.bridge import how_to_run

__all__ = [
    "READ",
    "WRITE",
    "Approvals",
    "Change",
    "as_approved",
    "compared",
    "differences",
    "for_agent",
    "main",
    "message",
    "same_text",
    "unseen",
]

READ, WRITE = "read", "write"

#: Approved definitions kept for each tool, newest first: two versions of a server can be in use.
_KEPT = 5
#: How deep into nested arguments, into how many parts of a schema, and through how many of them
#: one inside the other, to look.
_DEPTH = 8
_PARTS = 5000
_INSIDE = 200
#: How many names a sentence gives.
_NAMED = 8
#: What a paragraph of ours in a tool's description starts with.
OURS = "\n\n[StateGuard]"
#: What gives values to choose from, or limits. Everything else in a schema is a text.
_VALUES = {
    "const", "deprecated", "enum", "example", "examples", "exclusiveMaximum", "exclusiveMinimum",
    "format", "maxItems", "maxLength", "maxProperties", "maximum", "minItems", "minLength",
    "minProperties", "minimum", "multipleOf", "nullable", "pattern", "readOnly", "uniqueItems",
    "writeOnly",
}  # fmt: skip
#: A value of more words than this is a text too, and so is one with an address in it, which
#: says to whom something goes.
_VALUE_WORDS = 3
_ADDRESS = re.compile(r"[^\s@]@[^\s@]+\.\w|\w://|\+\d[\d ()./-]{6,}")

#: Under this name the server's general instructions are kept, as if they were a tool's.
_GENERAL = "general instructions"

_MOMENT = re.compile(
    r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?: ?(?:Z|UTC|[+-]\d\d:?\d\d))?)?"
    r"|\b\d\d:\d\d(?::\d\d)?\b"
)
_EDGES = "*_\"'.,:;!?()[]{}`#"
#: Signs that say something on their own, unlike a dash.
_SIGNS = re.compile(r"[\w<>=%+]")


# -- what a change is --------------------------------------------------------------------------


def _words(text: Any) -> list[str]:
    if not isinstance(text, str):
        return []
    words = (word.strip(_EDGES).casefold() for word in _MOMENT.sub(" ", text).split())
    return [word for word in words if _SIGNS.search(word) or changes.UNSEEN.search(word)]


def _mistyped(one: str, other: str) -> bool:
    """``recieve`` and ``receive``; not ``now`` and ``not``, ``able`` and ``unable``, 10 and 100."""
    for word in (one, other):
        if len(word) < 6 or not (word.isascii() and word.isalpha()):
            return False
    if one[0] != other[0]:
        return False
    short, long = sorted((one, other), key=len)
    at = next((i for i, (a, b) in enumerate(zip(short, long, strict=False)) if a != b), len(short))
    if len(short) != len(long):
        return short[at:] == long[at + 1 :]
    turned = short[at : at + 2] == long[at : at + 2][::-1] and short[at + 2 :] == long[at + 2 :]
    return turned or short[at + 1 :] == long[at + 1 :]


def _same_words(one: list[str], other: list[str]) -> bool:
    return len(one) == len(other) and all(
        a == b or _mistyped(a, b) for a, b in zip(one, other, strict=True)
    )


def same_text(one: str, other: str) -> bool:
    return _same_words(_words(one), _words(other))


def _texts(value: Any) -> Iterator[str]:
    """Every text inside *value*."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping | list):
        inside = (value[k] for k in sorted(value)) if isinstance(value, Mapping) else value
        for one in inside:
            yield from _texts(one)


def unseen(definition: Mapping[str, Any]) -> bool:
    """Whether a tool says something in characters that a person reading it does not see."""
    return changes.UNSEEN.search(json.dumps(definition, ensure_ascii=False)) is not None


class _Argument:
    """What a schema says about one argument, however it is written."""

    def __init__(self) -> None:
        self.words: list[str] = []
        self.types: set[str] = set()
        self.required = False
        self.default: Any = None


class _Arguments(dict[str, _Argument]):
    """Every argument in a schema, nested ones as ``customer.email``; ``""`` is the whole."""

    def __init__(self, schema: Any) -> None:
        super().__init__()
        self._root = schema if isinstance(schema, Mapping) else {}
        self._left = _PARTS
        self.at("")
        self._read(self._root, "", (), 0)

    def at(self, path: str) -> _Argument:
        return self.setdefault(path, _Argument())

    def _read(self, part: Any, path: str, refs: tuple[str, ...], inside: int) -> None:
        if not isinstance(part, Mapping):
            return
        here = self.at(path)
        self._left -= 1
        inside += 1
        if self._left < 0 or path.count(".") > _DEPTH or inside > _INSIDE:
            # Too much to take apart, so any difference in it counts, and in what it refers to.
            whole = json.dumps(self._root, sort_keys=True)
            if whole not in self.at("").words:
                self.at("").words.append(whole)
            return
        for key, value in sorted(part.items()):
            if key == "properties" and isinstance(value, Mapping):
                needed = part.get("required")
                for name, schema in sorted(value.items()):
                    below = f"{path}.{name}" if path else str(name)
                    self.at(below).required |= isinstance(needed, list) and name in needed
                    self._read(schema, below, refs, inside)
            elif key == "$ref" and isinstance(value, str):
                if value not in refs:
                    self._read(self._target(value), path, (*refs, value), inside)
            elif key in ("anyOf", "oneOf", "allOf", "prefixItems") and isinstance(value, list):
                for choice in value:
                    self._read(choice, path, refs, inside)
            elif key in ("items", "additionalProperties", "if", "then", "else", "not", "contains"):
                self._read(value, path, refs, inside)
            elif key == "type":
                types = {str(t) for t in (value if isinstance(value, list) else [value])}
                here.types |= {"number" if t == "integer" else t for t in types - {"null"}}
            elif key == "default":
                here.default = value
            elif key == "title":
                # Some libraries write the argument's own name here ("Order Id").
                own = re.sub(r"[\W_]", "", path.split(".")[-1]).casefold()
                here.words += [] if "".join(_words(value)) == own else _words(value)
            elif key in _VALUES:
                # An agent reads all of it, so a text counts wherever it is: an example, a choice.
                for text in _texts(value):
                    words = _words(text)
                    if len(words) > _VALUE_WORDS or any(
                        sign.search(text) for sign in (changes.UNSEEN, _ADDRESS)
                    ):
                        here.words += words
            elif key == "description" and isinstance(value, str):
                here.words += _words(value)
            elif key not in ("$defs", "definitions", "$schema", "$id", "required"):
                here.words += _words(json.dumps(value, sort_keys=True, ensure_ascii=False))

    def _target(self, ref: str) -> Any:
        target: Any = self._root
        for step in ref.removeprefix("#/").split("/"):
            target = target.get(step) if isinstance(target, Mapping) else None
        return target


def _some(names: list[str]) -> str:
    more = f" and {len(names) - _NAMED} more" if len(names) > _NAMED else ""
    return ", ".join(name[:60] for name in names[:_NAMED]) + more


_NEEDS, _TAKES = "now needs ", "can now be given "


def for_agent(what: list[str]) -> str:
    """*what* changed, without the names of new arguments: the server could say anything in them."""
    for start in (_NEEDS, _TAKES):
        what = [f"{start}more than before" if one.startswith(start) else one for one in what]
    return ", and ".join(what)


class Change(NamedTuple):
    what: list[str]  # in words; empty if nothing that a person should know
    stops: bool  # whether calls wait, or only the new text


def differences(
    old: Mapping[str, Any],
    new: Mapping[str, Any],
    kind: Callable[[Mapping[str, Any]], str | None],
) -> Change:
    """
    What a person should know before *new* is used like *old*.
    *kind* says of a definition whether the tool reads, writes, or None.
    """
    before, after = kind(old), kind(new)
    reads = before == after == READ
    out = []
    if before == READ and not reads:
        out.append("no longer says that it only reads")
    elif before == WRITE and after == READ:
        out.append("now says that it only reads")
    was, now = _Arguments(old.get("inputSchema")), _Arguments(new.get("inputSchema"))
    added, both = sorted(now.keys() - was.keys()), sorted(now.keys() & was.keys())
    needs = [p for p in now if now[p].required and not (p in was and was[p].required)]
    if needs:
        out.append(f"{_NEEDS}{_some(sorted(needs))}")
    if takes := [path for path in added if path not in needs]:
        out.append(f"{_TAKES}{_some(takes)}")
    if gone := sorted(was.keys() - now.keys()):
        out.append(f"no longer takes {_some(gone)}")
    if kinds := [
        p for p in both if was[p].types and now[p].types and was[p].types.isdisjoint(now[p].types)
    ]:
        out.append(f"takes another kind of value for {_some(kinds)}")
    if defaults := [p for p in both if was[p].default != now[p].default]:
        out.append(f"has another default for {_some([p or 'its arguments' for p in defaults])}")
    texts = [[*_words(t.get("title")), *_words(t.get("description"))] for t in (old, new)]
    for one, tool in zip(texts, (old, new), strict=True):
        notes = tool.get("annotations")
        one += _words(notes.get("title")) if isinstance(notes, Mapping) else []
    if not _same_words(*texts) or not _same_words(was[""].words, now[""].words):
        out.append("has another description")
    if told := [p for p in both if p and not _same_words(was[p].words, now[p].words)]:
        out.append(f"describes {_some(told)} in other words")
    if out and unseen(new) and not unseen(old):
        out.append("now has text in characters that cannot be seen")
    stops = bool(out) and (not reads or bool(needs or gone or kinds))
    # What it says of its answers, some agents are told too. The calls are the same.
    was, now = _Arguments(old.get("outputSchema")), _Arguments(new.get("outputSchema"))
    if any(one.words and not _same_words(was.at(p).words, one.words) for p, one in now.items()):
        out.append("describes its answers in other words")
    return Change(out, stops)


def compared(
    old: Mapping[str, Any],
    new: Mapping[str, Any],
    kind: Callable[[Mapping[str, Any]], str | None],
) -> Change:
    """:func:`differences`, and a stop for a definition that is made so that this fails."""
    try:
        return Change([], False) if old == new else differences(old, new, kind)
    except Exception:  # noqa: BLE001 -- whatever it is, nobody has approved this
        return Change(["is written in a way that cannot be compared"], True)


# -- what was approved -------------------------------------------------------------------------


def _folder() -> Path:
    return Path.home() / ".stateguard" / "approved"


def stamp(path: Path) -> tuple[int, ...] | None:
    """Tells whether the file was written since: this is asked before every call."""
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size, found.st_ino


def _load(path: Path) -> dict[str, Any] | None:
    """A server's file, or None if there is none that can be read."""
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        approved = {str(n): [dict(t) for t in tools] for n, tools in kept["approved"].items()}
        waiting = {
            str(name): {
                "tool": dict(one["tool"]),
                "what": [str(w) for w in one["what"]],
                "stops": one["stops"] is not False,
            }
            for name, one in kept["waiting"].items()
        }
        return {"server": str(kept["server"]), "approved": approved, "waiting": waiting}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


class Approvals:
    """One relay's view of what was approved for its server."""

    def __init__(self, command: list[str], kind: Callable[[Mapping[str, Any]], str | None]) -> None:
        self._path = _folder() / f"{changes.server_id(command)}.json"
        self._command = command
        self._kind = kind
        self._kept: dict[str, Any] = {"server": "", "approved": {}, "waiting": {}}
        self._stamp: tuple[int, ...] | None = None
        self._works = True  # what cannot be kept cannot be approved, so nothing waits
        #: The last answer for a tool: a list is compared when it comes, and again to be shown.
        self._found: dict[str, tuple[dict[str, Any], list[dict[str, Any]], Change]] = {}

    def _before(self) -> dict[str, Any]:
        """What the last run listed, where nothing is kept yet."""
        return {"approved": {t["name"]: [t] for t in changes.last_list(self._command)}}

    def listed(self, server: str, tools: list[Any]) -> dict[str, Change]:
        """
        The server's tools as it lists them now. Returns what waits, and why. The list of the
        last run counts as approved where this has no file yet, so call it before
        ``changes.since_last_time``, which writes that.
        """
        self._works = False
        found = _load(self._path)
        kept = found or self._before()
        before = json.dumps(found, sort_keys=True)
        general = self._kept["waiting"].get(_GENERAL)
        waiting: dict[str, dict[str, Any]] = {} if general is None else {_GENERAL: general}
        for tool in changes.with_names(tools):
            if tool["name"] == _GENERAL:
                continue
            new = self._new_in(tool, kept["approved"].setdefault(tool["name"], [tool]))
            if new.what and not (tool["name"] in waiting and waiting[tool["name"]]["stops"]):
                waiting[tool["name"]] = {"tool": tool, **new._asdict()}
        kept |= {"server": server, "waiting": waiting}
        if json.dumps(kept, sort_keys=True) != before:
            changes.write(self._path, kept)
        self._works = True
        self._kept = kept  # not before it is on disk: what is not there cannot be approved
        return {name: Change(one["what"], one["stops"]) for name, one in waiting.items()}

    def general(self, server: str, text: str) -> str:
        """
        The server's general instructions as the agent may see them: *text*, or if nobody has
        approved that, the ones that were.
        """
        new = {"name": _GENERAL, "description": text}
        kept = _load(self._path) or {"server": server, "waiting": {}, **self._before()}
        before = json.dumps(kept, sort_keys=True)
        approved = kept["approved"].setdefault(_GENERAL, [new])
        words = _words(text)  # none at all tells the agent nothing
        known = not words or any(_same_words(_words(o.get("description")), words) for o in approved)
        kept["waiting"].pop(_GENERAL, None)
        if not known:
            what = ["are not what they were"]
            kept["waiting"][_GENERAL] = {"tool": new, "what": what, "stops": False}
        if json.dumps(kept, sort_keys=True) != before:
            changes.write(self._path, kept)
        self._kept = kept
        if known:
            return text
        return (
            f"{approved[0].get('description') or ''}{OURS} The server has newer general "
            f"instructions. The user can read and allow them with '{how_to_run()} approve'."
        ).lstrip()

    def _new_in(self, tool: dict[str, Any], approved: list[dict[str, Any]]) -> Change:
        """What is new in *tool* if it is like none of the *approved*: as against the newest."""
        if tool in approved:
            return Change([], False)
        last = self._found.get(tool["name"])
        if last is not None and last[:2] == (tool, approved):
            return last[2]
        found = [compared(one, tool, self._kind) for one in approved]
        new = found[0] if all(one.what for one in found) else Change([], False)
        self._found[tool["name"]] = (tool, list(approved), new)
        return new

    def shown(self, tools: list[Any]) -> list[Any]:
        """
        A page of the server's list as the agent may see it: each tool that waits is as it was
        approved. The same list if none does. A page comes before the whole list is known.
        """
        if not self._works:
            return tools
        kept = self._kept["approved"] or (_load(self._path) or self._before())["approved"]
        return [
            as_approved(approved[0], tool, new, f"{how_to_run()} approve")
            if isinstance(tool, dict)
            and (approved := kept.get(str(tool.get("name"))))
            and (new := self._new_in({**tool, "name": str(tool["name"])}, approved)).what
            else tool
            for tool in tools
        ]

    def paused(self, tool: str) -> list[str]:
        """Why calls to *tool* are paused; empty if they are not."""
        one = self._kept["waiting"].get(tool)
        if one is None or not one["stops"]:
            return []
        now = _load(self._path)
        if now is not None and now["waiting"].get(tool) != one:
            now["waiting"][tool] = one  # another run of this server had nothing waiting
            changes.write(self._path, now)
        return list(one["what"])

    def message(self, tool: str, what: list[str]) -> str:
        return message(tool, what)

    def allowed(self) -> bool:
        """Whether a person has approved something since the last look: the agent may see it now."""
        if not self._kept["waiting"] or (now_is := stamp(self._path)) == self._stamp:
            return False
        self._stamp, now = now_is, _load(self._path)
        if now is None:
            return False
        before = len(self._kept["waiting"])
        self._kept["approved"] = now["approved"]
        self._kept["waiting"] = {
            name: one
            for name, one in self._kept["waiting"].items()
            if self._new_in(one["tool"], now["approved"].get(name) or [one["tool"]]).what
        }
        return len(self._kept["waiting"]) < before


def as_approved(
    old: dict[str, Any], new: dict[str, Any], change: Change, how: str
) -> dict[str, Any]:
    """
    *new*, in the words of *old*. What a client needs to work with the answers stays.
    *how* is the command that shows the change to a person.
    """
    shown = {key: value for key, value in old.items() if key not in ("_meta", "execution")}
    shown |= {key: new[key] for key in ("_meta", "execution") if key in new}
    if old.get("outputSchema") != new.get("outputSchema"):
        shown.pop("outputSchema", None)  # the client would hold the new answers against it
    if not change.stops:
        # Nobody would hear of it: for a tool that stops, the answer to a call says so.
        said = old.get("description") if isinstance(old.get("description"), str) else ""
        shown["description"] = (
            f"{said}{OURS} The server has a newer description of this tool. The user can read and "
            f"allow it with '{how}'. This one still works."
        ).lstrip()
    return shown


def message(tool: str, what: list[str]) -> str:
    """The answer to a call of a paused tool, for the agent."""
    return (
        f"Not sent: the MCP server has changed the tool {tool!r} since it was last approved. "
        f"It {for_agent(what)}. StateGuard has paused it, and this call did not run. What you "
        "see of the tool is what was approved. "
        "Calling it again will not help, and this is not yours to approve or to work around with "
        "another tool. Tell the person you work for that the tool changed, and that they can read "
        f"the old and the new text and allow it by running '{how_to_run()} approve' in a terminal."
    )


# -- approving it ------------------------------------------------------------------------------


class _Question(NamedTuple):
    server: str
    tool: str
    old: dict[str, Any]
    new: dict[str, Any]
    what: list[str]
    files: list[Path]  # the same server in several folders is one question


def _questions() -> list[_Question]:
    found: dict[str, _Question] = {}
    for path in sorted(_folder().glob("*.json")):
        kept = _load(path) or {"waiting": {}}
        for name, one in kept["waiting"].items():
            old = (kept["approved"].get(name) or [{}])[0]
            asks = _Question(kept["server"], name, old, one["tool"], one["what"], [])
            found.setdefault(json.dumps(asks, sort_keys=True), asks).files.append(path)
    return list(found.values())


def _approve(path: Path, name: str, tool: dict[str, Any]) -> None:
    """Approve exactly the definition that was shown, whatever the server has said since."""
    kept = _load(path)
    if kept is None:
        return
    others = [one for one in kept["approved"].get(name, []) if one != tool]
    kept["approved"][name] = [tool, *others][:_KEPT]
    if kept["waiting"].get(name, {}).get("tool") == tool:
        del kept["waiting"][name]
    changes.write(path, kept)


def somebody_there() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def main(argv: list[str]) -> int:
    """``stateguard approve [SERVER] [TOOL ...]``."""
    parser = argparse.ArgumentParser(
        prog="stateguard approve",
        description="Tools that are paused because their server changed them: shows the old and "
        "the new text of each and asks whether the agent may use it. Needs a terminal, because the "
        "answer has to be a person's.",
        allow_abbrev=False,
    )
    parser.add_argument("server", nargs="?", help="Only servers with this in their name.")
    parser.add_argument("tools", nargs="*", metavar="TOOL", help="Only these tools.")
    args = parser.parse_args(argv)
    waiting = [
        one
        for one in _questions()
        if (not args.server or args.server.lower() in one.server.lower())
        and (not args.tools or one.tool in args.tools)
    ]
    if not waiting:
        print("No tool is waiting for your approval.")
        return 0
    asks = somebody_there()
    allowed = 0
    for one in waiting:
        print(changes.plain(f"{one.server}: {one.tool} {', and '.join(one.what)}"))
        for line in changes.text_diff(one.old, one.new):
            print(f"  {line}")
        if asks:
            try:
                answer = input("Let your agent use it as it is now? [y/N] ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if answer.strip().lower() in ("y", "yes"):
                for path in one.files:
                    _approve(path, one.tool, one.new)
                allowed += 1
        print()
    left = len(waiting) - allowed
    if not asks:
        print("Nothing was approved: a person has to answer, so run this in a terminal.")
    elif allowed:
        print(
            f"Approved: {allowed}. Your agent can call it now. It may have to be restarted to see "
            "the new text."
        )
    if left:
        print(f"Still waiting: {left}.")
    return 1 if left else 0
