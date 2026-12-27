"""Servers of the old kind (HTTP+SSE, protocol 2024-11-05): all answers come on one stream."""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from stateguard.trial import _Session
from tests.test_bridge import STATE, TOOLS, Direct, call, hello, text


def until(true: Callable[[], bool]) -> None:
    end = time.monotonic() + 10
    while not true():
        assert time.monotonic() < end
        time.sleep(0.02)


class Shop(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        #: One queue of messages per open stream; None ends it.
        self.streams: dict[str, queue.Queue[dict[str, Any] | None]] = {}
        self.opened = 0
        self.faults: list[str] = []
        self.ran: list[str] = []
        self.got: list[str] = []
        self.tried = 0
        self.closed = False
        self.keys: set[str | None] = set()
        self.place = "/messages/?session={}"
        self.first = "endpoint"
        self.url = f"http://127.0.0.1:{self.server_address[1]}/sse"

    def cut(self) -> None:
        """End every stream, as a restart would: the sessions are gone with them."""
        streams, self.streams = self.streams, {}
        for stream in streams.values():
            stream.put(None)


class Handler(BaseHTTPRequestHandler):
    server: Shop

    def log_message(self, *_: Any) -> None:
        pass

    def reply(self, status: int, body: bytes = b"") -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def event(self, name: str, data: str) -> None:
        self.wfile.write(f": ping\n\nevent: {name}\ndata: {data}\n\n".encode())
        self.wfile.flush()

    def do_GET(self) -> None:
        shop = self.server
        shop.keys.add(self.headers.get("X-Key"))
        if shop.closed:
            return self.reply(401)
        if self.path != "/sse":
            return self.reply(404)
        shop.opened += 1
        name, mine = f"s{shop.opened}", queue.Queue[dict[str, Any] | None]()
        shop.streams[name] = mine
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.event(shop.first, shop.place.format(name))
        while (message := mine.get()) is not None:
            self.event("message", json.dumps({"jsonrpc": "2.0", **message}))
        self.close_connection = True
        return None

    def do_POST(self) -> None:
        shop = self.server
        shop.keys.add(self.headers.get("X-Key"))
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method = message.get("method")
        if self.path in ("/sse", "/other"):
            shop.tried += 1
            return self.reply(405)
        shop.got.append(str(method))
        stream = shop.streams.get(parse_qs(urlsplit(self.path).query)["session"][0])
        if stream is None:
            return self.reply(404, b"Could not find session")
        fault = shop.faults.pop(0) if shop.faults and method == "tools/call" else ""
        if fault == "busy":
            return self.reply(429)
        self.reply(202, b"Accepted")
        if "id" not in message or method is None:
            return None
        result: dict[str, Any] = {"tools": TOOLS}
        if method == "initialize":
            version = message["params"]["protocolVersion"]
            result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": {}}
        elif method == "tools/call":
            shop.ran.append(message["params"]["name"])
            if fault == "silent":
                return None
            if fault == "cut":
                return shop.cut()
            result = {"content": [{"type": "text", "text": f"done {len(shop.ran)}"}]}
            stream.put({"method": "notifications/progress", "params": {}})
        return stream.put({"id": message["id"], "result": result})


@pytest.fixture
def shop() -> Iterator[Shop]:
    server = Shop()
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.cut()
    server.shutdown()
    server.server_close()


@pytest.fixture
def guarded(shop: Shop) -> Iterator[Callable[[], _Session]]:
    sessions: list[_Session] = []

    def start() -> _Session:
        argv = [sys.executable, "-m", "stateguard", "guard", "--", shop.url]
        sessions.append(_Session(argv, {**os.environ, "STATEGUARD_HEADERS": "X-Key: k1"}))
        hello(sessions[-1])
        sessions[-1].request("tools/list", {}, timeout=20)
        return sessions[-1]

    yield start
    for session in sessions:
        session.close(timeout=20)


def test_a_write_whose_answer_was_lost_is_not_run_again(
    shop: Shop, guarded: Callable[[], _Session]
) -> None:
    session = guarded()
    assert text(call(session, order="A0")) == "done 1"
    shop.faults = ["cut"]
    first = call(session, order="A1")
    assert first["error"]["data"][STATE] == "unknown"
    again = call(session, order="A1")
    assert again["result"]["isError"] is True and "Not sent" in text(again)
    assert text(call(session, order="A2")) == "done 3"  # on a new stream
    assert shop.ran == ["refund"] * 3 and shop.opened == 2
    assert shop.keys == {"k1"}


def test_a_read_is_asked_again_and_a_call_turned_away_holds_nothing_back(
    shop: Shop, guarded: Callable[[], _Session]
) -> None:
    session = guarded()
    shop.faults = ["cut"]
    assert text(call(session, "look")) == "done 2"
    shop.faults = ["busy"]
    assert call(session, order="A1")["error"]["data"][STATE] == "not_sent"
    assert text(call(session, order="A1")) == "done 3"


def test_a_session_the_server_forgot_is_opened_again(shop: Shop) -> None:
    session = Direct(shop.url)
    assert hello(session)["result"]["protocolVersion"]
    shop.streams.clear()  # the stream stays open, but its session is not known any more
    assert text(call(session)) == "done 1"
    assert shop.opened == 2
    assert shop.got[-4:] == ["tools/call", "initialize", "notifications/initialized", "tools/call"]
    assert session.lines.empty()  # the client hears nothing of that


def test_a_server_that_does_not_come_back(shop: Shop) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.first = "message"
    shop.cut()
    answer = call(session)
    assert answer["error"]["data"][STATE] == "not_sent" and shop.ran == []


def test_a_call_that_was_taken_back_is_not_waited_for(shop: Shop) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults = ["silent"]
    ask = {"jsonrpc": "2.0", "id": 77, "method": "tools/call", "params": {"name": "refund"}}
    session.bridge.line(json.dumps(ask).encode())
    until(lambda: shop.ran == ["refund"])
    assert session.bridge._running
    cancel = {"method": "notifications/cancelled", "params": {"requestId": 77}}
    session.bridge.line(json.dumps({"jsonrpc": "2.0", **cancel}).encode())
    until(lambda: not session.bridge._running)
    assert shop.got[-1] == "notifications/cancelled" and session.lines.empty()


def test_the_client_may_begin_again(shop: Shop) -> None:
    session = Direct(shop.url)
    hello(session)
    hello(session)
    assert text(call(session)) == "done 1" and shop.opened == 2


def test_requests_do_not_go_to_another_server(shop: Shop) -> None:
    shop.place = "http://127.0.0.2:9/messages?session={}"
    error = hello(Direct(shop.url))["error"]
    assert error["data"][STATE] == "not_sent" and "another server (127.0.0.2)" in error["message"]


def test_a_server_that_is_of_neither_kind(shop: Shop) -> None:
    error = hello(Direct(shop.url.replace("/sse", "/other")))["error"]
    assert "HTTP 405" in error["message"]
    shop.first = "message"
    assert "HTTP 405" in hello(Direct(shop.url))["error"]["message"]


def test_a_server_known_to_be_of_the_old_kind_is_not_tried_as_another(shop: Shop) -> None:
    session = Direct(shop.url, old=True)
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
    answer = session.request("server/discover", {"_meta": meta}, timeout=20)
    assert answer["error"]["code"] == -32601 and shop.tried == 0
    hello(session)
    assert text(call(session)) == "done 1" and shop.tried == 0
    assert (
        "HTTP 405"
        in hello(Direct(shop.url.replace("/sse", "/other"), old=True))["error"]["message"]
    )


@pytest.mark.parametrize("known", [True, False])
def test_a_sign_in_that_is_needed_is_named(shop: Shop, known: bool) -> None:
    session = Direct(shop.url, old=known)
    shop.closed = True
    assert "stateguard login" in hello(session)["error"]["message"]
    shop.closed = False
    hello(session)
    shop.closed = True
    shop.cut()
    error = call(session)["error"]
    assert "stateguard login" in error["message"] and error["data"][STATE] == "not_sent"
