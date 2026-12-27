"""Servers reached by URL (stateguard.bridge), against an HTTP server that loses answers."""

from __future__ import annotations

import json
import os
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from stateguard import bridge
from stateguard.trial import _Session

STATE = "io.stateguard/executionState"
TOOLS = [
    {"name": "refund", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": False}},
    {"name": "look", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": True}},
]


class Shop(ThreadingHTTPServer):
    """An MCP server. ``faults`` holds what goes wrong with the next tool calls, in order."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.faults: list[str] = []
        self.ran: list[str] = []
        self.seen: list[dict[str, str]] = []
        self.got: list[str] = []
        self.sessions = 0
        self.live = ""
        self.late: dict[str, Any] = {}
        self.url = f"http://127.0.0.1:{self.server_address[1]}/mcp"


class Handler(BaseHTTPRequestHandler):
    server: Shop

    def log_message(self, *_: Any) -> None:
        pass

    def reply(self, status: int, body: bytes = b"", **headers: str) -> None:
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def events(self, *events: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in events:
            self.wfile.write(event.encode() + b"\n\n")
        self.wfile.flush()

    def do_DELETE(self) -> None:
        self.server.got.append("DELETE")
        self.reply(200)

    def do_GET(self) -> None:
        last = self.headers.get("Last-Event-ID")
        if last in self.server.late:
            self.events(f"id: 2\ndata: {json.dumps(self.server.late[last])}")
        else:
            self.reply(405)

    def do_POST(self) -> None:
        shop = self.server
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        shop.seen.append({k.lower(): v for k, v in self.headers.items()})
        method = message.get("method")
        shop.got.append(str(method))
        if self.path == "/moved":
            return self.reply(307, Location="/mcp")
        if self.path == "/away":
            return self.reply(307, Location="http://127.0.0.2:9/mcp")
        if self.path == "/login":
            return self.reply(401)
        if method == "initialize":
            shop.sessions += 1
            shop.live = f"s{shop.sessions}"
            result: dict[str, Any] = {
                "protocolVersion": message["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "shop", "version": "1"},
            }
            return self.answer(message, result, Mcp_Session_Id=shop.live)
        if self.headers.get("Mcp-Session-Id") != shop.live:
            return self.reply(404)
        if "id" not in message:
            return self.reply(202)
        if method == "tools/list":
            return self.answer(message, {"tools": TOOLS})
        fault = shop.faults.pop(0) if shop.faults else ""
        if fault == "busy":
            return self.reply(429)
        if fault == "forgotten":
            shop.live = ""
            return self.reply(404)
        shop.ran.append(message["params"]["name"])
        result = {"content": [{"type": "text", "text": f"done {len(shop.ran)}"}]}
        full = {"jsonrpc": "2.0", "id": message["id"], "result": result}
        if fault == "lost":
            self.connection.close()
        elif fault == "gateway":
            self.reply(502, b"<html>bad gateway</html>", Content_Type="text/html")
        elif fault == "cut stream":
            shop.late["1"] = full
            self.events("id: 1\ndata:")
        elif fault == "cut for good":
            self.events("id: 9\ndata:")
        elif fault == "stream":
            note = {"jsonrpc": "2.0", "method": "notifications/message", "params": {"data": "a\nb"}}
            pretty = "\n".join(f"data: {line}" for line in json.dumps(full, indent=1).splitlines())
            self.events(f"data: {json.dumps(note)}", ": keep-alive", pretty)
        else:
            self.answer(message, result)
        return None

    def answer(self, message: dict[str, Any], result: dict[str, Any], **headers: str) -> None:
        body = json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}).encode()
        self.reply(200, body, Content_Type="application/json", **headers)


@pytest.fixture
def shop() -> Iterator[Shop]:
    server = Shop()
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def connect() -> Iterator[Any]:
    open_sessions: list[_Session] = []

    def start(url: str, *options: str, relay: bool = True, **env: str) -> _Session:
        argv = (
            [sys.executable, "-m", "stateguard", "guard", *options, "--", url]
            if relay
            else bridge.command_for([url])
        )
        session = _Session(argv, {**os.environ, **env})
        open_sessions.append(session)
        return session

    yield start
    for session in open_sessions:
        session.close(timeout=20)


def hello(session: _Session) -> dict[str, Any]:
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
    answer = session.request("initialize", params, timeout=20)
    assert answer is not None
    session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    return answer


def call(session: _Session, tool: str = "refund", **arguments: Any) -> dict[str, Any]:
    params = {"name": tool, "arguments": arguments}
    answer = session.request("tools/call", params, timeout=20)
    assert answer is not None
    return answer


def text(answer: dict[str, Any]) -> str:
    return str(answer["result"]["content"][0]["text"])


def test_a_call_goes_through_with_the_headers_from_the_environment(
    shop: Shop, connect: Any
) -> None:
    session = connect(shop.url, STATEGUARD_HEADERS="X-Key: ${SHOP_KEY}\nX-Two: 2", SHOP_KEY="k1")
    hello(session)
    assert text(call(session)) == "done 1"
    assert all(seen["x-key"] == "k1" and seen["x-two"] == "2" for seen in shop.seen)
    assert "mcp-protocol-version" not in shop.seen[0]
    assert all(seen["mcp-protocol-version"] == "2025-06-18" for seen in shop.seen[1:])
    session.close(timeout=20)
    assert shop.got[-1] == "DELETE"


@pytest.mark.parametrize("fault", ["lost", "gateway", "cut for good"])
def test_a_write_whose_answer_was_lost_is_not_run_again(
    shop: Shop, connect: Any, fault: str
) -> None:
    session = connect(shop.url)
    hello(session)
    session.request("tools/list", {}, timeout=20)
    shop.faults = [fault]
    first = call(session, order="A1")
    assert first["error"]["data"][STATE] == "unknown"
    again = call(session, order="A1")
    assert again["result"]["isError"] is True and "Not sent" in text(again)
    assert shop.ran == ["refund"]
    assert text(call(session, order="A2")) == "done 2"


def test_a_read_whose_answer_was_lost_is_asked_again(shop: Shop, connect: Any) -> None:
    session = connect(shop.url)
    hello(session)
    session.request("tools/list", {}, timeout=20)
    shop.faults = ["lost"]
    assert text(call(session, "look")) == "done 2"


def test_a_call_turned_away_holds_nothing_back(shop: Shop, connect: Any) -> None:
    session = connect(shop.url, "--writes", "refund")
    hello(session)
    shop.faults = ["busy"]
    first = call(session, order="A1")
    assert first["error"]["data"][STATE] == "not_sent" and "429" in first["error"]["message"]
    assert text(call(session, order="A1")) == "done 1"


def test_a_session_the_server_forgot_is_opened_again(shop: Shop, connect: Any) -> None:
    session = connect(shop.url)
    hello(session)
    shop.faults = ["forgotten"]
    assert text(call(session)) == "done 1"
    assert shop.sessions == 2 and shop.ran == ["refund"]


def test_answers_that_come_as_a_stream(shop: Shop, connect: Any) -> None:
    session = connect(shop.url, relay=False)
    hello(session)
    shop.faults = ["stream", "cut stream"]
    assert text(call(session)) == "done 1"
    assert text(call(session)) == "done 2"  # read on from the last event


def test_redirects_are_followed_only_on_the_same_server(shop: Shop, connect: Any) -> None:
    base = shop.url.removesuffix("/mcp")
    session = connect(base + "/moved", relay=False)
    assert "result" in hello(session)
    away = hello(connect(base + "/away", relay=False))
    assert away["error"]["data"][STATE] == "not_sent"
    assert "another server" in away["error"]["message"]


def test_what_the_client_is_told_when_it_cannot_get_in(shop: Shop, connect: Any) -> None:
    base = shop.url.removesuffix("/mcp")
    refused = hello(connect(base + "/login"))
    assert "sign-in" in refused["error"]["message"]
    nobody = hello(connect("http://127.0.0.1:9/mcp"))
    assert nobody["error"]["data"][STATE] == "not_sent"
    assert "not reached" in nobody["error"]["message"]


def test_the_stateless_handshake_is_declined(shop: Shop, connect: Any) -> None:
    session = connect(shop.url, relay=False)
    answer = session.request("server/discover", {}, timeout=20)
    assert answer is not None and answer["error"]["code"] == -32601
    assert shop.got == []


@pytest.mark.parametrize(
    ("url", "here"),
    [
        ("http://localhost:3000/mcp", True),
        ("http://127.0.0.1/mcp", True),
        ("http://[::1]:80/mcp", True),
        ("https://localhost.example.com/mcp", False),
        ("https://example.com/mcp", False),
    ],
)
def test_is_loopback(url: str, here: bool) -> None:
    assert bridge.is_loopback(url) is here
