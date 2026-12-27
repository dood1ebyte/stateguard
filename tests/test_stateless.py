"""Servers by URL that have no sessions (MCP revision 2026-07-28), and what their requests carry."""

from __future__ import annotations

import base64
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from stateguard import inspect_tools, stateless
from stateguard.trial import _Session
from tests.test_bridge import Direct, text

STATE = "io.stateguard/executionState"
NEW = "2026-07-28"
META = {
    "io.modelcontextprotocol/protocolVersion": NEW,
    "io.modelcontextprotocol/clientInfo": {"name": "tests", "version": "1"},
    "io.modelcontextprotocol/clientCapabilities": {},
}


def tool(name: str, reads: bool = False, **marks: str) -> dict[str, Any]:
    properties = {n: {"type": "string", "x-mcp-header": mark} for n, mark in marks.items()}
    return {
        "name": name,
        "inputSchema": {"type": "object", "properties": properties},
        "annotations": {"readOnlyHint": reads},
    }


class Shop(ThreadingHTTPServer):
    """An MCP server without sessions that checks the headers of all it is sent."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.tools = [tool("refund"), tool("look", reads=True)]
        self.faults: list[str] = []
        self.ran: list[str] = []
        self.got: list[str] = []
        self.gone = threading.Event()
        self.streams = 0
        self.url = f"http://127.0.0.1:{self.server_address[1]}/mcp"


class Handler(BaseHTTPRequestHandler):
    server: Shop

    def log_message(self, *_: Any) -> None:
        pass

    def reply(self, status: int, message: dict[str, Any] | None) -> None:
        body = b"" if message is None else json.dumps({"jsonrpc": "2.0", **message}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def stream(self, *messages: dict[str, Any]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.more(*messages)

    def more(self, *messages: dict[str, Any]) -> None:
        for message in messages:
            self.wfile.write(b"data: " + json.dumps({"jsonrpc": "2.0", **message}).encode())
            self.wfile.write(b"\n\n")
        self.wfile.flush()

    def do_GET(self) -> None:
        self.server.got.append("GET")
        self.reply(405, None)

    def do_DELETE(self) -> None:
        self.do_GET()

    def wrong(self, message: dict[str, Any]) -> str | None:
        params = message.get("params", {})
        wanted = {
            "MCP-Protocol-Version": params["_meta"]["io.modelcontextprotocol/protocolVersion"],
            "Mcp-Method": message["method"],
        }
        if message["method"] == "tools/call":
            wanted["Mcp-Name"] = params["name"]
            for one in self.server.tools:
                if one["name"] == params["name"]:
                    for name, part in one["inputSchema"]["properties"].items():
                        if "x-mcp-header" in part and name in params["arguments"]:
                            header = f"Mcp-Param-{part['x-mcp-header']}"
                            wanted[header] = params["arguments"][name]
        for header, value in wanted.items():
            given = self.headers.get(header)
            if given is not None and given.startswith("=?base64?"):
                given = base64.b64decode(given[9:-2]).decode()
            if given != value:
                return f"{header}: {given!r} is not {value!r}"
        return None

    def do_POST(self) -> None:
        shop = self.server
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method, identifier = message["method"], message.get("id")
        shop.got.append(method)
        assert "Mcp-Session-Id" not in self.headers
        if "_meta" not in message.get("params", {}):
            error = {"code": -32022, "message": "Unsupported", "data": {"supported": [NEW]}}
            return self.reply(400, {"id": identifier, "error": error})
        problem = self.wrong(message)
        if problem is not None:
            return self.reply(
                400, {"id": identifier, "error": {"code": -32020, "message": problem}}
            )
        if method == "server/discover":
            info = {"io.modelcontextprotocol/serverInfo": {"name": "shop", "version": "1"}}
            return self.answer(identifier, supportedVersions=[NEW], capabilities={}, _meta=info)
        if method == "tools/list":
            return self.answer(identifier, tools=shop.tools)
        if method == "subscriptions/listen":
            return self.subscribe(identifier)
        fault = shop.faults.pop(0) if shop.faults else ""
        if fault == "busy":
            return self.reply(429, None)
        if fault == "ask" and "inputResponses" not in message["params"]:
            wanted = {"ok": {"method": "elicitation/create", "params": {"message": "Sure?"}}}
            asked = {"resultType": "input_required", "inputRequests": wanted}
            return self.reply(200, {"id": identifier, "result": asked})
        shop.ran.append(message["params"]["name"])
        done = {"content": [{"type": "text", "text": f"done {len(shop.ran)}"}]}
        if fault == "lost":
            self.connection.close()
        elif fault == "plain":  # as one JSON body
            self.answer(identifier, **done)
        elif fault == "cut":
            self.stream({"method": "notifications/progress", "params": {"progress": 1}})
        elif fault == "slow":
            self.stream({"method": "notifications/progress", "params": {"progress": 1}})
            for _ in range(200):
                time.sleep(0.05)
                try:
                    self.wfile.write(b": still there\n")
                    self.wfile.flush()
                except OSError:
                    shop.gone.set()
                    return None
        else:
            self.stream(
                {"method": "notifications/progress", "params": {"progress": 1}},
                {"id": identifier, "result": {"resultType": "complete", **done}},
            )
        return None

    def answer(self, identifier: Any, **result: Any) -> None:
        self.reply(200, {"id": identifier, "result": {"resultType": "complete", **result}})

    def subscribe(self, identifier: Any) -> None:
        shop = self.server
        shop.streams += 1
        if shop.streams == 2:
            return self.reply(503, None)
        mine = {"_meta": {"io.modelcontextprotocol/subscriptionId": identifier}}
        self.stream({"method": "notifications/subscriptions/acknowledged", "params": mine})
        self.more({"method": "notifications/tools/list_changed", "params": mine})
        if shop.streams > 2:
            self.more({"id": identifier, "result": {"resultType": "complete"}})
        return None


@pytest.fixture
def shop() -> Iterator[Shop]:
    server = Shop()
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def guarded(shop: Shop) -> Iterator[Callable[..., _Session]]:
    sessions: list[_Session] = []

    def start(*options: str, **env: str) -> _Session:
        argv = [sys.executable, "-m", "stateguard", "guard", *options, "--", shop.url]
        sessions.append(_Session(argv, {**os.environ, **env}))
        return sessions[-1]

    yield start
    for session in sessions:
        session.close(timeout=20)


def ask(session: _Session | Direct, method: str, **params: Any) -> dict[str, Any]:
    answer = session.request(method, {**params, "_meta": META}, timeout=20)
    assert answer is not None
    return answer


def call(session: _Session | Direct, name: str = "refund", **arguments: Any) -> dict[str, Any]:
    return ask(session, "tools/call", name=name, arguments=arguments)


def begin(session: _Session) -> None:
    assert ask(session, "server/discover")["result"]["supportedVersions"] == [NEW]
    assert len(ask(session, "tools/list")["result"]["tools"]) == 2


@pytest.mark.parametrize("fault", ["lost", "cut"])
def test_a_write_whose_answer_was_lost_is_not_run_again(
    shop: Shop, guarded: Callable[..., _Session], fault: str
) -> None:
    session = guarded()
    begin(session)
    shop.faults = [fault]
    first = call(session, order="A1")
    assert first["error"]["data"][STATE] == "unknown"
    again = call(session, order="A1")
    assert again["result"]["isError"] is True and "Not sent" in text(again)
    assert again["result"]["resultType"] == "complete"
    assert shop.ran == ["refund"]
    assert text(call(session, order="A2")) == "done 2"


def test_a_read_is_asked_again_and_a_call_turned_away_holds_nothing_back(
    shop: Shop, guarded: Callable[..., _Session]
) -> None:
    session = guarded()
    begin(session)
    shop.faults = ["lost"]
    assert text(call(session, "look")) == "done 2"
    shop.faults = ["busy"]
    assert call(session, order="A1")["error"]["data"][STATE] == "not_sent"
    assert text(call(session, order="A1")) == "done 3"
    session.close(timeout=20)
    assert "GET" not in shop.got and "initialize" not in shop.got


def test_a_write_that_asks_the_user_first_can_go_on(
    shop: Shop, guarded: Callable[..., _Session]
) -> None:
    session = guarded("--writes", "refund")
    begin(session)
    shop.faults = ["ask", "lost"]
    first = call(session, order="A1")
    assert first["result"]["resultType"] == "input_required" and shop.ran == []
    reply = {"ok": {"action": "accept", "content": {}}}
    given: dict[str, Any] = {"name": "refund", "arguments": {"order": "A1"}}
    second = ask(session, "tools/call", **given, inputResponses=reply)
    assert second["error"]["data"][STATE] == "unknown" and shop.ran == ["refund"]
    third = ask(session, "tools/call", **given, inputResponses=reply)
    assert "Not sent" in text(third)
    assert "Not sent" in text(call(session, order="A1")) and shop.ran == ["refund"]


def test_the_log_names_the_server(
    shop: Shop, guarded: Callable[..., _Session], tmp_path: Any
) -> None:
    session = guarded(HOME=str(tmp_path), USERPROFILE=str(tmp_path), STATEGUARD_ACTIVITY="on")
    begin(session)
    shop.faults = ["lost"]
    call(session, "look")
    session.close(timeout=20)
    kept = "".join(p.read_text() for p in (tmp_path / ".stateguard/activity").glob("*.jsonl"))
    assert '"shop"' in kept


def test_our_own_tool_list_works_with_both_kinds_of_server(shop: Shop, tmp_path: Any) -> None:
    listed = inspect_tools.inspect({"url": shop.url}, tmp_path, [], [shop.url])
    assert [(one["name"], one["kind"]) for one in listed["tools"]] == [
        ("refund", "write"),
        ("look", "read"),
    ]
    assert shop.got[:2] == ["initialize", "server/discover"]


def test_arguments_the_server_wants_in_headers(
    shop: Shop, capfd: pytest.CaptureFixture[str]
) -> None:
    shop.tools = [tool("refund", region="Region"), tool("broken", a="Same", b="same")]
    session = Direct(shop.url)
    listed = ask(session, "tools/list")["result"]
    assert [one["name"] for one in listed["tools"]] == ["refund"]
    assert listed["resultType"] == "complete"
    assert "left out the tool broken" in capfd.readouterr().err
    assert text(call(session, region="Zürich ")) == "done 1"
    assert text(call(session)) == "done 2"
    # The server marks another argument, and this client has not listed the tools again.
    shop.tools = [tool("refund", region="Region", shop="Shop")]
    assert text(call(session, region="eu", shop="A")) == "done 3"
    assert shop.got[-3:] == ["tools/call", "tools/list", "tools/call"]
    assert shop.ran == ["refund"] * 3


def test_headers_that_stay_wrong_are_the_answer(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Handler, "wrong", lambda *_: "something else")
    answer = call(Direct(shop.url))
    assert answer["error"]["message"] == "something else"
    assert answer["error"]["data"][STATE] == "not_sent"
    assert shop.got == ["tools/call", "tools/list"]


def test_taking_a_call_back_closes_its_connection(shop: Shop) -> None:
    session = Direct(shop.url)
    shop.faults = ["slow"]
    params = {"name": "refund", "arguments": {}, "_meta": META}
    session.send({"jsonrpc": "2.0", "id": "c1", "method": "tools/call", "params": params})
    assert session.lines.get(timeout=20)["method"] == "notifications/progress"
    cancel = {"method": "notifications/cancelled", "params": {"requestId": "c1"}}
    session.send({"jsonrpc": "2.0", **cancel})
    assert shop.gone.wait(20)
    session.send({"jsonrpc": "2.0", **cancel})  # over already: nothing to do, nothing to send
    assert text(call(session)) == "done 2"
    assert session.lines.empty() and shop.got == ["tools/call", "tools/call"]


def test_a_call_taken_back_before_it_was_sent_is_not_sent(shop: Shop) -> None:
    session = Direct(shop.url)
    params = {"name": "refund", "arguments": {}, "_meta": META}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
    from stateguard.bridge import _Call  # noqa: PLC0415

    taken_back = _Call()
    taken_back.stop()
    session.bridge.alone(message, json.dumps(message).encode(), NEW, taken_back)
    assert shop.ran == [] and session.lines.empty()


def test_a_subscription_outlives_its_stream(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("stateguard.bridge.time.sleep", lambda _: None)
    session = Direct(shop.url)
    params = {"notifications": {"toolsListChanged": True}, "_meta": META}
    session.send({"jsonrpc": "2.0", "id": 5, "method": "subscriptions/listen", "params": params})
    got = [session.lines.get(timeout=20) for _ in range(4)]
    # Stream 1 ends, 2 is refused with 503, 3 is told to be over by the server.
    assert [one.get("method", "answer").rsplit("/", 1)[-1] for one in got] == [
        "acknowledged",
        "list_changed",
        "list_changed",
        "answer",
    ]
    assert shop.streams == 3


def test_a_subscription_the_server_refuses(shop: Shop) -> None:
    shop.streams = 1
    answer = ask(Direct(shop.url), "subscriptions/listen", notifications={})
    assert "503" in answer["error"]["message"]


def test_nobody_there() -> None:
    session = Direct("http://127.0.0.1:9/mcp")
    assert ask(session, "server/discover")["error"]["code"] == -32601
    assert call(session)["error"]["data"][STATE] == "not_sent"
    assert "not reached" in ask(session, "subscriptions/listen")["error"]["message"]


@pytest.mark.parametrize(
    ("answer", "modern"),
    [
        ({"result": {"supportedVersions": ["2025-11-25", NEW]}}, True),
        ({"result": {"supportedVersions": ["2025-11-25"]}}, False),
        ({"result": {"content": []}}, False),
        ({"error": {"code": -32022, "data": {"supported": ["2027-01-01"]}}}, True),
        ({"error": {"code": -32022, "data": {"supported": ["2025-11-25"]}}}, False),
        ({"error": {"code": -32022}}, False),
        ({"error": {"code": -32601, "message": "Method not found"}}, False),
    ],
)
def test_which_servers_offer_it(answer: dict[str, Any], modern: bool) -> None:
    assert stateless.offered(answer) is modern


@pytest.mark.parametrize(
    ("value", "header"),
    [
        ("us-west1", "us-west1"),
        ("Hello, 世界", "=?base64?SGVsbG8sIOS4lueVjA==?="),
        (" padded ", "=?base64?IHBhZGRlZCA=?="),
        ("line1\nline2", "=?base64?bGluZTEKbGluZTI=?="),
        ("=?base64?literal?=", "=?base64?PT9iYXNlNjQ/bGl0ZXJhbD89?="),
        (True, "true"),
        (-7, "-7"),
    ],
)
def test_values_in_headers_as_the_specification_shows_them(value: Any, header: str) -> None:
    params = {"name": "t", "arguments": {"deep": {"er": value}}}
    message = {"method": "tools/call", "params": params}
    assert stateless.headers(message, NEW, {("deep", "er"): "V", ("no", "ne"): "N"}) == {
        "MCP-Protocol-Version": NEW,
        "Mcp-Method": "tools/call",
        "Mcp-Name": "t",
        "Mcp-Param-V": header,
    }


def marked(kind: Any = "string", header: Any = "Region") -> dict[str, Any]:
    return {"type": kind, "x-mcp-header": header}


@pytest.mark.parametrize(
    "schema",
    [
        marked(),
        {"properties": {"a": marked("number")}},
        {"properties": {"a": marked(["string", "null"])}},
        {"properties": {"a": marked(header="")}},
        {"properties": {"a": marked(header="a b")}},
        {"properties": {"a": marked(header=7)}},
        {"properties": {"a": marked(), "b": marked(header="REGION")}},
        {"properties": {"a": {"type": "array", "items": marked()}}},
        {"properties": {"a": {"items": {"properties": {"b": marked()}}}}},
        {"anyOf": [{"properties": {"a": marked()}}]},
        {"$defs": {"A": {"properties": {"a": marked()}}}},
    ],
)
def test_marks_that_break_the_rules(schema: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="x-mcp-header"):
        stateless.marked_arguments(schema)


def test_marks_that_are_right() -> None:
    inner = {"type": "object", "properties": {"b": marked("integer", "B")}}
    schema = {"properties": {"a": marked(), "o": inner, "d": {"default": marked()}}}
    assert stateless.marked_arguments(schema) == {("a",): "Region", ("o", "b"): "B"}
    assert stateless.marked_arguments(None) == {}
