"""``stateguard summary`` and the lines it reads: what is kept, and what never is."""

from __future__ import annotations

import json
import os
import stat
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from stateguard import activity, install
from stateguard.trial import _Session

#: Its first "pay" is never answered; "crash" ends the process; "look" is a read.
SERVER = """
import json, os, sys
paid = 0
TOOLS = [
    {"name": "pay", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": False}},
    {"name": "look", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": True}},
    {"name": "crash", "inputSchema": {"type": "object"}},
]
for line in sys.stdin:
    m = json.loads(line)
    if m.get("method") == "exit":
        os._exit(3)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
             "serverInfo": {"name": "shop\\x1b[31m", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": TOOLS}
    else:
        name = m["params"]["name"]
        if name == "crash":
            os._exit(3)
        if name == "pay":
            paid += 1
            if paid == 1:
                continue
        r = {"content": [{"type": "text", "text": "secret-result"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("STATEGUARD_ACTIVITY", raising=False)
    return home / ".stateguard" / "activity"


@pytest.fixture
def server(tmp_path: Path) -> list[str]:
    path = tmp_path / "server.py"
    path.write_text(SERVER)
    return [sys.executable, str(path)]


def start(server: list[str], *options: str, **env: str) -> _Session:
    argv = [sys.executable, "-m", "stateguard", "guard", *options, "--", *server]
    session = _Session(argv, {**os.environ, **env})
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
    assert session.request("initialize", params, timeout=20) is not None
    session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert session.request("tools/list", {}, timeout=20) is not None
    return session


def call(session: _Session, tool: str, timeout: float = 20) -> dict[str, Any] | None:
    params = {"name": tool, "arguments": {"card": "secret-argument"}}
    return session.request("tools/call", params, timeout=timeout)


def lines(folder: Path) -> list[dict[str, Any]]:
    return [
        json.loads(raw) for path in folder.glob("*.jsonl") for raw in path.read_text().splitlines()
    ]


def test_what_a_guarded_server_leaves(
    server: list[str], folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = start(server)
    assert call(session, "look") is not None
    assert call(session, "pay", timeout=0.5) is None  # the answer never comes
    held = call(session, "pay")
    assert held is not None and "Not sent" in held["result"]["content"][0]["text"]
    session.close(timeout=20)
    kept = lines(folder)
    assert {(one.get("tool"), one.get("how"), one.get("what")) for one in kept} >= {
        ("look", "answered", None),
        ("pay", "repeat_stopped", None),
    }
    assert [one.get("how") for one in kept].count("not_sent") == 0  # one line for one call
    allowed = {"t", "server", "tool", "how", "what", "why", "first", "ms", "client"}
    assert all(set(one) <= allowed for one in kept)
    assert "secret" not in json.dumps(kept)
    if os.name != "nt":
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700

    assert activity.main([]) == 0
    out = capsys.readouterr().out
    assert "\x1b" not in out and "shop[31m" in out
    assert "pay: stopped an identical repeat, because the first is still running" in out
    assert activity.main(["--json", "--last", "0"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["events"] == [] and list(report["servers"].values())[0]["repeat_stopped"] == 1


def test_a_server_that_crashes_between_calls_is_started_again(
    server: list[str], folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = start(server)
    session.send({"jsonrpc": "2.0", "method": "exit"})
    for _ in range(100):
        if any(one.get("what") == "restarted" for one in lines(folder)):
            break
        time.sleep(0.1)
    assert call(session, "look") is not None
    session.close(timeout=20)
    assert [one["what"] for one in lines(folder) if "what" in one] == ["crashed", "restarted"]
    activity.main([])
    assert "the server crashed" in capsys.readouterr().out


def test_a_crash_during_a_call(
    server: list[str], folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = start(server)
    answer = call(session, "crash")
    assert answer is not None and "error" in answer
    session.close(timeout=20)
    activity.main([])
    out = capsys.readouterr().out
    assert "crash: the server stopped before it answered; told the agent that it may have" in out


def test_it_can_be_turned_off(server: list[str], folder: Path) -> None:
    session = start(server, STATEGUARD_ACTIVITY="off")
    assert call(session, "look") is not None
    session.close(timeout=20)
    assert not folder.exists()


def test_status_ends_with_the_last_days(
    tmp_path: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert install.main("status", ["--dir", str(tmp_path)]) == 0
    assert "Last 7 days" not in capsys.readouterr().out
    one = activity.Activity()
    one.note(
        "invocation", {"id": 1, "tool": "look", "resolution": "answered", "faults": [], "ms": 1}
    )
    one.note(
        "invocation", {"id": 1, "tool": "pay", "resolution": "unknown", "faults": ["deadline"]}
    )
    one.note("resend_held", {"id": "2", "tool": "pay", "earlier": "unknown"})
    one.note("invocation", {"id": "2", "tool": "pay", "resolution": "not_sent", "faults": []})
    one.note("server_crashed", {})
    install.main("status", ["--dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert (
        "Last 7 days here: 3 tool calls, 1 repeat(s) stopped, 1 with an unknown outcome, "
        "1 server crash(es). 'stateguard summary' shows them." in out
    )
    install.main("status", ["--dir", str(tmp_path), "--json"])
    assert json.loads(capsys.readouterr().out)["activity"].startswith("Last 7 days here")


def test_every_kind_of_line_has_words(capsys: pytest.CaptureFixture[str]) -> None:
    assert activity.main([]) == 0
    assert "No tool calls through StateGuard" in capsys.readouterr().out
    one = activity.Activity()
    one.named({"serverInfo": {"name": " "}})
    for how in ("answered", "answered_error"):
        one.note("invocation", {"id": 1, "tool": "a", "resolution": how, "faults": []})
    activity.main([])
    assert "Every call was answered, so StateGuard only watched." in capsys.readouterr().out
    one.note(
        "invocation", {"id": 1, "tool": "a", "resolution": "recovered", "faults": ["deadline"]}
    )
    one.note("invocation", {"id": 1, "tool": "a", "resolution": "not_sent", "faults": []})
    one.note("invocation", {"id": 1, "tool": None, "resolution": "answered", "faults": []})
    one.note("resend_keyed", {"tool": "a", "earlier": "answered"})
    one.note("reply_lost_upstream", {"id": 3, "tool": "a"})
    one.note("relay_started", {})
    activity.main(["--last", "3"])
    out = capsys.readouterr().out
    assert "a: its error left open whether it ran; told the agent that it may have run" in out
    assert "1 answered with an error that hid a lost reply" in (activity.one_line() or "")
    assert "the last 3 of 4" in out and "unnamed server" in out
    assert "a: it never reached the server; told the agent that it did not run" in out
    assert "a: sent a repeat on with the first call's key" in out
    for failed in ({}, {"tool_error": True}):  # asked again after an error
        fields = {"id": 1, "tool": "b", "resolution": "recovered", "faults": ["resent"], **failed}
        one.note("invocation", fields)
    activity.main([])
    out = capsys.readouterr().out
    assert out.count("b: it answered with an error; asked again safely and got the answer") == 1
    counts = activity.totals(7)["unnamed server"]
    counts.subtract({"calls": 2, "answered": 1, "recovered": 1})
    assert counts["calls"] == 4 and counts["answered"] == 2 and counts["recovered"] == 1


def test_old_months_go_and_a_full_month_keeps_only_what_matters(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder.mkdir(parents=True)
    now = datetime.now()
    (folder / "2020-01.jsonl").write_text("{}\n")
    last = now.replace(day=1) - timedelta(days=1)
    (folder / f"{last:%Y-%m}.jsonl").write_text("not json\n[]\n{}\n")
    monkeypatch.setattr(activity, "LIMIT", 10)
    one = activity.Activity()
    assert not (folder / "2020-01.jsonl").exists()
    for _ in range(3):
        one.note("invocation", {"id": 1, "tool": "a", "resolution": "answered", "faults": []})
    one.note("resend_keyed", {"id": 2, "tool": "a", "earlier": "answered"})
    assert [line.get("what") for line in activity.read(60)] == [None, "repeat_keyed"]


def test_a_folder_that_cannot_be_written_changes_nothing(folder: Path) -> None:
    folder.parent.mkdir()
    folder.write_text("in the way")
    one = activity.Activity()
    one.note("server_crashed", {})
    assert activity.totals(7) == {}


def test_a_repeat_in_other_words_is_called_that(
    server: list[str], folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = start(server)
    first = {"card": "secret-argument", "client_token": "a1"}
    session.request("tools/call", {"name": "pay", "arguments": first}, timeout=0.5)
    again = {"name": "pay", "arguments": {**first, "client_token": "b2"}}
    held = session.request("tools/call", again, timeout=20)
    assert held is not None and "apart from client_token" in held["result"]["content"][0]["text"]
    session.close(timeout=20)
    assert "client_token" not in json.dumps(lines(folder))
    assert activity.main([]) == 0
    assert "pay: stopped a repeat in other words, because the first" in capsys.readouterr().out
