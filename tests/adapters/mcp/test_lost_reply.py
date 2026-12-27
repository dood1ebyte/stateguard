"""``lost_reply``: the texts real HTTP clients give, collected from each against a local server."""

from __future__ import annotations

import json
from typing import Any

import pytest

from stateguard.adapters.mcp.lost_reply import lost_reply

U = "http://127.0.0.1:8080/x"

#: The request was sent. The server then closed, reset, broke off, never answered, or said 50x.
LOST = [
    "socket hang up",  # axios, got
    "stream has been aborted",
    "timeout of 1000ms exceeded",
    "Request failed with status code 500",
    "Request failed with status code 502",
    "Request failed with status code 504",
    "Timeout awaiting 'request' for 1000ms",
    "fetch failed",  # Node's own fetch
    "The operation was aborted due to timeout",
    f"request to {U} failed, reason: socket hang up",  # node-fetch
    f"Invalid response body while trying to fetch {U}: aborted",
    "The operation was aborted.",
    "HTTP error 504: Gateway Timeout",
    "HTTP error! status: 502",
    "read ECONNRESET",
    # requests
    "('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))",
    "('Connection broken: IncompleteRead(6 bytes read, 494 more expected)', IncompleteRead(6 ...",
    "HTTPConnectionPool(host='127.0.0.1', port=8080): Read timed out. (read timeout=1)",
    f"504 Server Error: Gateway Timeout for url: {U}",
    "Server disconnected without sending a response.",  # httpx
    "peer closed connection without sending complete message body (received 6 bytes, expected 500)",
    "timed out",
    f"Server error '502 Bad Gateway' for url '{U}'\nFor more information check: https://...",
    "HTTP Error 504: Gateway Timeout",  # urllib
    "Server disconnected",  # aiohttp
    "Response payload is not completed: <ContentLengthError: 400, message='Not enough data ...",
    f"504, message='Gateway Timeout', url='{U}'",
    f'Post "{U}": EOF',  # Go
    "unexpected EOF",
    f'Post "{U}": context deadline exceeded (Client.Timeout exceeded while awaiting headers)',
    "unexpected status: 504 Gateway Timeout",
    "MCP error -32001: Request timed out",
    "Internal server error",
    "the connection was lost after the request was sent. The refund may or may not have been "
    "processed.",
    "server closed the connection unexpectedly",  # psycopg
    "Connection terminated unexpectedly",  # node-postgres
    "Lost connection to MySQL server during query",
]
#: The whole text of a failed call, and it gives no reason.
NO_REASON = [
    "Error executing tool create_refund",  # the official Python SDK 2, whatever the tool raised
    "Error executing tool pay: Error executing tool create_refund",  # and one inside another
    "An error occurred invoking 'create_refund'.",  # the C# SDK
    "Error calling tool 'create_refund'",  # FastMCP, mask_error_details
    "Internal server error",  # the Python SDK, for a low-level server
    "Connection closed",  # the same, when it is stopped while a call runs
    "MCP error -32603: Internal error",
    "Something went wrong. Please try again later.",
    "Failed to create refund: Unknown error",
    "Error: An unexpected error occurred while communicating with Xero.",
    "An unexpected error occurred (request id: req_8f2c91aa)",
    "Tool execution failed",
    "Error",
]
#: Short, and it says why.
A_REASON = [
    "Error executing tool create_refund: 1 validation error for create_refundArguments\namount\n"
    "  Field required [type=missing, input_value={}, input_type=dict]",
    "Error executing tool create_refund: Unknown order 17",
    "An error occurred invoking 'create_refund': The refund is more than the payment.",
    "Error processing refund because the amount is too high",
    "Request failed: insufficient permissions",
    "Unknown tool: create_refund",
    "Internal error code 17",
]
#: Nothing was sent, or the service said that it did not take the request, or it refused it.
NOT_LOST = [
    "connect ECONNREFUSED 127.0.0.1:1",
    "connect ETIMEDOUT 10.0.0.1:443",
    "getaddrinfo ENOTFOUND no-such-host.invalid",
    f"request to {U} failed, reason: connect ECONNREFUSED 127.0.0.1:1",
    "fetch failed: getaddrinfo ENOTFOUND no-such-host.invalid",
    "HTTPConnectionPool(host='127.0.0.1', port=1): Max retries exceeded with url: /x (Caused by "
    "NewConnectionError(\"HTTPConnection(host='127.0.0.1', port=1): Failed to establish a new "
    'connection: [Errno 111] Connection refused"))',
    "HTTPSConnectionPool(host='x', port=443): Max retries exceeded with url: / (Caused by "
    "ConnectTimeoutError(<...>, 'Connection to x timed out. (connect timeout=1)'))",
    "[Errno -2] Name or service not known",
    "Cannot connect to host 127.0.0.1:1 ssl:default [Connect call failed ('127.0.0.1', 1)]",
    f'Post "{U}": dial tcp 127.0.0.1:1: connect: connection refused',
    "Request failed with status code 400",
    "Request failed with status code 422",
    "Request failed with status code 429",
    "Request failed with status code 503",
    "HTTP error 503: Service Unavailable",
    "Invalid amount: 500 is more than the captured 100",
    "Card declined",
    "Order 504 not found",
]


def error(text: str) -> dict[str, Any]:
    return {"id": 1, "result": {"isError": True, "content": [{"type": "text", "text": text}]}}


def plain(text: str) -> dict[str, Any]:
    return {"id": 1, "result": {"content": [{"type": "text", "text": text}]}}


@pytest.mark.parametrize("text", LOST)
def test_a_reply_that_got_lost_is_recognised(text: str) -> None:
    assert lost_reply(error(text))
    assert lost_reply(error(f"Error: {text}"))
    assert lost_reply(plain(f"Error: {text}"))
    assert lost_reply(plain(json.dumps({"success": False, "error": text})))
    assert lost_reply({"id": 1, "error": {"code": -32603, "message": text}})


@pytest.mark.parametrize("text", NO_REASON)
def test_an_error_that_gives_no_reason_leaves_it_open(text: str) -> None:
    assert lost_reply(error(text))
    assert lost_reply({"id": 1, "error": {"code": -32603, "message": text}})
    assert lost_reply(plain(json.dumps({"success": False, "error": text})))


@pytest.mark.parametrize("text", A_REASON)
def test_an_error_that_gives_a_reason_does_not(text: str) -> None:
    assert not lost_reply(error(text))
    assert not lost_reply({"id": 1, "error": {"code": -32603, "message": text}})
    assert not lost_reply(plain(json.dumps({"success": False, "error": text})))


@pytest.mark.parametrize("text", NOT_LOST)
def test_a_refusal_or_a_call_that_never_left_is_not_one(text: str) -> None:
    assert not lost_reply(error(text))
    assert not lost_reply(plain(f"Error: {text}"))
    assert not lost_reply({"id": 1, "error": {"code": -32603, "message": text}})


@pytest.mark.parametrize(
    "said",
    [
        {"ok": False, "code": "PAYPAL_API_NO_RESPONSE", "message": "socket hang up"},
        {"ok": False, "status": 504, "code": "PAYPAL_API_HTTP_ERROR", "message": "Unknown error"},
        {"error": {"message": "timeout of 10000ms exceeded", "type": "paypal_error"}},
        {"status": "error", "message": "socket hang up"},
        {"error": "internal_error", "message": "An unexpected error occurred"},
        {"error": True, "message": "Something went wrong"},
        {"error": {"code": 500, "message": "Unknown error"}},
    ],
)
def test_servers_that_do_not_mark_their_errors(said: dict[str, Any]) -> None:
    assert lost_reply(plain(json.dumps(said)))


@pytest.mark.parametrize(
    "text",
    [
        "The page says: socket hang up means that the other side closed the connection.",
        json.dumps({"id": "r1", "status": "COMPLETED", "note": "customer saw a 504 Bad Gateway"}),
        json.dumps({"ok": True, "error": None, "text": "socket hang up"}),
        json.dumps([{"error": "socket hang up"}]),
        json.dumps({"ok": False, "status": 422, "message": "Unknown error"}),
        json.dumps({"error": {"code": "404", "message": "Request failed"}}),
        json.dumps({"error": "PAYMENT_DECLINED", "message": "Unknown error"}),
        json.dumps({"error": {"code": 17}}),
        "Something went wrong",
        "{not json: socket hang up",
        "Error: " + "x" * 3000 + " socket hang up",
        "",
    ],
)
def test_what_a_tool_returns_as_data_is_not_read(text: str) -> None:
    assert not lost_reply(plain(text))


@pytest.mark.parametrize(
    "message",
    [
        None,
        [],
        {"id": 1},
        {"id": 1, "result": None},
        {"id": 1, "result": {"content": "Error: socket hang up"}},
        {"id": 1, "result": {"content": [None, 3], "isError": True}},
        {"id": 1, "result": {"content": [{"type": "image", "data": "x"}], "isError": True}},
        {"id": 1, "error": {"code": 1}},
        {"id": 1, "error": "socket hang up"},
    ],
)
def test_answers_without_a_text_are_passed_over(message: Any) -> None:
    assert not lost_reply(message)
