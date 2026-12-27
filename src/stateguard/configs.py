"""Reading and rewriting the config files that name MCP servers, for ``stateguard install``.

People keep comments in these files, and other settings beside the servers, so one entry is
changed at a time and the rest of the text stays as it is: JSON with comments and trailing commas
(VS Code, Cursor), and TOML (Codex). Plain JSON is written out whole, in its own indentation.

Every rewrite is read back before it is written. If the result is not exactly the old data with the
new entries, nothing is written and the file is reported as one to edit by hand.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
import time
import tomllib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from json.decoder import scanstring  # type: ignore[attr-defined]
from pathlib import Path
from typing import Any

__all__ = ["ConfigError", "Where", "load", "save", "servers_at"]

#: Where in a file a table of servers is: its keys from the top.
Where = tuple[str, ...]


class ConfigError(Exception):
    """A config file that cannot be read, or rewritten without losing something."""


# -- reading -----------------------------------------------------------------------------------


def load(path: Path) -> dict[str, Any]:
    """The file's data. JSON may have comments and trailing commas."""
    try:
        return _parse(path, _read(path).text)
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"cannot be read ({exc})") from exc


@dataclass
class _File:
    """A file's text with plain line ends, and what has to come back when it is written."""

    text: str
    newline: str
    encoding: str


def _read(path: Path) -> _File:
    raw = path.read_bytes()
    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    text = raw.decode(encoding)
    newline = "\r\n" if "\r\n" in text else "\n"
    return _File(text.replace("\r\n", "\n"), newline, encoding)


def _parse(path: Path, text: str) -> dict[str, Any]:
    if path.suffix == ".toml":
        try:
            return tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"not valid TOML ({exc})") from exc
    try:
        data = json.loads(text)
    except ValueError:
        data = _tree(text).value
    if not isinstance(data, dict):
        raise ConfigError("not a JSON object")
    return data


def servers_at(data: Mapping[str, Any], where: Where) -> dict[str, Any]:
    """The table of servers at *where*; empty when there is none."""
    table: Any = data
    for key in where:
        table = table.get(key, {}) if isinstance(table, Mapping) else None
    if not isinstance(table, dict):
        raise ConfigError(f"no table of servers under {'.'.join(where)!r}")
    return table


# -- writing -----------------------------------------------------------------------------------


def save(path: Path, entries: list[tuple[Where, str, dict[str, Any]]]) -> None:
    """Put each new entry (where its table is, the server's name, the entry) into *path*."""
    path = path.resolve()  # a symlinked config stays a symlink
    with _held(path):
        try:
            file = _read(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"{path} cannot be read ({exc})") from exc
        wanted = _parse(path, file.text)
        for where, name, spec in entries:
            servers_at(wanted, where)[name] = spec
        file.text = _rewritten(path, file.text, entries, wanted)
        _replace(path, file)


def _rewritten(
    path: Path,
    before: str,
    entries: list[tuple[Where, str, dict[str, Any]]],
    wanted: dict[str, Any],
) -> str:
    if path.suffix != ".toml":
        with contextlib.suppress(ValueError):
            json.loads(before)
            found = re.search(r"\n([ \t]+)\S", before)
            text = json.dumps(wanted, indent=found[1] if found else 2, ensure_ascii=False)
            return text + ("\n" if before.endswith("\n") else "")
    after = before
    for where, name, spec in entries:
        change = _toml_entry if path.suffix == ".toml" else _json_entry
        after = change(after, (*where, name), spec)
    try:
        same = _parse(path, after) == wanted
    except ConfigError:
        same = False
    if not same:
        raise ConfigError(f"{path} is written in a way StateGuard cannot change safely")
    return after


def _replace(path: Path, file: _File) -> None:
    """Replace *path*, whole or not at all, with its own mode."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(handle, "w", encoding=file.encoding, newline=file.newline) as out:
            out.write(file.text)
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


@contextlib.contextmanager
def _held(path: Path) -> Iterator[None]:
    """
    ``~/.claude.json`` is Claude Code's own and written while it runs. It takes a lock for that, a
    folder beside the file; so does this. A lock nobody has released in 10 seconds is left over.
    """
    lock = path.with_name(path.name + ".lock")
    if path.name != ".claude.json":
        yield
        return
    until = time.monotonic() + 10
    while True:
        try:
            lock.mkdir()
            break
        except FileExistsError:
            if time.monotonic() > until:
                raise ConfigError(f"{path} is in use; close Claude Code and try again") from None
            time.sleep(0.05)
        except OSError as exc:
            raise ConfigError(f"{path} cannot be written ({exc})") from exc
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.rmdir()


# -- JSON with comments ------------------------------------------------------------------------


@dataclass
class _Node:
    """A JSON value and where it is in the text."""

    value: Any
    start: int
    end: int
    members: dict[str, _Node] = field(default_factory=dict)


_SPACE = re.compile(r"(?:\s+|//[^\n]*|/\*.*?\*/)*", re.DOTALL)
_ATOM = re.compile(r"-?\d[\d.eE+-]*|true|false|null")


def _tree(text: str) -> _Node:
    try:
        node = _node(text, _skip(text, 0))
        if _skip(text, node.end) != len(text):
            raise ValueError("text after the end")
    except (ValueError, IndexError, RecursionError) as exc:
        raise ConfigError(f"not valid JSON, even with comments allowed ({exc})") from exc
    return node


def _skip(text: str, at: int) -> int:
    found = _SPACE.match(text, at)
    return at if found is None else found.end()


def _node(text: str, at: int) -> _Node:
    if text[at] == '"':
        value, end = scanstring(text, at + 1)
        return _Node(value, at, end)
    if text[at] in "{[":
        return _group(text, at)
    atom = _ATOM.match(text, at)
    if atom is None:
        raise ValueError(f"unexpected {text[at]!r} at {at}")
    return _Node(json.loads(atom[0]), at, atom.end())


def _group(text: str, start: int) -> _Node:
    """An object or an array, with the comma after its last item allowed."""
    is_object = text[start] == "{"
    close = "}" if is_object else "]"
    members: dict[str, _Node] = {}
    items: list[Any] = []
    at = _skip(text, start + 1)
    while text[at] != close:
        if is_object:
            key, at = scanstring(text, at + 1) if text[at] == '"' else (None, at)
            at = _skip(text, at)
            if key is None or text[at] != ":":
                raise ValueError(f"expected a name and a colon at {at}")
            node = _node(text, _skip(text, at + 1))
            members[key] = node
        else:
            node = _node(text, at)
            items.append(node.value)
        at = _skip(text, node.end)
        if text[at] == ",":
            at = _skip(text, at + 1)
        elif text[at] != close:
            raise ValueError(f"expected a comma at {at}")
    value = {key: node.value for key, node in members.items()} if is_object else items
    return _Node(value, start, at + 1, members)


def _json_entry(text: str, where: Where, spec: dict[str, Any]) -> str:
    """*text* with the object at *where* made equal to *spec*."""
    node = _tree(text)
    for key in where:
        if key not in node.members:
            raise ConfigError(f"no {'.'.join(where)!r} in it")
        node = node.members[key]
    if not set(node.members) <= set(spec):  # something goes: write the entry anew
        return text[: node.start] + _json(text, node, spec) + text[node.end :]
    changes = [
        (old.start, old.end, _json(text, old, spec[key]))
        for key, old in node.members.items()
        if old.value != spec[key]
    ]
    if added := [key for key in spec if key not in node.members]:
        last = node.members.get("command") or list(node.members.values())[-1]
        line = _indent(text, last.start)
        gap = f",\n{line}" if "\n" in text[node.start : last.start] else ", "
        new = "".join(f"{gap}{json.dumps(key)}: {_json(text, last, spec[key])}" for key in added)
        changes.append((last.end, last.end, new))
    for start, end, new in sorted(changes, reverse=True):
        text = text[:start] + new + text[end:]
    return text


def _indent(text: str, at: int) -> str:
    line = text[text.rfind("\n", 0, at) + 1 : at]
    return line[: len(line) - len(line.lstrip())]


def _json(text: str, old: _Node, value: Any) -> str:
    """*value* as JSON, over several lines if what it replaces was."""
    if "\n" not in text[old.start : old.end]:
        return json.dumps(value, ensure_ascii=False)
    found = re.search(r"\n([ \t]+)\S", text)
    lines = json.dumps(value, indent=found[1] if found else 2, ensure_ascii=False).split("\n")
    return ("\n" + _indent(text, old.start)).join(lines)


# -- TOML --------------------------------------------------------------------------------------


@dataclass
class _Table:
    """One ``[table]`` of a TOML text: where its body starts, and its own keys."""

    path: tuple[str, ...]
    body: int
    #: key -> (start of its line, start of its value, end of its value, end of its line)
    keys: dict[tuple[str, ...], tuple[int, int, int, int]] = field(default_factory=dict)


_TOML_STRING = re.compile(
    r'"""(?:\\.|[^\\])*?"{3,5}'
    r"|'''.*?'{3,5}"
    r'|"(?:\\.|[^"\\\n])*"'
    r"|'[^'\n]*'",
    re.DOTALL,
)


def _toml_end(text: str, at: int, stop: str) -> int:
    """Where the key, header or value that starts at *at* ends: at *stop*, outside any quotes."""
    depth = 0
    while at < len(text):
        quoted = _TOML_STRING.match(text, at)
        if quoted is not None:
            at = quoted.end()
            continue
        here = text[at]
        if depth == 0 and here in stop:
            return at
        if here == "#":
            at = text.find("\n", at)
            if at < 0:
                break
            continue
        depth += (here in "[{") - (here in "]}")
        at += 1
    return len(text)


def _path_of(text: str) -> tuple[str, ...]:
    """The parts of a dotted TOML key."""
    data: Any = tomllib.loads(f"{text} = 0")
    parts: list[str] = []
    while isinstance(data, dict):
        [(key, data)] = data.items()
        parts.append(key)
    return tuple(parts)


def _tables(text: str) -> list[_Table]:
    tables = [_Table((), 0)]
    at = 0
    while at < len(text):
        start = at
        at += len(text[at:]) - len(text[at:].lstrip(" \t\r\n"))
        start = text.rfind("\n", 0, at) + 1
        if at >= len(text):
            break
        if text[at] == "#":
            at = text.find("\n", at) + 1 or len(text)
        elif text[at] == "[":
            double = text.startswith("[[", at)
            end = _toml_end(text, at + 1 + double, "]")
            path = _path_of(text[at + 1 + double : end])
            at = text.find("\n", end) + 1 or len(text)
            tables.append(_Table(("[]", *path) if double else path, at))
        else:
            equals = _toml_end(text, at, "=")
            value = equals + 1 + len(text[equals + 1 :]) - len(text[equals + 1 :].lstrip(" \t"))
            end = _toml_end(text, value, "#\r\n")
            while text[end - 1] in " \t":
                end -= 1
            line_end = text.find("\n", end) + 1 or len(text)
            tables[-1].keys[_path_of(text[at:equals])] = (start, value, end, line_end)
            at = line_end
    return tables


def _toml(value: Any, old: str = "") -> str:
    """A string, or a list or table of strings, as TOML (a JSON string is a TOML basic string)."""
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        items = [json.dumps(item, ensure_ascii=False) for item in value]
        if "\n" in old:
            return "[\n" + "".join(f"  {item},\n" for item in items) + "]"
        return f"[{', '.join(items)}]"
    if isinstance(value, dict) and all(isinstance(item, str) for item in value.values()):
        pairs = [f"{json.dumps(k)} = {json.dumps(v, ensure_ascii=False)}" for k, v in value.items()]
        return f"{{ {', '.join(pairs)} }}"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    raise ConfigError("one of its settings is of a kind StateGuard does not write in TOML")


def _toml_entry(text: str, where: Where, spec: dict[str, Any]) -> str:
    """*text* with the table at *where* made equal to *spec* (its own strings and lists only)."""
    table = next((t for t in _tables(text) if t.path == where), None)
    if table is None:
        raise ConfigError(f"no [{'.'.join(where)}] table in it")
    data = servers_at(tomllib.loads(text), where)
    changes: list[tuple[int, int, str]] = []
    for (key, *deeper), (start, value, end, line_end) in table.keys.items():
        if deeper:
            continue
        if key not in spec:
            changes.append((start, line_end, ""))
        elif spec[key] != data[key]:
            changes.append((value, end, _toml(spec[key], text[value:end])))
    if added := [key for key in spec if key not in data]:
        after = table.keys.get(("command",))
        at = after[3] if after is not None else table.body
        gap = "" if text[:at].endswith("\n") else "\n"
        changes.append((at, at, gap + "".join(f"{key} = {_toml(spec[key])}\n" for key in added)))
    for start, end, new in sorted(changes, reverse=True):
        text = text[:start] + new + text[end:]
    return text
