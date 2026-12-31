"""
``--hold-resends``: a client's identical re-send of a declared non_idempotent call that may already
have run is answered "not sent" by the relay and never reaches the server.

The fake server counts the refunds it makes. ``refund`` answers after 0.5 s (so two calls can be in
flight together), ``lookup`` at once and is not declared. Synthetic fixtures, not traffic.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]

SERVER = textwrap.dedent(
    """
    import json, os, sys, threading, time
    log = open(os.environ["FAKE_LOG"], "a", buffering=1)
    lock = threading.Lock()
    def send(message):
        with lock:
            sys.stdout.write(json.dumps(message) + "\\n")
            sys.stdout.flush()
    TOOLS = [{"name": n, "inputSchema": {"type": "object"}}
             for n in ("refund", "lookup", "stuck", "charge")]
    charges = {}  # idempotency_key -> the answer: the provider runs a key once
    def refund(ident, args):
        log.write("refund %s\\n" % json.dumps(args, sort_keys=True))
        time.sleep(0.5)
        send({"jsonrpc": "2.0", "id": ident, "result": {
            "content": [{"type": "text", "text": "refunded"}], "isError": False}})
    for line in sys.stdin:
        msg = json.loads(line)
        ident, method = msg.get("id"), msg.get("method")
        if ident is None:
            continue
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": ident, "result": {"protocolVersion": "2025-06-18",
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            name, args = msg["params"]["name"], msg["params"].get("arguments") or {}
            if name == "refund":
                threading.Thread(target=refund, args=(ident, args)).start()
            elif name == "charge":
                key = args.get("idempotency_key")
                if key not in charges or key is None:
                    log.write("charge %s\\n" % json.dumps(args, sort_keys=True))
                    charges[key] = "charged #%d" % len(charges)
                send({"jsonrpc": "2.0", "id": ident, "result": {
                    "content": [{"type": "text", "text": charges[key]}], "isError": False}})
            elif name == "stuck":  # runs, and its answer never comes
                log.write("stuck %s\\n" % json.dumps(args, sort_keys=True))
            else:
                log.write("lookup\\n")
                send({"jsonrpc": "2.0", "id": ident, "result": {
                    "content": [{"type": "text", "text": "found"}], "isError": False}})
        else:
            send({"jsonrpc": "2.0", "id": ident, "result": {}})
    """
)

EFFECTS = {
    "tools": [
        {"name": "refund", "effect": "non_idempotent", "resend_ignore": ["key"]},
        {"name": "lookup", "effect": "read_only"},
        {"name": "stuck", "effect": "non_idempotent"},
        {"name": "charge", "effect": "non_idempotent", "resend_key": "idempotency_key"},
    ]
}


class Relay:
    def __init__(self, tmp: Path, *flags: str) -> None:
        (tmp / "server.py").write_text(SERVER)
        (tmp / "effects.json").write_text(json.dumps(EFFECTS))
        self.log = tmp / "server.log"
        self.audit = tmp / "audit.jsonl"
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "FAKE_LOG": str(self.log)}
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "stateguard", "relay", "stdio", "--audit", str(self.audit),
             "--effects", str(tmp / "effects.json"), *flags,
             "--", sys.executable, str(tmp / "server.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
        )  # fmt: skip
        self.answers: dict[Any, dict[str, Any]] = {}
        self.cond = threading.Condition()
        threading.Thread(target=self._read, daemon=True).start()
        self.send({"jsonrpc": "2.0", "id": "i", "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "t", "version": "0"}}})  # fmt: skip
        assert self.wait("i") is not None
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.send({"jsonrpc": "2.0", "id": "l", "method": "tools/list"})
        assert self.wait("l") is not None

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            message = json.loads(line)
            with self.cond:
                self.answers[message.get("id")] = message
                self.cond.notify_all()

    def send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message).encode() + b"\n")
        self.proc.stdin.flush()

    def call(self, ident: Any, tool: str, arguments: dict[str, Any]) -> None:
        self.send({"jsonrpc": "2.0", "id": ident, "method": "tools/call",
                   "params": {"name": tool, "arguments": arguments}})  # fmt: skip

    def wait(self, ident: Any, timeout: float = 20.0) -> dict[str, Any] | None:
        with self.cond:
            self.cond.wait_for(lambda: ident in self.answers, timeout=timeout)
            return self.answers.get(ident)

    def refunds(self) -> list[str]:
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [x for x in lines if x.startswith("refund ")]

    def events(self, name: str) -> list[dict[str, Any]]:
        lines = self.audit.read_text().splitlines() if self.audit.exists() else []
        return [e for e in map(json.loads, filter(None, lines)) if e.get("event") == name]

    def close(self) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()


REFUND = {"payment": "p1", "amount": 2000, "key": "k-1"}


def _ok(answer: dict[str, Any] | None) -> bool:
    return answer is not None and "result" in answer and answer["result"].get("isError") is False


def _held(answer: dict[str, Any] | None, earlier: Any) -> bool:
    if answer is None or "error" not in answer:
        return False
    data = answer["error"].get("data") or {}
    return (
        data.get("io.stateguard/executionState") == "not_sent"
        and data.get("io.stateguard/heldFor") == earlier
        and "did not execute" in answer["error"]["message"]
    )


def test_without_the_flag_both_identical_calls_run(tmp_path: Path) -> None:
    relay = Relay(tmp_path)
    try:
        relay.call(1, "refund", REFUND)
        relay.call(2, "refund", REFUND)
        assert _ok(relay.wait(1)) and _ok(relay.wait(2))
        assert len(relay.refunds()) == 2  # the fixture duplicates: the test is real
    finally:
        relay.close()


def test_two_identical_calls_at_once_run_once(tmp_path: Path) -> None:
    relay = Relay(tmp_path, "--hold-resends", "60")
    try:
        relay.call(1, "refund", REFUND)
        relay.call(2, "refund", REFUND)
        assert _held(relay.wait(2), 1)
        assert _ok(relay.wait(1))
        assert len(relay.refunds()) == 1
        (event,) = relay.events("resend_held")
        assert event["id"] == 2 and event["earlier_id"] == 1 and event["earlier"] == "running"
        (started,) = relay.events("relay_started")
        assert started["hold_resends"] == {
            "tools": ["charge", "refund", "stuck"],
            "window_s": 60.0,
            "held_as": "protocol-error",
        }
    finally:
        relay.close()


def test_a_resend_after_the_answer_and_one_with_a_new_key_are_held(tmp_path: Path) -> None:
    relay = Relay(tmp_path, "--hold-resends", "60")
    try:
        relay.call(1, "refund", REFUND)
        assert _ok(relay.wait(1))
        relay.call(2, "refund", REFUND)
        assert _held(relay.wait(2), 1)
        relay.call(3, "refund", {**REFUND, "key": "k-2"})  # "resend_ignore": ["key"]
        assert _held(relay.wait(3), 1)
        relay.call(4, "refund", {**REFUND, "payment": "p2"})  # a different refund
        assert _ok(relay.wait(4))
        relay.call(5, "lookup", {"payment": "p1"})
        relay.call(6, "lookup", {"payment": "p1"})  # not declared non_idempotent
        assert _ok(relay.wait(5)) and _ok(relay.wait(6))
        assert len(relay.refunds()) == 2
    finally:
        relay.close()


def test_held_as_tool_error_answers_with_a_tool_result(tmp_path: Path) -> None:
    relay = Relay(tmp_path, "--hold-resends", "60", "--held-as", "tool-error")
    try:
        relay.call(1, "refund", REFUND)
        relay.call(2, "refund", REFUND)
        held = relay.wait(2)
        assert held is not None and "error" not in held
        result = held["result"]
        assert result["isError"] is True and "did not execute" in result["content"][0]["text"]
        assert result["_meta"] == {
            "io.stateguard/executionState": "not_sent",
            "io.stateguard/heldFor": 1,
        }
        assert _ok(relay.wait(1))
        relay.call(3, "refund", REFUND)  # the held call itself holds nothing: still request 1
        third = relay.wait(3)
        assert third is not None and third["result"]["_meta"]["io.stateguard/heldFor"] == 1
        assert len(relay.refunds()) == 1
        assert [e["id"] for e in relay.events("resend_held")] == [2, 3]
        # The audit log counts them as not sent, as it does for the protocol error.
        for _ in range(200):  # an answer's line is written after the answer
            records = {e["id"]: e["resolution"] for e in relay.events("invocation")}
            if {1, 2, 3} <= records.keys():  # initialize and tools/list have lines too
                break
            time.sleep(0.1)
        assert (records[1], records[2], records[3]) == ("answered", "not_sent", "not_sent")
    finally:
        relay.close()


@pytest.mark.parametrize("transport", ["stdio", "http"])
def test_held_as_needs_hold_resends(transport: str) -> None:
    target = (
        ["--", sys.executable, "-c", "pass"]
        if transport == "stdio"
        else ["--upstream", "http://127.0.0.1:9/mcp"]
    )
    out = subprocess.run(
        [sys.executable, "-m", "stateguard", "relay", transport, "--held-as", "tool-error",
         *target],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )  # fmt: skip
    assert out.returncode != 0 and "--held-as needs --hold-resends" in out.stderr


def test_after_the_window_the_same_call_is_sent(tmp_path: Path) -> None:
    relay = Relay(tmp_path, "--hold-resends", "1")
    try:
        relay.call(1, "refund", REFUND)
        assert _ok(relay.wait(1))
        time.sleep(1.3)
        relay.call(2, "refund", REFUND)
        assert _ok(relay.wait(2))
        assert len(relay.refunds()) == 2
    finally:
        relay.close()


def test_shadow_mode_only_logs_what_it_would_hold(tmp_path: Path) -> None:
    relay = Relay(tmp_path, "--shadow", "--hold-resends", "60")
    try:
        relay.call(1, "refund", REFUND)
        relay.call(2, "refund", REFUND)
        assert _ok(relay.wait(1)) and _ok(relay.wait(2))
        assert len(relay.refunds()) == 2
        assert [e["id"] for e in relay.events("resend_would_hold")] == [2]
        assert relay.events("resend_held") == []
    finally:
        relay.close()


def test_the_flag_needs_a_declared_non_idempotent_tool(tmp_path: Path) -> None:
    (tmp_path / "e.json").write_text(json.dumps({"tools": [{"name": "x", "effect": "read_only"}]}))
    out = subprocess.run(
        [sys.executable, "-m", "stateguard", "relay", "stdio", "--hold-resends", "60",
         "--effects", str(tmp_path / "e.json"), "--", sys.executable, "-c", "pass"],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )  # fmt: skip
    assert out.returncode != 0 and "non_idempotent" in out.stderr


def test_a_call_with_no_answer_holds_until_cancelled_then_for_the_window(tmp_path: Path) -> None:
    relay = Relay(tmp_path, "--hold-resends", "1")
    try:
        relay.call(1, "stuck", REFUND)
        time.sleep(1.5)  # past the window: an uncancelled call with no answer still holds
        relay.call(2, "stuck", REFUND)
        assert _held(relay.wait(2), 1)
        relay.send({"jsonrpc": "2.0", "method": "notifications/cancelled",
                    "params": {"requestId": 1, "reason": "timed out"}})  # fmt: skip
        relay.call(3, "stuck", REFUND)  # within the window after the cancel
        third = relay.wait(3)
        assert _held(third, 1) and "cancelled by the client" in third["error"]["message"]
        time.sleep(1.3)
        relay.call(4, "stuck", REFUND)  # the window after the cancel has passed: sent
        time.sleep(0.5)
        log = relay.log.read_text().splitlines()
        assert len([x for x in log if x.startswith("stuck ")]) == 2
        assert [e["id"] for e in relay.events("resend_window_started")] == [1]
    finally:
        relay.close()


def test_a_keyed_repeat_goes_to_the_provider_with_the_first_key_and_runs_once(
    tmp_path: Path,
) -> None:
    relay = Relay(tmp_path, "--hold-resends", "60")
    try:
        relay.call(1, "charge", {"payment": "p1", "amount": 2000})  # no key: one is minted
        first = relay.wait(1)
        relay.call(2, "charge", {"payment": "p1", "amount": 2000})  # the client's retry
        second = relay.wait(2)
        relay.call(3, "charge", {"payment": "p2", "amount": 2000})  # another charge
        third = relay.wait(3)
        assert _ok(first) and _ok(second) and _ok(third)  # answered by the provider, not held
        text = [a["result"]["content"][0]["text"] for a in (first, second, third)]
        assert text[0] == text[1] != text[2]  # the retry got the first charge's answer
        charges = [x for x in relay.log.read_text().splitlines() if x.startswith("charge ")]
        assert len(charges) == 2  # p1 once, p2 once
        (keyed,) = relay.events("resend_keyed")
        assert keyed["id"] == 2 and keyed["earlier_id"] == 1
        assert relay.events("resend_held") == []
        assert all(len(a["result"]["content"]) == 1 for a in (first, second, third))
        # A repeat with a key of its own is told which one was used instead.
        relay.call(4, "charge", {"payment": "p1", "amount": 2000, "idempotency_key": "mine"})
        fourth = relay.wait(4)["result"]["content"]
        assert fourth[0]["text"] == text[0] and '"mine"' in fourth[1]["text"]
    finally:
        relay.close()


# -- --hold-record: the guard's calls outlive the relay ------------------------------------------


def _killed(relay: Relay) -> None:
    """The relay dies as in a crash or a power cut: no shutdown code runs."""
    relay.proc.kill()
    relay.proc.wait(timeout=20)


@pytest.mark.parametrize("recorded", [False, True])
def test_a_refund_repeated_after_the_relay_was_killed(tmp_path: Path, recorded: bool) -> None:
    flags = ["--hold-resends", "60"]
    if recorded:
        flags += ["--hold-record", str(tmp_path / "hold.db")]
    first = Relay(tmp_path, *flags)
    first.call(7, "refund", REFUND)
    assert _ok(first.wait(7))
    _killed(first)
    second = Relay(tmp_path, *flags)
    try:
        second.call(7, "refund", {**REFUND, "key": "k-2"})
        answer = second.wait(7)
        if not recorded:  # the limit without the file
            assert _ok(answer) and len(second.refunds()) == 2
            return
        assert _held(answer, 7) and "before a restart" in answer["error"]["message"]
        assert len(second.refunds()) == 1
        (event,) = second.events("resend_held")
        assert event["earlier"] == "answered" and event["other_relay"] is True
        second.call(8, "refund", {**REFUND, "amount": 1})  # another refund is not held
        assert _ok(second.wait(8))
        assert second.events("hold_record_failed") == []
    finally:
        second.close()


def test_a_call_cut_off_by_the_kill_is_held_and_a_keyed_one_gets_its_first_key(
    tmp_path: Path,
) -> None:
    flags = ["--hold-resends", "60", "--hold-record", str(tmp_path / "hold.db")]
    charge = {"payment": "p1", "amount": 2000}
    first = Relay(tmp_path, *flags)
    first.call(1, "charge", charge)
    assert _ok(first.wait(1))
    first.call(2, "stuck", REFUND)
    deadline = time.monotonic() + 20
    while "stuck " not in first.log.read_text() and time.monotonic() < deadline:
        time.sleep(0.02)
    _killed(first)
    second = Relay(tmp_path, *flags)
    try:
        second.call(1, "stuck", REFUND)
        assert _held(second.wait(1), 2)
        second.call(2, "charge", charge)
        assert _ok(second.wait(2))
        log = second.log.read_text().splitlines()
        assert len([x for x in log if x.startswith("stuck ")]) == 1
        # This fake provider keeps its keys in memory, so it ran again; a real one would not:
        # what counts is that both charges carried the same key.
        assert len({x for x in log if x.startswith("charge ")}) == 1
        assert second.events("resend_keyed")[0]["other_relay"] is True
    finally:
        second.close()


def test_shadow_mode_leaves_the_file_alone(tmp_path: Path) -> None:
    record = tmp_path / "hold.db"
    relay = Relay(tmp_path, "--shadow", "--hold-resends", "60", "--hold-record", str(record))
    try:
        relay.call(1, "charge", {"payment": "p1"})  # sent without a key: none may be recorded
        assert _ok(relay.wait(1))
        assert not record.exists()
    finally:
        relay.close()


@pytest.mark.parametrize("transport", ["stdio", "http"])
def test_hold_record_is_checked_at_the_start(tmp_path: Path, transport: str) -> None:
    (tmp_path / "effects.json").write_text(json.dumps(EFFECTS))
    (tmp_path / "notes.txt").write_text("not a database, and long enough to have a header" * 4)
    target = ["http://127.0.0.1:9/mcp"] if transport == "http" else ["--", sys.executable, "-c", ""]

    def run(*flags: str) -> str:
        out = subprocess.run(
            [sys.executable, "-m", "stateguard", "relay", transport, *flags,
             "--effects", str(tmp_path / "effects.json"), *target],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        )  # fmt: skip
        assert out.returncode == 2, out.stderr
        return out.stderr

    if transport == "http":
        pytest.importorskip("httpx2")
    assert "needs --hold-resends" in run("--hold-record", str(tmp_path / "hold.db"))
    notes = str(tmp_path / "notes.txt")
    assert "not a database" in run("--hold-resends", "60", "--hold-record", notes)
