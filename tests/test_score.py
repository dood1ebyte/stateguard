"""``stateguard score``: shares of what the activity log says, and no more than it says."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from stateguard import activity, cli, score
from stateguard.trial import _Session


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    monkeypatch.delenv("STATEGUARD_ACTIVITY", raising=False)
    return tmp_path / "home" / ".stateguard" / "activity"


def line(how: str = "answered", **more: Any) -> dict[str, Any]:
    return {"server": "shop", "tool": "pay", "client": "agent", "how": how, "ms": 10, **more}


def test_what_counts_as_what() -> None:
    lines = [
        *[line()] * 20,
        line("answered", error=True, ms=500),  # "no such order" is a clear answer
        line("answered_error"),
        line("answered", error=True, lost=True),  # an error that hides whether it ran
        line("unknown", why="deadline"),
        line("recovered", why="transport_closed"),  # asked again: the first reply was lost
        line("recovered", why="resent", error=True),  # an error, and asked again the same one
        line("not_sent"),  # the server was down
        line("refused", wrote="wrong"),
        line(wrote="repaired"),
        line("repeat_stopped", first="running"),
        line("paused", changed=["has another description"]),
        {"server": "shop", "what": "crashed"},
        {"server": "shop", "what": "answer_fixed", "tool": "pay"},
        {"server": "shop", "what": "answer_in_words", "tool": "pay"},
        {"server": "shop", "what": "reply_lost", "tool": "pay"},  # its call has a line of its own
    ]
    found = score.scores(lines)
    shop = found["servers"]["shop"]
    assert (shop["calls"], shop["lost"], shop["recovered"]) == (27, 3, 1)
    assert (shop["errors"], shop["crashes"]) == (3, 1)
    assert shop["clear_answers"]["share"] == round(24 / 27, 4)
    assert shop["clear_answers"]["low"] < 24 / 27 < shop["clear_answers"]["high"]
    assert (shop["ms_usual"], shop["ms_slow"]) == (10, 10)
    assert shop["tools"]["pay"]["calls"] == 27
    assert shop["off_form"] == shop["tools"]["pay"]["off_form"] == 2
    agent = found["agents"]["agent"]
    assert agent["calls"] == 31
    assert agent["right_first_time"]["share"] == round(27 / 29, 4)
    assert (agent["wrong"], agent["repaired"], agent["repeats_stopped"]) == (2, 1, 1)


def test_a_few_calls_get_no_share() -> None:
    found = score.scores([line()] * (score.ENOUGH - 1))
    assert found["servers"]["shop"]["clear_answers"] is None
    assert found["agents"]["agent"]["right_first_time"] is None


def test_a_share_is_never_rounded_up_to_all() -> None:
    nearly = {"share": 0.9999, "low": 0.9991, "high": 1.0}
    assert score._said(nearly, 10000) == "99.9% (99.9-100%)"


def test_on_the_page(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert score.main([]) == 0
    assert "No tool calls through StateGuard" in capsys.readouterr().out
    one = activity.Activity()
    one.named({"serverInfo": {"name": "shop"}})
    for n in range(25):
        one.note("invocation", {"id": n, "tool": "pay", "resolution": "answered", "ms": 1500})
    with pytest.raises(SystemExit) as ended:
        cli.main(["score", "SHO"])
    assert ended.value.code == 0
    out = capsys.readouterr().out
    assert "  pay" in out
    assert "100% (86.6-100%)" in out
    assert "1.5 s" in out
    assert "unnamed agent" in out
    assert score.main(["other", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["servers"] == {}


def test_a_full_month_counts_as_long_as_every_call_left_a_line(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(activity, "LIMIT", 2500)
    one = activity.Activity()
    for n in range(60):
        how = "answered" if n < 50 else "unknown"
        one.note("invocation", {"id": n, "tool": "pay", "resolution": how, "ms": 1})
    assert score.main(["--json"]) == 0
    assert json.loads(capsys.readouterr().out)["servers"]["unnamed server"]["lost"] == 0


SERVER = """
import json, sys
SCHEMA = {"type": "object", "properties": {"order_id": {"type": "string"}},
          "required": ["order_id"], "additionalProperties": False}
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
             "serverInfo": {"name": "shop", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": [{"name": "find", "inputSchema": SCHEMA,
                        "annotations": {"readOnlyHint": True}}]}
    else:
        bad = m["params"]["arguments"].get("order_id") == "none"
        r = {"content": [{"type": "text", "text": "No such order"}], "isError": bad}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


def test_through_a_guarded_server(
    tmp_path: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "server.py").write_text(SERVER, encoding="utf-8")
    guard = [sys.executable, "-m", "stateguard", "guard", "--"]
    session = _Session([*guard, sys.executable, str(tmp_path / "server.py")], dict(os.environ))
    assert session.hello("my-agent", "1", 20) is not None
    assert session.request("tools/list", {}, 20) is not None
    for arguments in ({"order_id": "1"}, {"orderId": "2"}, {"order_id": "none"}):
        call = {"name": "find", "arguments": arguments}
        assert session.request("tools/call", call, 20) is not None
    session.close(20)
    assert score.main(["--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["servers"]["shop"]["calls"] == 3
    assert found["servers"]["shop"]["errors"] == 1
    assert found["agents"]["my-agent"]["repaired"] == 1
    assert activity.main([]) == 0
    assert "find: repaired a call that was written wrong" in capsys.readouterr().out
