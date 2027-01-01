"""Servers reached by URL (stateguard.bridge), against an HTTP server that loses answers."""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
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
        self.closed = False
        self.live = ""
        self.late: dict[str, Any] = {}
        self.news: list[dict[str, Any]] = []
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
        self.server.got.append(f"GET {last}")
        if last is None and self.server.news:
            self.events(f"data: {json.dumps(self.server.news.pop())}")
        elif last in self.server.late:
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
        if self.path == "/circle":
            return self.reply(307, Location="/circle")
        if method == "initialize":
            if shop.closed:
                return self.reply(503)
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
        if "id" not in message or method is None:
            return self.reply(202)
        if method == "tools/list":
            return self.answer(message, {"tools": TOOLS})
        fault = shop.faults.pop(0) if shop.faults else ""
        if fault == "busy":
            return self.reply(429)
        if fault.startswith("error "):
            error = {"code": -32602, "message": "no such order", "data": {"why": 1}}
            body = json.dumps({"jsonrpc": "2.0", "id": None, "error": error}).encode()
            return self.reply(int(fault[6:]), body, Content_Type="application/json")
        if fault.startswith("status "):
            return self.reply(int(fault[7:]))
        if fault == "forgotten":
            shop.live = ""
            return self.reply(404)
        shop.ran.append(message["params"]["name"])
        result = {"content": [{"type": "text", "text": f"done {len(shop.ran)}"}]}
        full = {"jsonrpc": "2.0", "id": message["id"], "result": result}
        if fault == "lost":
            self.connection.close()
        elif fault == "nonsense":
            self.reply(200, b"<html>hello</html>", Content_Type="text/html")
        elif fault.startswith("deep "):
            deep = int(fault[5:])
            self.reply(200, b"[" * deep + b"]" * deep, Content_Type="application/json")
        elif fault == "batch":
            note = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {}}
            self.reply(200, json.dumps([note, full]).encode(), Content_Type="application/json")
        elif fault == "gateway":
            self.reply(502, b"<html>bad gateway</html>", Content_Type="text/html")
        elif fault == "cut stream":
            shop.late["1"] = full
            self.events("id: 1\ndata:")
        elif fault == "cut, wait":
            shop.late["1"] = full
            self.events("retry: 700", "id: 1\ndata:")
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


class Direct:
    """The bridge in this process: what the relay writes to it, and what it writes back."""

    def __init__(self, url: str, headers: dict[str, str] | None = None, old: bool = False) -> None:
        self.lines: queue.Queue[dict[str, Any]] = queue.Queue()
        self.bridge = bridge.Bridge(url, headers or {}, self, old=old)  # type: ignore[arg-type]
        self.next_id = 0

    def write(self, line: bytes) -> None:
        assert line.endswith(b"\n") and line.count(b"\n") == 1
        self.lines.put(json.loads(line))

    def flush(self) -> None:
        pass

    def send(self, message: dict[str, Any]) -> None:
        self.bridge.line(json.dumps(message).encode())

    def request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        while True:
            message = self.lines.get(timeout=timeout)
            if message.get("id") == self.next_id:
                return message


@pytest.fixture
def connect() -> Iterator[Any]:
    open_sessions: list[_Session] = []

    def start(url: str, *options: str, **env: str) -> _Session:
        argv = [sys.executable, "-m", "stateguard", "guard", *options, "--", url]
        session = _Session(argv, {**os.environ, **env})
        open_sessions.append(session)
        return session

    yield start
    for session in open_sessions:
        session.close(timeout=20)


def hello(session: _Session | Direct) -> dict[str, Any]:
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
    answer = session.request("initialize", params, timeout=20)
    assert answer is not None
    session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    return answer


def call(session: _Session | Direct, tool: str = "refund", **arguments: Any) -> dict[str, Any]:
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


def test_answers_that_come_as_a_stream(shop: Shop) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults = ["stream", "cut stream"]
    assert text(call(session)) == "done 1"
    assert text(call(session)) == "done 2"  # read on from the last event
    shop.faults = ["cut, wait"]
    began = time.monotonic()
    assert text(call(session)) == "done 3"
    assert time.monotonic() - began >= 0.7  # not before the server wants it


def test_a_ping_from_the_server_is_answered_here(shop: Shop) -> None:
    """It asks whether the connection is alive. Not every client answers one over stdio."""
    shop.news = [{"jsonrpc": "2.0", "id": "p1", "method": "ping"}]
    session = Direct(shop.url)
    hello(session)
    for _ in range(50):
        if "None" in shop.got:
            break
        time.sleep(0.1)
    assert "None" in shop.got and session.lines.empty()


@pytest.mark.skipif(os.name != "posix", reason="signals")
def test_a_client_that_ends_it_with_a_signal_still_ends_the_session(
    shop: Shop, connect: Any
) -> None:
    session = connect(shop.url)
    hello(session)
    assert text(call(session)) == "done 1"
    session.proc.terminate()
    session.proc.wait(timeout=10)
    assert shop.got[-1] == "DELETE"


def test_redirects_are_followed_only_on_the_same_server(shop: Shop) -> None:
    base = shop.url.removesuffix("/mcp")
    session = Direct(base + "/moved")
    assert "result" in hello(session)
    away = hello(Direct(base + "/away"))
    assert away["error"]["data"][STATE] == "not_sent"
    assert "another server" in away["error"]["message"]


def test_what_the_client_is_told_when_it_cannot_get_in(shop: Shop, connect: Any) -> None:
    base = shop.url.removesuffix("/mcp")
    refused = hello(connect(base + "/login"))
    assert "sign-in" in refused["error"]["message"]
    nobody = hello(connect("http://127.0.0.1:9/mcp"))
    assert nobody["error"]["data"][STATE] == "not_sent"
    assert "not reached" in nobody["error"]["message"]


def test_a_server_with_sessions_is_used_with_them(shop: Shop) -> None:
    session = Direct(shop.url)
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
    answer = session.request("server/discover", {"_meta": meta}, timeout=20)
    assert answer["error"]["code"] == -32601
    assert shop.seen[0]["mcp-method"] == "server/discover"
    hello(session)
    assert text(call(session)) == "done 1"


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


@pytest.mark.parametrize(
    ("fault", "state"),
    [
        ("lost", "unknown"),
        ("gateway", "unknown"),
        ("nonsense", "unknown"),
        ("cut for good", "unknown"),
        ("status 408", "unknown"),
        ("status 503", "unknown"),
        ("busy", "not_sent"),
        ("status 302", "not_sent"),
        ("status 403", "not_sent"),
        ("status 400", None),
    ],
)
def test_what_is_known_about_a_call_without_an_answer(
    shop: Shop, fault: str, state: str | None
) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults = [fault]
    assert call(session)["error"].get("data", {}).get(STATE) == state


@pytest.mark.parametrize(("status", "state"), [(400, None), (403, "not_sent")])
def test_an_error_in_the_body_of_a_refusal_reaches_the_client(
    shop: Shop, status: int, state: str | None
) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults = [f"error {status}"]
    error = call(session)["error"]
    assert (error["code"], error["message"]) == (-32602, "no such order")
    assert error["data"]["why"] == 1 and error["data"].get(STATE) == state


# How deep Python reads and writes differs by version, and by how much room the thread has.
@pytest.mark.parametrize("deep", [3, 500, 700, 900, 1100, 5000, 20000, 60000, 400000])
def test_an_answer_that_cannot_be_read_is_no_silence(shop: Shop, deep: int) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults = [f"deep {deep}"]
    assert call(session)["error"]["data"][STATE] == "unknown"


def test_a_batch_is_passed_on_message_by_message(shop: Shop) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults = ["batch"]
    assert text(call(session)) == "done 1"


def test_a_session_that_cannot_be_opened_again(shop: Shop) -> None:
    session = Direct(shop.url)
    hello(session)
    shop.faults, shop.closed = ["forgotten"], True
    answer = call(session)
    assert answer["error"]["data"][STATE] == "not_sent" and shop.ran == []
    shop.closed = False
    assert text(call(session)) == "done 1"  # the next call opens it


def test_a_redirect_in_a_circle_ends(shop: Shop) -> None:
    session = Direct(shop.url.removesuffix("/mcp") + "/circle")
    assert "circle" in hello(session)["error"]["message"]


def test_what_the_server_sends_on_its_own_and_the_client_answers(shop: Shop) -> None:
    session = Direct(shop.url)
    shop.news = [{"jsonrpc": "2.0", "id": "s1", "method": "roots/list"}]
    hello(session)
    assert session.lines.get(timeout=10)["method"] == "roots/list"
    session.send({"jsonrpc": "2.0", "id": "s1", "result": {"roots": []}})
    session.bridge.line(b"not json")
    session.bridge.line(b"[]")
    session.bridge.close()
    assert "None" in shop.got  # the answer has no method
    assert shop.got[-1] == "DELETE"


def test_a_notification_that_is_lost_ends_nothing(capfd: pytest.CaptureFixture[str]) -> None:
    session = Direct("http://127.0.0.1:9/mcp")
    session.bridge.notify(b"{}")
    assert "a notification was lost" in capfd.readouterr().err


def test_headers_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T", "abc")
    monkeypatch.delenv("NOPE", raising=False)
    lines = "Authorization: Bearer ${T}\nX: a:b\n\nnot a header\nY: ${NOPE:-d}\nZ: ${env:NOPE}"
    assert bridge.headers_from(lines) == {
        "Authorization": "Bearer abc",
        "X": "a:b",
        "Y": "d",
        "Z": "${env:NOPE}",
    }


@pytest.mark.parametrize(
    ("old", "new", "same"),
    [
        ("http://a.com/mcp", "http://a.com/mcp/", True),
        ("http://a.com/mcp", "https://a.com/mcp", True),
        ("https://a.com/mcp", "http://a.com/mcp", False),
        ("https://a.com/mcp", "https://a.com:8443/mcp", False),
        ("https://a.com/mcp", "https://b.a.com/mcp", False),
    ],
)
def test_which_redirects_stay_on_the_server(old: str, new: str, same: bool) -> None:
    assert bridge._moved_here(old, new) is same


def test_the_bridge_takes_one_url(capsys: pytest.CaptureFixture[str]) -> None:
    assert bridge.main(["python", "server.py"]) == 2
    assert "usage" in capsys.readouterr().err
    assert bridge.command_for(["python", "server.py"]) == ["python", "server.py"]
