"""
What a request carries over HTTP since MCP revision 2026-07-28, which has no sessions.

Every request names its protocol version in ``params._meta`` and stands alone. Over HTTP some of
the body is repeated in headers, and a server refuses a request whose headers are missing or
differ: ``Mcp-Method``, ``Mcp-Name``, and one ``Mcp-Param-...`` for each argument that the tool's
schema marks with ``x-mcp-header``. Standard library only.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Iterator, Mapping
from typing import Any

__all__ = [
    "DISCOVER",
    "FIRST",
    "HEADER_MISMATCH",
    "LISTEN",
    "UNSUPPORTED_VERSION",
    "headers",
    "marked_arguments",
    "offered",
    "protocol_meta",
    "server_info",
    "version_of",
]

#: The first revision without sessions; versions are dates, so later ones compare greater.
FIRST = "2026-07-28"
_PREFIX = "io.modelcontextprotocol/"
_VERSION = _PREFIX + "protocolVersion"

DISCOVER = "server/discover"
LISTEN = "subscriptions/listen"
HEADER_MISMATCH = -32020
UNSUPPORTED_VERSION = -32022

_NAMED_BY = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}
_MARK = "x-mcp-header"
_TOKEN = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_PLAIN = re.compile(r"[\x20-\x7E]*")
_ENCODED = re.compile(r"=\?base64\?.*\?=")

#: For one tool: where an argument stands (its path of names), and the header that repeats it.
Marked = Mapping[tuple[str, ...], str]


def _meta(message: Mapping[str, Any]) -> Mapping[str, Any]:
    params = message.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    return meta if isinstance(meta, dict) else {}


def version_of(message: Mapping[str, Any]) -> str | None:
    """The version a request names, if it is one without sessions."""
    version = _meta(message).get(_VERSION)
    return version if isinstance(version, str) and version >= FIRST else None


def protocol_meta(message: Mapping[str, Any]) -> dict[str, Any]:
    """The part of ``_meta`` that says who asks and in which version, for a request of our own."""
    return {key: value for key, value in _meta(message).items() if key.startswith(_PREFIX)}


def server_info(result: Mapping[str, Any]) -> dict[str, Any]:
    """Name and version of the server: in ``initialize``'s result, or in ``_meta`` of any."""
    meta = result.get("_meta")
    own = meta.get(f"{_PREFIX}serverInfo") if isinstance(meta, dict) else None
    info = result.get("serverInfo", own)
    return info if isinstance(info, dict) else {}


def server_name(answer: Mapping[str, Any]) -> str | None:
    """What the server calls itself in that answer, if it does."""
    name = server_info(answer).get("name")
    return name.strip()[:80] if isinstance(name, str) and name.strip() else None


def offered(answer: Mapping[str, Any]) -> bool:
    """Whether the answer to ``server/discover`` offers a version without sessions."""
    result, error = answer.get("result"), answer.get("error")
    versions: Any = None
    if isinstance(result, dict):
        versions = result.get("supportedVersions")
    elif isinstance(error, dict) and error.get("code") == UNSUPPORTED_VERSION:
        data = error.get("data")
        versions = data.get("supported") if isinstance(data, dict) else None
    if not isinstance(versions, list):
        return False
    return any(isinstance(version, str) and version >= FIRST for version in versions)


def headers(message: Mapping[str, Any], version: str, marked: Marked) -> dict[str, str]:
    method = str(message.get("method"))
    out = {"MCP-Protocol-Version": version, "Mcp-Method": _safe(method)}
    params = message.get("params")
    if not isinstance(params, dict):
        return out
    name = params.get(_NAMED_BY.get(method, ""))
    if isinstance(name, str):
        out["Mcp-Name"] = _safe(name)
    for path, header in marked.items():
        value: Any = params.get("arguments")
        for step in path:
            value = value.get(step) if isinstance(value, dict) else None
        if isinstance(value, bool):
            value = "true" if value else "false"
        if isinstance(value, str | int | float):
            out[f"Mcp-Param-{header}"] = _safe(str(value))
    return out


def _safe(value: str) -> str:
    """As it is if a header can hold it, else in base64 in the form the specification gives."""
    if _PLAIN.fullmatch(value) and value == value.strip() and not _ENCODED.fullmatch(value):
        return value
    return f"=?base64?{base64.b64encode(value.encode('utf-8', 'replace')).decode()}?="


def marked_arguments(schema: Any) -> dict[tuple[str, ...], str]:
    """
    The arguments a tool's ``inputSchema`` wants repeated in headers.

    ``ValueError`` when a mark breaks the specification's rules: a client that speaks HTTP must
    then leave the tool out of what it lists.
    """
    out: dict[tuple[str, ...], str] = {}
    for path, part in _parts(schema):
        if _MARK not in part:
            continue
        header, where = part[_MARK], ".".join(path or ())
        if not path:
            raise ValueError(f"{_MARK} stands where no argument can be read")
        if not isinstance(header, str) or not _TOKEN.fullmatch(header):
            raise ValueError(f"{where}: {_MARK} is not a header name")
        if part.get("type") not in ("string", "integer", "boolean"):
            raise ValueError(f"{where}: {_MARK} is only for a string, an integer or a boolean")
        if header.lower() in {other.lower() for other in out.values()}:
            raise ValueError(f"{where}: {_MARK} {header} is used twice")
        out[path] = header
    return out


def _parts(schema: Any) -> Iterator[tuple[tuple[str, ...] | None, dict[str, Any]]]:
    """
    (path, schema) for each schema within *schema*; the path is None where the value is not simply
    an argument by name (inside a list, or one of several alternatives).
    """
    waiting: list[tuple[tuple[str, ...] | None, Any]] = [((), schema)]
    while waiting:
        path, part = waiting.pop()
        if not isinstance(part, dict):
            continue
        yield path, part
        for word, value in part.items():
            if word == "properties" and isinstance(value, dict):
                inner = [((*path, n) if path is not None else None, v) for n, v in value.items()]
                waiting += reversed(inner)
            elif word in _HOLDS_NAMED and isinstance(value, dict):
                waiting += [(None, one) for one in value.values()]
            elif word in _HOLDS_SCHEMAS:
                waiting += [(None, one) for one in (value if isinstance(value, list) else [value])]


# The words of JSON Schema that hold further schemas. Others (default, enum, examples) hold data.
_HOLDS_NAMED = frozenset({"patternProperties", "dependentSchemas", "$defs", "definitions"})
_HOLDS_SCHEMAS = frozenset(
    {"items", "prefixItems", "contains", "unevaluatedItems", "additionalProperties", "not", "if"}
    | {"propertyNames", "unevaluatedProperties", "then", "else", "contentSchema"}
    | {"allOf", "anyOf", "oneOf"}
)
