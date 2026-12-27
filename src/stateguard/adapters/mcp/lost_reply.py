"""
Does this answer say that the *service's* reply got lost?

An MCP server that asks a payment provider to do something can lose the provider's reply, just as
the client can lose the server's. The server then answers, so the call looks finished, and the
answer is an error text. PayPal's gives ``{"ok":false,"code":"PAYPAL_API_NO_RESPONSE","message":
"socket hang up"}``, without ``isError``. The refund may have been made all the same. An agent told
to retry failed calls sends it again.

``lost_reply`` recognises such an answer:

1. It has to be a failure report: a JSON-RPC error, a result with ``isError: true``, or a result
   that is one short text which starts with "Error" or "Failed", or is a JSON object that says so
   (``ok`` or ``success`` false, a non-empty ``error``, ``status: "error"``). What a tool returns as
   data is not read: a page about "socket hang up" is not a lost reply.
2. Its text has to be one that an HTTP client gives when the request was sent and no usable reply
   came: a connection closed or reset, a reply cut short, a timeout while waiting, or a status 500,
   502, 504 or 524. The texts were collected from axios, fetch, node-fetch, got, requests, httpx,
   urllib, aiohttp and Go's net/http (tests/adapters/mcp/test_lost_reply.py).

A connection that was refused or a host that was not found is not one: nothing was sent. Nor are 503
and 429, with which a service says that it did not take the request. A text that fits both kinds
("fetch failed", "timed out") counts as lost, unless it also names one of those reasons, because
then nobody knows, and a held repeat costs less than a second refund.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from typing import Any

__all__ = ["lost_reply", "reports_failure"]

#: A result without ``isError`` that is longer than this is taken for data.
MAX_REPORT = 2000
#: Text beyond this is not scanned (bounded work per message).
MAX_SCANNED = 4096

_REPORTS = re.compile(r"[^\w{\[]{0,4}(?:\w+ )?(?:error|failed|failure)\b", re.IGNORECASE)

#: The request was sent, and no usable reply came.
_LOST = re.compile(
    r"""socket\ hang\ up
    | ECONNRESET | connection\ reset\ by\ peer | other\ side\ closed
    | EPIPE | broken\ pipe | ECONNABORTED | connection\ aborted
    | (?:stream|request|response)\ (?:has\ been\ |was\ )?aborted
    | (?<!connect\ )\b(?:ETIMEDOUT | ESOCKETTIMEDOUT)
    | timeout\ of\ \d+\ ?ms\ exceeded | Timeout\ awaiting\ '(?:request|response)'
    | operation\ was\ aborted\ due\ to\ timeout
    | Invalid\ response\ body\ while\ trying\ to\ fetch
    | Read\ timed\ out | read\ operation\ timed\ out | request\ (?:has\ )?timed\ out
    | \b(?:Read)?Timeout(?:Error|Exception)?\b(?=\W*$)
    | closed\ connection\ without | disconnected\ without\ sending | server\ disconnected
    | IncompleteRead | payload\ is\ not\ completed | premature\ close
    | read\ tcp\ .{0,80}i/o\ timeout | awaiting\ (?:response\ )?headers | unexpected\ EOF
    | "?:\ EOF\b
    | \bstatus(?:[ _-]?code)?["']?\s*[:=]?\s*["']?(?:500|502|504|524)\b
    | \bHTTP(?:/[\d.]+)?(?:\ error)?:?\ (?:500|502|504|524)\b
    | \b(?:500|502|504)[ ,:]+(?:message=)?["']?
      (?:Internal\ Server\ Error | Server\ Error | Bad\ Gateway | Gateway\ Time-?out)
    """,
    re.IGNORECASE | re.VERBOSE,
)
#: May mean that, or that the connection was never made.
_EITHER = re.compile(
    r"""fetch\ failed | (?:^|[:"']\ ?)timed\ out\b | context\ deadline\ exceeded
    | operation\ was\ aborted | error\ occurred\ with\ our\ connection""",
    re.IGNORECASE | re.VERBOSE,
)
#: The connection was never made, so nothing was sent.
_NOT_SENT = re.compile(
    r"""ECONNREFUSED | connection\ refused | ENOTFOUND | EAI_AGAIN | getaddrinfo | no\ such\ host
    | Name\ or\ service\ not\ known | nodename\ nor\ servname | failed\ to\ resolve
    | EHOSTUNREACH | ENETUNREACH | (?:host|network)\ is\ unreachable
    | connect\ ETIMEDOUT | connect\ timeout | failed\ to\ establish\ a\ new\ connection
    | cannot\ connect\ to\ host | dial\ tcp | certificate""",
    re.IGNORECASE | re.VERBOSE,
)


def lost_reply(message: Any) -> bool:
    """Whether the server's answer *message* leaves open if the service did what was asked."""
    for text in _reports(message):
        text = text[:MAX_SCANNED]
        if _LOST.search(text):
            return True
        if _EITHER.search(text) and not _NOT_SENT.search(text):
            return True
    return False


def reports_failure(message: Any) -> bool:
    """Whether the server's answer *message* says of itself that the call failed."""
    return any(True for _ in _reports(message))


def _reports(message: Any) -> Iterator[str]:
    """The texts of *message* that report a failure."""
    if not isinstance(message, Mapping):
        return
    error = message.get("error")
    if isinstance(error, Mapping):
        if isinstance(error.get("message"), str):
            yield error["message"]
        return
    result = message.get("result")
    content = result.get("content") if isinstance(result, Mapping) else None
    if not isinstance(result, Mapping) or not isinstance(content, list):
        return
    texts = [
        item["text"]
        for item in content
        if isinstance(item, Mapping) and isinstance(item.get("text"), str)
    ]
    if result.get("isError") is True:
        yield from texts
    elif len(texts) == len(content) == 1 and len(texts[0]) <= MAX_REPORT and _failed(texts[0]):
        yield texts[0]


def _failed(text: str) -> bool:
    """A text without ``isError`` that says of itself that the call failed."""
    if _REPORTS.match(text):
        return True
    if not text.lstrip().startswith("{"):
        return False
    try:
        said = json.loads(text)
    except ValueError:
        return False
    return (
        said.get("ok") is False
        or said.get("success") is False
        or bool(said.get("error"))
        or str(said.get("status")).lower() in ("error", "failed", "failure")
    )
