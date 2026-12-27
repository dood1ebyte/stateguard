"""
A job is stopped and started again: ``stateguard guard`` remembers what the last session's calls
did, or that nobody knows (``--hold-record auto``, benchmarks/restarted-job).
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from stateguard.changes import server_id
from stateguard.trial import _Session

#: Stands in for any server. Each call is a line in LEDGER. The first call of FIRST gets the text in
#: ANSWER ("die": the server is gone), or no answer at all; every other call gets "{}".
SERVER = """#!{python}
import json, os, sys, time
ledger, first = os.environ["LEDGER"], os.environ["FIRST"]
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {{"protocolVersion": "2025-06-18", "capabilities": {{"tools": {{}}}},
             "serverInfo": {{"name": "stand-in", "version": "1"}}}}
    elif m["method"] == "tools/list":
        time.sleep(float(os.environ.get("SLOW", "0")))
        r = {{"tools": json.loads(os.environ["TOOLS"])}}
    else:
        with open(ledger, "a") as out:
            out.write(json.dumps(m["params"]) + "\\n")
        text = "{{}}"
        if [json.loads(c)["name"] for c in open(ledger)].count(first) == 1:
            if m["params"]["name"] == first:
                text = os.environ.get("ANSWER")
        if text == "die":
            os._exit(1)
        if text is None:
            continue
        r = {{"content": [{{"type": "text", "text": text}}]}}
    print(json.dumps({{"jsonrpc": "2.0", "id": m["id"], "result": r}}), flush=True)
"""
REFUND = {"capture_id": "c-secret-1"}
Start = Callable[..., _Session]


def tool(name: str, *properties: str, **hints: bool) -> dict[str, Any]:
    schema = {"type": "object", "properties": {p: {"type": "string"} for p in properties}}
    return {"name": name, "inputSchema": schema, **({"annotations": hints} if hints else {})}


PAYPAL = [tool("create_refund", "capture_id"), tool("get_order", "id")]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    script = tmp_path / "bin" / ("server.py" if os.name == "nt" else "npx")
    script.parent.mkdir()
    script.write_text(SERVER.format(python=sys.executable))
    script.chmod(0o755)
    if os.name == "nt":
        (script.parent / "npx.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n')
    monkeypatch.setenv("PATH", f"{script.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("LEDGER", str(tmp_path / "ledger"))
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    monkeypatch.delenv("STATEGUARD_ACTIVITY", raising=False)
    return folder


@pytest.fixture
def start(home: Path) -> Iterator[Start]:
    sessions: list[_Session] = []

    def _start(
        package: str = "@paypal/mcp",
        tools: list[dict[str, Any]] = PAYPAL,
        *options: str,
        answer: str | None = None,
    ) -> _Session:
        argv = [sys.executable, "-m", "stateguard", "guard", *options, "--", "npx", "-y", package]
        env = {**os.environ, "TOOLS": json.dumps(tools), "FIRST": tools[0]["name"]}
        if answer is not None:
            env["ANSWER"] = answer
        session = _Session(argv, env)
        sessions.append(session)
        assert session.hello("test", "1", timeout=20) is not None
        if "SLOW" not in os.environ:
            assert session.request("tools/list", {}, timeout=20) is not None
        return session

    yield _start
    for session in sessions:
        session.close(timeout=5)


def call(session: _Session, name: str, arguments: Any, timeout: float = 20) -> dict[str, Any]:
    params = {"name": name, "arguments": arguments}
    answer = session.request("tools/call", params, timeout=timeout)
    return {} if answer is None else dict(answer["result"])


def cut_off(session: _Session, name: str, arguments: Any) -> None:
    """The client goes away while the call has no answer."""
    assert call(session, name, arguments, timeout=1) == {}
    session.close(timeout=5)


def ledger(tmp_path: Path, name: str) -> list[dict[str, Any]]:
    lines = (tmp_path / "ledger").read_text().splitlines()
    return [c["arguments"] for c in map(json.loads, lines) if c["name"] == name]


def test_a_call_cut_off_by_the_restart_waits_until_the_agent_has_looked(
    start: Start, tmp_path: Path
) -> None:
    cut_off(start(), "create_refund", REFUND)
    again = start()
    held = call(again, "create_refund", REFUND)
    assert held["isError"] is True
    text = held["content"][0]["text"]
    assert "in another session or before a restart" in text
    assert "Once you have looked, StateGuard lets this same call through" in text
    assert "minutes" not in text
    assert "use get_order" in text
    assert ledger(tmp_path, "create_refund") == [REFUND]
    call(again, "get_order", {"id": "o1"})
    assert "isError" not in call(again, "create_refund", REFUND)
    assert len(ledger(tmp_path, "create_refund")) == 2


def test_a_relay_that_was_killed_leaves_the_same(start: Start, tmp_path: Path) -> None:
    first = start()
    assert call(first, "create_refund", REFUND, timeout=1) == {}
    first.proc.kill()
    first.proc.wait(timeout=10)
    again = start()
    text = call(again, "create_refund", REFUND)["content"][0]["text"]
    # For three seconds the first relay may only be slow.
    assert "was still running when its relay last" in text or "was cut off" in text
    call(again, "get_order", {"id": "o1"})
    deadline = time.monotonic() + 15
    while "isError" in call(again, "create_refund", REFUND):
        assert time.monotonic() < deadline
        time.sleep(0.2)
    assert len(ledger(tmp_path, "create_refund")) == 2


def test_a_refund_that_was_answered_is_not_made_again_by_the_next_session(
    start: Start, tmp_path: Path
) -> None:
    first = start(answer='{"id":"r1"}')
    assert call(first, "create_refund", REFUND)["content"][0]["text"] == '{"id":"r1"}'
    call(first, "create_refund", REFUND)  # this session knows what it is doing
    first.close(timeout=5)
    again = start()
    text = call(again, "create_refund", REFUND)["content"][0]["text"]
    assert "it has most likely been done" in text
    assert "Once you have looked" in text
    assert "To see what the first call did, use get_order." in text
    assert len(ledger(tmp_path, "create_refund")) == 2
    call(again, "get_order", {"id": "o1"})
    assert "isError" not in call(again, "create_refund", REFUND)


def test_after_an_error_the_next_session_may_try_again(start: Start, tmp_path: Path) -> None:
    first = start(answer='{"ok":false,"status":401,"message":"Authentication failed"}')
    call(first, "create_refund", REFUND)
    first.close(timeout=5)
    assert "isError" not in call(start(), "create_refund", REFUND)
    assert len(ledger(tmp_path, "create_refund")) == 2


def test_a_server_not_on_record_only_when_nobody_knows(start: Start, tmp_path: Path) -> None:
    tools = [tool("click", "at", readOnlyHint=False), tool("screen", readOnlyHint=True)]
    mine = ("my-own-server", tools)
    first = start(*mine, answer="clicked")
    call(first, "click", {"at": "Next"})
    first.close(timeout=5)
    second = start(*mine)
    assert "isError" not in call(second, "click", {"at": "Next"})
    second.close(timeout=5)
    (tmp_path / "ledger").unlink()  # so that the next one is the first again: no answer
    cut_off(start(*mine), "click", {"at": "Pay"})
    last = start(*mine)
    assert call(last, "click", {"at": "Pay"})["isError"] is True
    call(last, "screen", {})
    assert "isError" not in call(last, "click", {"at": "Pay"})


@pytest.mark.parametrize("answer", [None, '{"id":"m1"}'])
def test_the_next_session_sends_the_first_key(
    start: Start, tmp_path: Path, answer: str | None
) -> None:
    mail = [tool("send-email", "to", "idempotencyKey", readOnlyHint=False)]
    first = start("resend-mcp", mail, answer=answer)
    call(first, "send-email", {"to": "a@example.org"}, timeout=20 if answer else 1)
    first.close(timeout=5)
    assert "isError" not in call(start("resend-mcp", mail), "send-email", {"to": "a@example.org"})
    one, two = (sent["idempotencyKey"] for sent in ledger(tmp_path, "send-email"))
    assert one == two


def test_what_is_kept(start: Start, home: Path) -> None:
    call(start(), "create_refund", REFUND, timeout=1)
    [path] = (home / ".stateguard" / "calls").glob("*.db")
    if os.name != "nt":
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    db = sqlite3.connect(path)
    [row] = db.execute("SELECT * FROM calls").fetchall()
    db.close()
    assert "create_refund" in row
    assert "c-secret-1" not in repr(row)


def test_nothing_is_kept_when_that_is_turned_off(
    start: Start, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STATEGUARD_ACTIVITY", "off")
    cut_off(start(), "create_refund", REFUND)
    assert "isError" not in call(start(), "create_refund", REFUND)
    assert not (home / ".stateguard").exists()


def test_a_home_that_cannot_be_written_does_not_stop_the_server(
    start: Start, home: Path, tmp_path: Path
) -> None:
    (home / ".stateguard").write_text("a file where the folder should be")
    log = tmp_path / "audit.jsonl"
    first = start("@paypal/mcp", PAYPAL, "--audit", str(log), answer='{"id":"r1"}')
    assert call(first, "create_refund", REFUND)["content"][0]["text"] == '{"id":"r1"}'
    first.close(timeout=5)
    assert "hold_record_failed" in log.read_text()


def test_the_same_server_is_the_same_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def ids(*command: str, anywhere: bool) -> int:
        found = set()
        for folder in ("a", "b"):
            (tmp_path / folder).mkdir(exist_ok=True)
            monkeypatch.chdir(tmp_path / folder)
            found.add(server_id([*command], anywhere=anywhere))
        return len(found)

    assert ids("npx", "-y", "@paypal/mcp", anywhere=True) == 1
    assert ids("npx", "-y", "server-files", "./data", anywhere=True) == 2
    assert ids("python", "server.py", anywhere=False) == 2
    assert server_id(["npx", "a@1.0.0"], anywhere=True) == server_id(["npx", "a@2"], anywhere=True)


def test_a_repeat_before_the_server_has_listed_its_tools(
    start: Start, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A program that knows its tool calls it at once; that it changes something is in the list."""
    cut_off(start(), "create_refund", REFUND)
    monkeypatch.setenv("SLOW", "0.5")
    assert "Not sent" in call(start(), "create_refund", REFUND)["content"][0]["text"]
    assert ledger(tmp_path, "create_refund") == [REFUND]


def test_the_server_dies_during_the_refund(
    start: Start, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    The agent is told where to look, so there has to be a server to look with. Until that one has
    listed its tools, a repeat waits.
    """
    monkeypatch.setenv("SLOW", "0.5")
    session = start(answer="die")
    asked = {"name": "create_refund", "arguments": REFUND}
    answer = session.request("tools/call", asked, timeout=20)
    assert answer is not None and "get_order" in answer["error"]["message"]
    assert "Not sent" in call(session, "create_refund", REFUND)["content"][0]["text"]
    assert "isError" not in call(session, "get_order", {"id": "o1"})
    assert "isError" not in call(session, "create_refund", REFUND)
    assert len(ledger(tmp_path, "create_refund")) == 2
