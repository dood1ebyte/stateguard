"""``ResendGuard`` with ``near``: a call that is not identical, but does the same as an earlier one."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from stateguard.adapters.mcp import resend_guard
from stateguard.adapters.mcp.hold_record import _SCHEMA, APPLICATION_ID, VERSION, HoldRecord
from stateguard.adapters.mcp.ledger import InvocationLedger
from stateguard.adapters.mcp.resend_guard import Held, ResendGuard
from stateguard.near import same_action

WINDOW = 60.0


class Clock:
    now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


class Process:
    """One relay process. ``refund`` is declared, ``charge`` keyed, ``book`` only hinted."""

    def __init__(self, clock: Clock, path: Path | None = None) -> None:
        self.record = None if path is None else HoldRecord(path, WINDOW, clock=clock, beat=5.0)
        self.guard = ResendGuard(
            {"refund": ("note",), "charge": ()},
            WINDOW,
            clock=clock,
            keys={"charge": "key"},
            hinted=lambda tool: tool == "book",
            record=self.record,
        )
        self.guard.near = same_action
        self.errors: list[Exception] = []
        self.guard.on_record_error = self.errors.append
        self.ledger = InvocationLedger(clock=clock)

    def call(self, ident: int, tool: str = "refund", **more: Any) -> Held | None:
        arguments = {"order": "A-42", "amount": 30, **more}
        held = self.guard.claim(tool, arguments, self.ledger.received(ident, "tools/call", tool))
        if held is None:
            self.ledger.sent(ident)
        else:
            self.ledger.answered_locally(ident)
        return held

    def charge(self, ident: int, **more: Any) -> tuple[Any, Any]:
        arguments = {"order": "A-42", "amount": 30, **more}
        seen = self.ledger.received(ident, "tools/call", "charge")
        sent, keyed = self.guard.claim_keyed("charge", arguments, seen)
        self.ledger.sent(ident)
        return sent["key"], keyed


@pytest.mark.parametrize("tool", ["refund", "book"])
@pytest.mark.parametrize("state", ["running", "unknown", "cancelled"])
def test_a_repeat_with_a_new_key_is_held_while_nobody_knows(
    clock: Clock, tool: str, state: str
) -> None:
    relay = Process(clock)
    assert relay.call(1, tool, nonce="k1") is None
    if state == "unknown":
        relay.ledger.unknown(1, "lost")
    if state == "cancelled":
        relay.guard.client_cancelled(relay.ledger.get(1))
    clock.now += 5
    held = relay.call(2, tool, nonce="k2")
    assert held is not None
    assert (held.earlier, held.differs) == (state, ("nonce",))
    text = held.message()
    assert "does the same as an earlier one (request 1): apart from nonce, the two are" in text
    assert "This request did not execute." in text
    assert ("once the first is answered" if state == "running" else "again in 55 s") in text
    assert held.to_dict()["differs"] == ["nonce"]
    if state != "running":
        clock.now += WINDOW
        assert relay.call(3, tool, nonce="k3") is None


@pytest.mark.parametrize("tool", ["refund", "book"])
@pytest.mark.parametrize("failed", [True, False])
def test_once_the_first_is_answered_a_call_with_another_key_is_another_one(
    clock: Clock, tool: str, failed: bool
) -> None:
    relay = Process(clock)
    assert relay.call(1, tool, nonce="k1") is None
    relay.ledger.response(1, is_error=failed)
    assert relay.call(2, tool, nonce="k2") is None


def test_an_identical_repeat_of_a_declared_call_is_still_held_after_its_answer(
    clock: Clock,
) -> None:
    relay = Process(clock)
    assert relay.call(1, nonce="k1") is None
    relay.ledger.response(1, is_error=False)
    held = relay.call(2, nonce="k1")
    assert held is not None and held.differs is None
    assert "an identical call" in held.message()


def test_a_call_that_does_something_else_is_not_held(clock: Clock) -> None:
    relay = Process(clock)
    assert relay.call(1, nonce="k1") is None
    assert relay.call(2, nonce="k2", amount=31) is None
    assert relay.call(3, nonce="k3", order="A-43") is None
    assert relay.call(4, "book", nonce="k1") is None


def test_only_a_difference_in_writing_says_so(clock: Clock) -> None:
    relay = Process(clock)
    assert relay.call(1) is None
    held = relay.call(2, amount="30", extra=None)
    assert held is not None and held.differs == ()
    assert "the two are only written differently" in held.message()


def test_what_the_operator_sets_aside_is_set_aside_here_too(clock: Clock) -> None:
    relay = Process(clock)
    assert relay.call(1, nonce="k1", note="one") is None
    held = relay.call(2, nonce="k2", note="two")
    assert held is not None and held.differs == ("nonce",)


def test_a_look_ends_it_for_a_declared_tool_too(clock: Clock) -> None:
    relay = Process(clock)
    relay.guard.looked = lambda held: held.differs is not None
    assert relay.call(1, nonce="k1") is None
    relay.ledger.unknown(1, "lost")
    assert relay.call(2, nonce="k1") is not None  # identical: for the window, as declared
    assert relay.call(3, nonce="k2") is None


def test_an_answer_that_came_too_late_is_not_given_to_another_call(clock: Clock) -> None:
    relay = Process(clock)
    assert relay.call(1, "book", nonce="k1") is None
    first = relay.ledger.get(1)
    relay.guard.client_cancelled(first)
    relay.guard.answered_late(first, {"result": {"content": []}})
    relay.ledger.response(1, is_error=False)
    held = relay.call(2, "book", nonce="k2")
    assert held is not None and (held.earlier, held.answer) == ("late", None)
    held = relay.call(3, "book", nonce="k1")  # the one it belongs to still gets it
    assert held is not None and held.answer is not None


def test_a_held_call_holds_nothing_itself(clock: Clock) -> None:
    relay = Process(clock)
    assert relay.call(1, nonce="k1") is None
    assert relay.call(2, nonce="k2") is not None
    relay.ledger.response(1, is_error=False)
    assert relay.call(3, nonce="k3") is None


def test_a_keyed_repeat_in_other_words_goes_out_with_the_first_key(clock: Clock) -> None:
    relay = Process(clock)
    assert relay.charge(1, key="k1", reason="broken") == ("k1", None)
    relay.ledger.unknown(1, "lost")
    key, keyed = relay.charge(2, key="k2", reason="it arrived broken")
    assert key == "k1" and keyed is not None and keyed.earlier_id == 1
    relay.ledger.response(2, is_error=False)
    clock.now += WINDOW
    assert relay.charge(3, key="k3", reason="again") == ("k3", None)


def test_a_keyed_call_after_an_answer_keeps_its_own_key(clock: Clock) -> None:
    relay = Process(clock)
    relay.charge(1, key="k1", reason="broken")
    relay.ledger.response(1, is_error=False)
    assert relay.charge(2, key="k2", reason="broken again") == ("k2", None)


def test_calls_that_no_longer_count_are_forgotten(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(resend_guard, "SWEEP_FROM", 8)
    relay = Process(clock)
    relay.guard._sweep_at = 8
    for n in range(40):
        assert relay.call(n, order=f"o{n}", nonce="k") is None
        relay.ledger.response(n, is_error=False)
        clock.now += WINDOW + 1
    assert len(relay.guard._same) <= 9


# -- across relay processes ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("end", "earlier"),
    [
        (None, "interrupted"),
        (lambda relay: relay.ledger.unknown(1, "lost"), "unknown"),
        (lambda relay: relay.ledger.response(1, is_error=False), "answered"),
    ],
)
def test_a_restarted_job_that_signs_again_is_held(
    clock: Clock, tmp_path: Path, end: Callable[[Process], Any] | None, earlier: str
) -> None:
    first = Process(clock, tmp_path / "calls")
    assert first.call(1, nonce="k1") is None
    if end is not None:
        end(first)
    clock.now += 20
    second = Process(clock, tmp_path / "calls")
    held = second.call(7, nonce="k2")
    assert held is not None
    assert (held.earlier, held.other_relay, held.differs) == (earlier, True, ("nonce",))
    assert "in another session or before a restart" in held.message()
    assert second.call(8, nonce="k3", amount=31) is None
    assert not first.errors and not second.errors


def test_a_failed_call_of_another_session_holds_no_near_repeat(
    clock: Clock, tmp_path: Path
) -> None:
    first, second = (Process(clock, tmp_path / "calls") for _ in range(2))
    assert first.call(1, nonce="k1") is None
    first.ledger.response(1, is_error=True)
    assert second.call(7, nonce="k2") is None


def test_an_undeclared_call_that_another_session_saw_answered_holds_nothing(
    clock: Clock, tmp_path: Path
) -> None:
    first, second = (Process(clock, tmp_path / "calls") for _ in range(2))
    assert first.call(1, "book", nonce="k1") is None
    first.ledger.response(1, is_error=False)
    assert second.call(7, "book", nonce="k2") is None
    first.guard.repeats = second.guard.repeats = lambda _: True  # on record: does it again
    assert first.call(2, "book", nonce="k3", order="B") is None
    first.ledger.response(2, is_error=False)
    assert second.call(8, "book", nonce="k4", order="B") is not None


def test_a_look_settles_a_near_repeat_for_the_session_after_that_too(
    clock: Clock, tmp_path: Path
) -> None:
    first, second = (Process(clock, tmp_path / "calls") for _ in range(2))
    assert first.call(1, nonce="k1") is None
    first.ledger.unknown(1, "lost")
    second.guard.look_settles_near = lambda _: True
    clock.now += WINDOW * 5  # a look can end it, so it counts for longer
    assert second.call(7, nonce="k2") is not None
    second.guard.looked = lambda held: held.differs is not None
    assert second.call(8, nonce="k3") is None
    second.ledger.response(8, is_error=False)
    clock.now += WINDOW * 2
    assert Process(clock, tmp_path / "calls").call(1, nonce="k4") is None


def test_a_keyed_repeat_after_a_restart_gets_the_first_key(clock: Clock, tmp_path: Path) -> None:
    first = Process(clock, tmp_path / "calls")
    first.charge(1, key="k1", reason="broken")
    clock.now += 20
    key, keyed = Process(clock, tmp_path / "calls").charge(1, key="k2", reason="it broke")
    assert key == "k1" and keyed.other_relay


def test_a_file_from_before_gets_the_column_and_its_rows_still_count(
    clock: Clock, tmp_path: Path
) -> None:
    path = tmp_path / "calls"
    guard = Process(clock).guard
    with sqlite3.connect(path) as db:
        for statement in _SCHEMA:
            db.execute(statement)
        db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        db.execute(f"PRAGMA user_version = {VERSION}")
        digest = HoldRecord._digest(
            guard.fingerprint("refund", {"order": "A-42", "amount": 30, "nonce": "k1"})
        )
        row = "INSERT INTO calls (fingerprint, tool, request_id, owner, state, at) VALUES (?,?,?,?,?,?)"
        db.execute(row, (digest, "refund", "1", "old", "unknown", clock.now))
    db.close()
    relay = Process(clock, path)
    assert relay.call(7, nonce="k2") is None  # nobody noted what the old one does
    assert relay.call(8, nonce="k1") is not None
    with sqlite3.connect(path) as db:  # and an older StateGuard can go on writing to it
        db.execute(row, ("x", "refund", "1", "old", "unknown", clock.now))
    db.close()


@pytest.mark.parametrize("nonce", [None, "k2"])
def test_a_look_right_after_the_end_counts_on_a_slow_machine(nonce: str | None) -> None:
    """The time of the end is compared as it was, not worked out from how long ago it is."""

    class Slow(Clock):
        def __call__(self) -> float:
            self.now += 0.02  # every reading comes that much later than the last
            return self.now

    clock = Slow()
    relay = Process(clock)
    assert relay.call(1, "book", nonce="k1") is None
    relay.ledger.response(1, is_error=True, doubtful=True)
    asked = clock.now + 0.001
    ends: list[float | None] = []

    def looked(held: Held) -> bool:
        ends.append(held.ended_at)
        return held.ended_at is not None and asked > held.ended_at

    relay.guard.looked = looked
    assert relay.call(2, "book", nonce=nonce or "k1") is None
    assert ends == [asked - 0.001]
