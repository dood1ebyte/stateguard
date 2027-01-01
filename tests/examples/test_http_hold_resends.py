"""
``stateguard relay http --hold-resends``: the naive client of ``test_http_proxy`` -- on any failure,
a new session and the same call again -- no longer duplicates a declared non_idempotent write.

The rig is ``test_http_proxy``'s: the notes server behind the fault proxy, which loses the answer
to the first ``add_note`` (the note is written, the client never hears it).
"""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp.server.mcpserver")
httpx2 = pytest.importorskip("httpx2")

from tests.adapters.mcp.redis_for_tests import small_redis  # noqa: E402
from tests.examples.test_http_proxy import (  # noqa: E402
    ROOT,
    RELAY,
    _add_note,
    _ok,
    _port,
    _session,
    _state,
)
from tests.examples.test_http_proxy import Rig as _Rig  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[_Rig]:
    made = _Rig(tmp_path)
    yield made
    made.close()


EFFECTS = {"tools": [{"name": "add_note", "effect": "non_idempotent"}]}


def _effects(tmp: Path) -> str:
    path = tmp / "effects.json"
    path.write_text(json.dumps(EFFECTS))
    return str(path)


def _naive(url: str) -> list[Any]:
    """Up to two tries, each on its own session, as a client that retries on any failure."""
    answers = []
    for _ in range(2):
        answer = _session(url, _add_note(), survive=True)
        answers.append(answer)
        if _ok(answer):
            break
    return answers


def test_the_naive_client_writes_once_through_the_guard(rig: _Rig, tmp_path: Path) -> None:
    rig.server()
    rig.faults("lost_response")
    rig.relay("--effects", _effects(tmp_path), "--hold-resends", "60")
    answers = _naive(rig.relay_url)
    assert rig.notes() == ["a"]  # without the guard: ["a", "a"] (test_http_proxy)
    assert rig.calls_reaching_server() == 1
    second = answers[-1]
    assert _state(second) == "not_sent"
    assert "did not execute" in str(second)
    (held,) = [e for e in rig.audit() if e["event"] == "resend_held"]
    assert held["tool"] == "add_note" and held["earlier"] == "unknown"


def test_held_as_tool_error_reaches_the_client_as_a_tool_error(rig: _Rig, tmp_path: Path) -> None:
    rig.server()
    rig.faults("lost_response")
    rig.relay("--effects", _effects(tmp_path), "--hold-resends", "60", "--held-as", "tool-error")
    held = _naive(rig.relay_url)[-1]
    assert held.is_error is True  # a result, not an exception from the client
    assert "did not execute" in held.content[0].text
    assert held.meta["io.stateguard/executionState"] == "not_sent"
    assert rig.notes() == ["a"] and rig.calls_reaching_server() == 1


def test_a_different_write_and_a_write_after_the_window_go_through(
    rig: _Rig, tmp_path: Path
) -> None:
    rig.server()
    rig.faults("none")
    rig.relay("--effects", _effects(tmp_path), "--hold-resends", "1")
    assert _ok(_session(rig.relay_url, _add_note("a")))
    assert _ok(_session(rig.relay_url, _add_note("b")))  # other arguments
    held = _session(rig.relay_url, _add_note("a"), survive=True)
    assert _state(held) == "not_sent"
    time.sleep(1.3)
    assert _ok(_session(rig.relay_url, _add_note("a")))  # past the window
    assert rig.notes() == ["a", "b", "a"]


@pytest.mark.parametrize("json_answers", [False, True])
def test_an_answer_that_hides_a_lost_reply_says_so(
    rig: _Rig, tmp_path: Path, json_answers: bool
) -> None:
    rig.server(json=json_answers)
    rig.faults("none")
    rig.relay("--effects", _effects(tmp_path), "--hold-resends", "60")
    answer = _session(rig.relay_url, _add_note("hang up"))
    said, added = (item.text for item in answer.content)
    assert said == "Error: socket hang up"
    assert "leaves open whether add_note ran" in added
    held = _session(rig.relay_url, _add_note("hang up"), survive=True)
    assert _state(held) == "not_sent"
    assert "with an error that leaves open whether it ran" in str(held)
    assert len(_session(rig.relay_url, _add_note("b")).content) == 1
    assert rig.notes() == ["hang up", "b"]


def test_shadow_mode_leaves_such_an_answer_as_it_is(rig: _Rig, tmp_path: Path) -> None:
    rig.server()
    rig.faults("none")
    rig.relay("--shadow", "--effects", _effects(tmp_path), "--hold-resends", "60")
    assert len(_session(rig.relay_url, _add_note("hang up")).content) == 1


def test_shadow_mode_only_logs(rig: _Rig, tmp_path: Path) -> None:
    rig.server()
    rig.faults("none")
    rig.relay("--shadow", "--effects", _effects(tmp_path), "--hold-resends", "60")
    assert _ok(_session(rig.relay_url, _add_note()))
    assert _ok(_session(rig.relay_url, _add_note()))
    assert rig.notes() == ["a", "a"]
    assert "resend_would_hold" in rig.events() and "resend_held" not in rig.events()


def test_the_flag_needs_a_declared_non_idempotent_tool(tmp_path: Path) -> None:
    (tmp_path / "e.json").write_text(json.dumps({"tools": [{"name": "x", "effect": "read_only"}]}))
    out = subprocess.run(
        [sys.executable, str(RELAY), "--hold-resends", "60", "--effects",
         str(tmp_path / "e.json"), "--", "http://127.0.0.1:9/mcp"],
        capture_output=True, text=True, timeout=60,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
    )  # fmt: skip
    assert out.returncode != 0 and "non_idempotent" in out.stderr


def _kill_relay(rig: _Rig) -> None:
    relay = rig.procs.pop("relay")
    relay.kill()
    relay.wait(timeout=10)


@pytest.mark.parametrize("recorded", [False, True])
def test_a_repeat_after_the_relay_was_killed(rig: _Rig, tmp_path: Path, recorded: bool) -> None:
    flags = ["--effects", _effects(tmp_path), "--hold-resends", "60"]
    if recorded:
        flags += ["--hold-record", str(tmp_path / "hold.db")]
    rig.server()
    rig.faults("lost_response")
    rig.relay(*flags)
    assert not _ok(_session(rig.relay_url, _add_note(), survive=True))  # written, answer lost
    _kill_relay(rig)
    rig.relay(*flags)
    again = _session(rig.relay_url, _add_note(), survive=True)
    if not recorded:  # the limit without the file
        assert rig.notes() == ["a", "a"]
        return
    assert _state(again) == "not_sent" and rig.notes() == ["a"]
    (held,) = [e for e in rig.audit() if e["event"] == "resend_held"]
    assert held["earlier"] == "unknown" and held["other_relay"] is True
    assert "hold_record_failed" not in rig.events()


@pytest.fixture(params=["file", "shared"])
def record(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[str]:
    if request.param == "file":
        yield str(tmp_path / "hold.db")
        return
    with small_redis() as url:
        monkeypatch.setenv("STATEGUARD_MEMORY", url)
        yield "shared"


def test_two_relays_on_one_record_write_once(record: str, rig: _Rig, tmp_path: Path) -> None:
    flags = ["--effects", _effects(tmp_path), "--hold-resends", "60",
             "--hold-record", record]  # fmt: skip
    rig.server()
    rig.faults("lost_response")
    rig.relay(*flags)
    assert not _ok(_session(rig.relay_url, _add_note(), survive=True))
    rig.procs["first relay"] = rig.procs.pop("relay")  # it stays up, on its own port
    rig.relay_port = _port()
    rig.relay(*flags)
    assert _state(_session(rig.relay_url, _add_note(), survive=True)) == "not_sent"
    assert rig.notes() == ["a"]


@pytest.fixture
def shop(rig: _Rig, tmp_path: Path) -> Iterator[Any]:
    """A server without sessions behind the relay; ``shop.call`` is a client's call to it."""
    from tests.test_stateless import META, NEW, Shop  # noqa: PLC0415

    shop: Any = Shop()
    threading.Thread(target=shop.serve_forever, args=(0.05,), daemon=True).start()
    refund = {"name": "refund", "effect": "non_idempotent"}
    look = {"name": "look", "effect": "non_idempotent", "resend_key": "number"}
    effects = tmp_path / "effects.json"
    effects.write_text(json.dumps({"tools": [refund, look]}))
    rig.proxy_port = shop.server_address[1]
    rig.relay("--effects", str(effects), "--hold-resends", "60")
    ids = itertools.count(1)

    def call(name: str, arguments: dict[str, Any], **more: Any) -> dict[str, Any]:
        params = {"name": name, "arguments": arguments, "_meta": META, **more}
        message = {"jsonrpc": "2.0", "id": next(ids), "method": "tools/call", "params": params}
        headers = {"MCP-Protocol-Version": NEW, "Mcp-Method": "tools/call", "Mcp-Name": name}
        headers["Accept"] = "application/json, text/event-stream"
        answer = httpx2.post(rig.relay_url, json=message, headers=headers, timeout=20).text
        lines = [one[5:] for one in answer.splitlines() if one.startswith("data:")] or [answer]
        return dict(json.loads(lines[-1]))

    shop.call = call
    yield shop
    shop.shutdown()
    shop.server_close()


def test_a_write_that_asks_the_user_first_can_go_on(shop: Any) -> None:
    shop.faults = ["ask"]
    assert shop.call("refund", {})["result"]["resultType"] == "input_required" and shop.ran == []
    reply = {"ok": {"action": "accept", "content": {}}}
    assert shop.call("refund", {}, inputResponses=reply)["result"]["resultType"] == "complete"
    held = shop.call("refund", {}, inputResponses=reply)
    assert held["error"]["data"]["io.stateguard/executionState"] == "not_sent"
    assert shop.ran == ["refund"]


@pytest.mark.parametrize("form", ["", "plain"])
def test_a_repeat_with_a_key_of_its_own_is_told_which_one_was_used(shop: Any, form: str) -> None:
    shop.faults = ["lost", form, form]
    assert _unknown(shop.call("look", {"number": "R1"}))
    again = shop.call("look", {"number": "R2"})["result"]["content"]
    assert again[0]["text"] == "done 2" and '"R1", not "R2"' in again[1]["text"]
    assert len(shop.call("look", {"number": "R1"})["result"]["content"]) == 1  # nothing to tell


def _unknown(answer: dict[str, Any]) -> bool:
    return bool(answer["error"]["data"]["io.stateguard/executionState"] == "unknown")
