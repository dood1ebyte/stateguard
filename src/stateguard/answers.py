"""
An answer that is not what the tool promised: ``--fix-answers``.

A tool can declare the form of its answers (``outputSchema``). Clients built on the official MCP
SDKs hold each answer against it, and throw away one that does not fit: the agent reads "an error
occurred", although the tool did its work. An agent that then tries again does it twice.

:func:`fitted` makes such an answer one that the client takes. It only changes its form:

* no structured answer, but a text that is the JSON of one: that is used;
* the right value in the wrong type: ``"25.00"`` for a number, ``7`` for a text, ``"true"``, or a
  list or an object that was written as a text;
* null for an optional field that may not be null: the field is left out;
* a field that the tool does not allow is left out of the structured answer;
* ``content`` that is missing, or a text, or one block instead of a list.

Nothing is made up, and the whole answer stays readable: whatever the structured answer no longer
says as the server did is there as text. A required field that is missing, or a value that is not
one of those allowed, cannot be mended that way. Then the agent gets the answer as text, marked as
an error, because that is the only form in which those clients let it through, with a first line
that says that the tool did run and that this is its answer.

Only what surely breaks the schema counts (:func:`_faults`): a keyword that is not read here breaks
nothing. So a good answer is never touched, and the worst case is the answer as it came.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator, Mapping
from typing import Any, NamedTuple

__all__ = ["Fitted", "fitted"]

_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_LIMIT = 1_000_000  # characters of a text that is read as JSON
_DEPTH = 40
_GONE = object()


class Fitted(NamedTuple):
    """An answer that the client can take, and what was wrong with the server's."""

    result: dict[str, Any]
    #: "form": the same answer in the promised form. "as_error": passed on as text, marked as an
    #: error. "error": it was an error, whose structured part is now text.
    how: str
    #: Where it broke the promise; never a value.
    at: tuple[str, ...]


def fitted(tool: str, schema: Any, result: Any) -> Fitted | None:
    """
    *result*, what *tool* answered, in a form that its output *schema* allows; None when there is
    nothing to do. Neither is modified.
    """
    if not isinstance(result, Mapping):
        return None
    if result.get("resultType", "complete") != "complete" or "task" in result:
        return None  # a question to the user, or something to wait for
    at: tuple[str, ...] = ()
    out = dict(result)
    content = _listed(result)
    if content is not None:
        out["content"], at = content, ("content",)
    form = Fitted(out, "form", at) if at else None
    if not isinstance(schema, Mapping) or schema.get("type") != "object":
        return form
    try:
        return _held_against(_Root(schema), tool, out, at) or form
    except (_TooMuchError, RecursionError):
        return form


class _TooMuchError(Exception):
    """A schema that would take too long to hold an answer against."""


class _Root(dict[str, Any]):
    """The whole schema, and how many more steps may go into reading it."""

    left = 300_000


def _held_against(
    schema: _Root, tool: str, out: dict[str, Any], at: tuple[str, ...]
) -> Fitted | None:
    given = out.get("structuredContent")
    if out.get("isError") is True:
        faults = () if given is None else tuple(_faults(schema, given, schema))
        # Some clients hold an error against the schema too, and hide it.
        return Fitted(_in_words(out), "error", (*at, *_places(faults))) if faults else None
    if given is None:
        mended = _from_text(schema, out["content"])
        if mended is not _GONE:
            return Fitted({**out, "structuredContent": mended}, "form", (*at, "<root>"))
        return Fitted(_as_error(tool, out, []), "as_error", (*at, "<root>"))
    faults = tuple(_faults(schema, given, schema))
    if not faults:
        return None
    places = (*at, *_places(faults))
    mended = _mend(schema, given, schema)
    if mended is _GONE or next(_faults(schema, mended, schema), None) is not None:
        return Fitted(_as_error(tool, out, _places(faults)), "as_error", places)
    return Fitted({**_in_words(out), "structuredContent": mended}, "form", places)


def _listed(result: Mapping[str, Any]) -> list[Any] | None:
    """``content`` as the list it has to be, or None if it is one."""
    content = result.get("content", _GONE)
    if isinstance(content, list):
        return None
    if isinstance(content, str):
        return [_text(content)]
    if isinstance(content, Mapping) and isinstance(content.get("type"), str):
        return [dict(content)]
    if content is not _GONE and content is not None:
        return [_text(_json(content))]
    if result.get("structuredContent") is not None:
        return [_text(_json(result["structuredContent"]))]
    left = {key: value for key, value in result.items() if key not in _ENVELOPE}
    return [_text(_json(left))] if left else []


_ENVELOPE = ("_meta", "content", "isError", "resultType", "structuredContent")


def _text(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _read(text: Any) -> Any:
    """The object or list that *text* is the JSON of."""
    if not isinstance(text, str) or len(text) > _LIMIT or text.strip()[:1] not in ("{", "["):
        return _GONE
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return _GONE


def _texts(content: list[Any]) -> list[str]:
    blocks = [block for block in content if isinstance(block, Mapping)]
    return [str(block.get("text")) for block in blocks if block.get("type") == "text"]


def _from_text(schema: _Root, content: list[Any]) -> Any:
    """The structured answer that is there as a text, if exactly one text is one."""
    found = []
    for text in _texts(content):
        value = _read(text)
        if isinstance(value, dict):
            value = _mend(schema, value, schema)
            if value is not _GONE and next(_faults(schema, value, schema), None) is None:
                found.append(value)
    return found[0] if len(found) == 1 else _GONE


def _in_words(result: dict[str, Any]) -> dict[str, Any]:
    """*result* without its structured answer, which is among its texts."""
    given = result["structuredContent"]
    out = {key: value for key, value in result.items() if key != "structuredContent"}
    if not any(_read(text) == given for text in _texts(result["content"])):
        out["content"] = [*result["content"], _text(_json(given))]
    return out


def _as_error(tool: str, result: dict[str, Any], places: list[str]) -> dict[str, Any]:
    if places:
        what = f"it does not have the form that the tool promises ({', '.join(places[:5])})"
        result = _in_words(result)
    else:
        what = "the tool promises a structured answer and gave only this one"
        result = {key: value for key, value in result.items() if key != "structuredContent"}
    note = (
        f"StateGuard: {tool} did run, and what follows is its answer. It is marked as an error "
        f"only because {what}. Do not call it again for that reason."
    )
    return {**result, "content": [_text(note), *result["content"]], "isError": True}


def _places(faults: Any) -> list[str]:
    return list(dict.fromkeys(faults))


def _allowed(schema: Any, root: _Root, depth: int = 0) -> list[Mapping[str, Any]] | None:
    """The schemas of which a value has to fit one, or None if that is not read here."""
    root.left -= 1
    if root.left < 0:
        raise _TooMuchError
    if depth > _DEPTH:
        return None  # a choice that leads back to itself
    for _ in range(_DEPTH):
        if not isinstance(schema, Mapping):
            return None
        ref = schema.get("$ref")
        if ref is None:
            break
        schema = _pointed(ref, root)
    else:
        return None
    for choice in ("anyOf", "oneOf"):
        if choice in schema:
            if any(key in schema for key in ("type", "properties", "enum", "const", "allOf")):
                return None
            found = []
            for one in schema[choice] if isinstance(schema[choice], list) else ():
                inner = _allowed(one, root, depth + 1)
                if inner is None:
                    return None
                found += inner
            return found or None
    return [schema]


def _pointed(ref: Any, root: _Root) -> Any:
    if ref == "#":
        return root
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    at: Any = root
    for part in ref[2:].split("/"):
        at = at.get(part.replace("~1", "/").replace("~0", "~")) if isinstance(at, Mapping) else None
    return at


def _types(schema: Mapping[str, Any]) -> tuple[str, ...]:
    """The types it allows; none if it does not say."""
    said = schema.get("type")
    found = (said,) if isinstance(said, str) else tuple(said) if isinstance(said, list) else ()
    return (*found, "null") if found and schema.get("nullable") is True else found


def _is(value: Any, kind: str) -> bool:
    if kind == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if kind == "integer":
        whole = isinstance(value, int) or (isinstance(value, float) and value.is_integer())
        return whole and not isinstance(value, bool)
    known = {"string": str, "boolean": bool, "null": type(None), "object": dict, "array": list}
    return kind not in known or isinstance(value, known[kind])


def _same(one: Any, other: Any) -> bool:
    return bool(one == other) and isinstance(one, bool) == isinstance(other, bool)


def _faults(schema: Any, value: Any, root: _Root, at: str = "") -> Iterator[str]:
    """Where *value* surely breaks *schema*."""
    choices = _allowed(schema, root) if at.count(".") < _DEPTH else None
    if choices is None:
        return
    if len(choices) > 1:
        every = [list(_faults(one, value, root, at)) for one in choices]
        if all(every):
            yield from min(every, key=len)
        return
    rules, here = choices[0], at or "<root>"
    types = _types(rules)
    if types and not any(_is(value, kind) for kind in types):
        yield here
        return
    allowed = rules.get("enum")
    if isinstance(allowed, list) and not any(_same(value, one) for one in allowed):
        yield here
    if "const" in rules and not _same(value, rules["const"]):
        yield here
    if isinstance(value, dict):
        fields = _fields(rules)
        for name in rules["required"] if isinstance(rules.get("required"), list) else ():
            if name not in value:
                yield f"{at}.{name}" if at else str(name)
        for name, item in value.items():
            path = f"{at}.{name}" if at else str(name)
            if name in fields:
                yield from _faults(fields[name], item, root, path)
            elif _closed(rules):
                yield path
    elif isinstance(value, list) and isinstance(rules.get("items"), Mapping):
        for number, item in enumerate(value if "prefixItems" not in rules else ()):
            yield from _faults(rules["items"], item, root, f"{at}[{number}]")


def _fields(rules: Mapping[str, Any]) -> Mapping[str, Any]:
    fields = rules.get("properties")
    return fields if isinstance(fields, Mapping) else {}


def _closed(rules: Mapping[str, Any]) -> bool:
    """Whether it allows only the fields it names."""
    return rules.get("additionalProperties") is False and not rules.get("patternProperties")


def _mend(schema: Any, value: Any, root: _Root, depth: int = 0) -> Any:
    """*value* in the form that *schema* wants, as far as that changes nothing it says."""
    choices = _allowed(schema, root) if depth < _DEPTH else None
    if choices is None or next(_faults(schema, value, root), None) is None:
        return value
    for rules in choices:
        mended = _mend_one(rules, value, root, depth)
        if mended is not _GONE and next(_faults(rules, mended, root), None) is None:
            return mended
    return _GONE


def _mend_one(rules: Mapping[str, Any], value: Any, root: _Root, depth: int) -> Any:
    types = _types(rules)
    if types and not any(_is(value, kind) for kind in types):
        value = next((v for kind in types if (v := _turned(value, kind)) is not _GONE), _GONE)
    if isinstance(value, dict):
        fields, out = _fields(rules), {}
        required = rules.get("required")
        needed = required if isinstance(required, list) else []
        for name, item in value.items():
            if name not in fields:
                if not _closed(rules):
                    out[name] = item
                continue
            mended = _mend(fields[name], item, root, depth + 1)
            if mended is _GONE:
                if item is not None or name in needed:
                    return _GONE
                continue  # null, in a field that need not be there
            out[name] = mended
        return out
    if isinstance(value, list) and isinstance(rules.get("items"), Mapping):
        items = [_mend(rules["items"], item, root, depth + 1) for item in value]
        return _GONE if any(item is _GONE for item in items) else items
    return value


def _turned(value: Any, kind: str) -> Any:
    """The same value as the type *kind*."""
    if isinstance(value, str):
        text = value.strip()
        if kind in ("number", "integer") and _NUMBER.fullmatch(text):
            number = json.loads(text)
            if isinstance(number, float) and number.is_integer() and kind == "integer":
                number = int(number)
            return number if _is(number, kind) and math.isfinite(number) else _GONE
        if kind == "boolean" and text.lower() in ("true", "false"):
            return text.lower() == "true"
        if kind in ("object", "array"):
            inner = _read(text)
            return inner if _is(inner, kind) else _GONE
    elif kind == "string" and isinstance(value, int | float | bool):
        return _json(value)
    return _GONE
