"""``ResendGuard``: which repeats of a declared non_idempotent call are held, and which are not."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from stateguard.adapters.mcp.hold_record import HoldRecord
from stateguard.adapters.mcp.ledger import InvocationLedger
from stateguard.adapters.mcp.resend_guard import (
    Held,
    ResendGuard,
    first_answer,
    held_response,
    resend_ignore_paths,
    resend_keys,
    with_note,
)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def _setup(
    clock: Clock, ignore: tuple[str, ...] = (), window: float = 60.0
) -> tuple[ResendGuard, InvocationLedger]:
    return (
        ResendGuard({"refund": ignore}, window, clock=clock),
        InvocationLedger(clock=clock),
    )


REFUND = {"payment": "p1", "amount": 2000}


def test_a_repeat_while_the_first_is_still_running_is_held(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    first = ledger.received(1, "tools/call", "refund")
    assert guard.claim("refund", REFUND, first) is None
    ledger.sent(1)
    held = guard.claim("refund", dict(REFUND), ledger.received(2, "tools/call", "refund"))
    assert held is not None and held.earlier_id == 1 and held.earlier == "running"
    assert "did not execute" in held.message() and "still running" in held.message()


def test_a_repeat_after_an_answer_is_held_within_the_window_and_sent_after(clock: Clock) -> None:
    guard, ledger = _setup(clock, window=30.0)
    guard.claim("refund", REFUND, ledger.received(1, "tools/call", "refund"))
    ledger.sent(1)
    ledger.response(1, is_error=True)  # a "failed" answer may hide a refund that went through
    clock.now += 10
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call", "refund"))
    assert held is not None and held.earlier == "answered" and held.ended_ago == 10
    clock.now += 25  # 35 s after the answer: past the window
    assert guard.claim("refund", REFUND, ledger.received(3, "tools/call", "refund")) is None


def test_a_repeat_after_an_unknown_outcome_is_held(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    guard.claim("refund", REFUND, ledger.received(1, "tools/call", "refund"))
    ledger.sent(1)
    ledger.unknown(1, "deadline")
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call", "refund"))
    assert held is not None and held.earlier == "unknown"


def test_an_earlier_call_that_never_ran_holds_nothing(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    guard.claim("refund", REFUND, ledger.received(1, "tools/call", "refund"))
    assert ledger.answered_locally(1)  # refused or not sent by the relay
    assert guard.claim("refund", REFUND, ledger.received(2, "tools/call", "refund")) is None


def test_different_arguments_and_other_tools_are_not_held(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    guard.claim("refund", REFUND, ledger.received(1, "tools/call", "refund"))
    ledger.sent(1)
    other = {**REFUND, "amount": 1000}
    assert guard.claim("refund", other, ledger.received(2, "tools/call", "refund")) is None
    assert guard.claim("lookup", REFUND, ledger.received(3, "tools/call", "lookup")) is None
    assert not guard.guards("lookup")


def test_argument_order_does_not_matter(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    guard.claim("refund", {"a": 1, "b": {"x": 1, "y": 2}}, ledger.received(1, "tools/call"))
    ledger.sent(1)
    again = {"b": {"y": 2, "x": 1}, "a": 1}
    assert guard.claim("refund", again, ledger.received(2, "tools/call")) is not None


def test_an_ignored_path_is_left_out_of_the_comparison(clock: Clock) -> None:
    guard, ledger = _setup(clock, ignore=("request.idempotency_key",))
    first = {"request": {"idempotency_key": "k-1", "payment_id": "p1", "amount": 2000}}
    guard.claim("refund", first, ledger.received(1, "tools/call"))
    ledger.sent(1)
    new_key = {"request": {"idempotency_key": "k-2", "payment_id": "p1", "amount": 2000}}
    assert guard.claim("refund", new_key, ledger.received(2, "tools/call")) is not None
    other = {"request": {"idempotency_key": "k-3", "payment_id": "p2", "amount": 2000}}
    assert guard.claim("refund", other, ledger.received(3, "tools/call")) is None


def test_a_held_call_is_not_recorded_so_it_never_extends_the_hold(clock: Clock) -> None:
    guard, ledger = _setup(clock, window=30.0)
    guard.claim("refund", REFUND, ledger.received(1, "tools/call"))
    ledger.sent(1)
    ledger.response(1, is_error=False)
    clock.now += 20
    assert guard.claim("refund", REFUND, ledger.received(2, "tools/call")) is not None
    assert ledger.answered_locally(2)
    clock.now += 15  # 35 s after the first answer, 15 s after the held one
    assert guard.claim("refund", REFUND, ledger.received(3, "tools/call")) is None


def test_the_window_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        ResendGuard({"refund": ()}, 0)


def test_ignore_paths_are_read_from_the_effects_file(tmp_path: Path) -> None:
    path = tmp_path / "effects.json"
    path.write_text(
        json.dumps(
            {
                "tools": [
                    {
                        "name": "make_api_request",
                        "effect": "non_idempotent",
                        "resend_ignore": ["request.idempotency_key"],
                    },
                    {"name": "refund_payment", "effect": "non_idempotent"},
                ]
            }
        )
    )
    assert resend_ignore_paths(path) == {"make_api_request": ("request.idempotency_key",)}
    path.write_text(json.dumps({"tools": [{"name": "x", "resend_ignore": "oops"}]}))
    with pytest.raises(ValueError, match="resend_ignore"):
        resend_ignore_paths(path)


def test_a_call_the_client_cancelled_holds_for_the_window_from_the_cancel(clock: Clock) -> None:
    guard, ledger = _setup(clock, window=30.0)
    first = ledger.received(1, "tools/call", "refund")
    guard.claim("refund", REFUND, first)
    ledger.sent(1)  # its answer never arrives
    clock.now += 100
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call"))
    assert held is not None and held.earlier == "running"  # uncancelled: held however long
    assert guard.client_cancelled(first)
    clock.now += 10
    held = guard.claim("refund", REFUND, ledger.received(3, "tools/call"))
    assert held is not None and held.earlier == "cancelled" and held.ended_ago == 10
    assert "cancelled by the client" in held.message()
    clock.now += 25  # 35 s after the cancel
    assert guard.claim("refund", REFUND, ledger.received(4, "tools/call")) is None


def test_a_cancel_of_an_unguarded_or_failed_call_changes_nothing(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    assert not guard.client_cancelled(None)
    assert not guard.client_cancelled(ledger.received(9, "tools/call", "lookup"))  # never claimed
    first = ledger.received(1, "tools/call", "refund")
    guard.claim("refund", REFUND, first)
    ledger.sent(1)
    ledger.response(1, is_error=True)
    assert not guard.client_cancelled(first)  # it says that it failed: nothing is unknown
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call"))
    assert held is not None and held.earlier == "answered"


# -- a client that gives up on a call which then succeeds ----------------------------------------

DONE = {"id": 1, "result": {"content": [{"type": "text", "text": "refund rf_1"}], "isError": False}}


def _hinted(clock: Clock) -> tuple[ResendGuard, InvocationLedger]:
    guard = ResendGuard({}, 60.0, clock=clock, hinted=lambda tool: True)
    return guard, InvocationLedger(clock=clock)


def _given_up_then_answered(
    guard: ResendGuard, ledger: InvocationLedger, answer: dict[str, Any] = DONE
) -> None:
    first = ledger.received(1, "tools/call", "refund")
    assert guard.claim("refund", REFUND, first) is None
    ledger.sent(1)
    assert guard.client_cancelled(first)
    guard.answered_late(first, answer)
    ledger.response(1, is_error=False)


def test_a_repeat_gets_the_answer_that_came_too_late(clock: Clock) -> None:
    guard, ledger = _hinted(clock)
    _given_up_then_answered(guard, ledger)
    clock.now += 3
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call"))
    assert held is not None and held.earlier == "late"
    given = first_answer({"id": 2}, held)
    assert given is not None and given["id"] == 2 and given["result"]["isError"] is False
    said = [part["text"] for part in given["result"]["content"]]
    assert said[0] == "refund rf_1"
    assert "earlier, identical call to refund (request 1). It came 3 s ago" in said[1]
    # The client knows now: the same refund again is one it means.
    assert guard.claim("refund", REFUND, ledger.received(3, "tools/call")) is None


def test_an_answer_that_missed_the_client_twice_is_given_again(clock: Clock) -> None:
    guard, ledger = _hinted(clock)
    _given_up_then_answered(guard, ledger)
    second = ledger.received(2, "tools/call")
    assert guard.claim("refund", REFUND, second) is not None
    ledger.answered_locally(2)
    assert guard.client_cancelled(second)
    held = guard.claim("refund", REFUND, ledger.received(3, "tools/call"))
    assert held is not None and held.earlier == "late" and held.answer == DONE


def test_an_answer_too_large_to_keep_leaves_the_repeat_held(clock: Clock) -> None:
    guard, ledger = _hinted(clock)
    large = {"id": 1, "result": {"content": [{"type": "text", "text": "x" * 300_000}]}}
    _given_up_then_answered(guard, ledger, large)
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call"))
    assert held is not None and held.earlier == "late" and first_answer({"id": 2}, held) is None
    assert "after the client had given up on it" in held.message()


def test_a_cancel_that_crossed_the_answer_holds_the_repeat(clock: Clock) -> None:
    guard, ledger = _hinted(clock)
    first = ledger.received(1, "tools/call", "refund")
    guard.claim("refund", REFUND, first)
    ledger.sent(1)
    ledger.response(1, is_error=False)
    for other in range(300):  # enough other calls that old ones are cleared away
        guard.claim("refund", {"payment": f"q{other}"}, ledger.received(f"q{other}", "tools/call"))
    assert guard.client_cancelled(first)
    held = guard.claim("refund", REFUND, ledger.received(2, "tools/call"))
    assert held is not None and held.earlier == "late"


def test_a_keyed_repeat_of_a_call_answered_too_late_carries_its_key(clock: Clock) -> None:
    guard, ledger = _keyed(clock)
    first = ledger.received(1, "tools/call", "refund")
    sent, _ = guard.claim_keyed("refund", REFUND, first)
    ledger.sent(1)
    assert guard.client_cancelled(first)
    guard.answered_late(first, DONE)
    ledger.response(1, is_error=False)
    again, repeat = guard.claim_keyed("refund", REFUND, ledger.received(2, "tools/call"))
    assert repeat is not None and repeat.earlier == "late"
    assert again["idempotency_key"] == sent["idempotency_key"]


# -- keyed tools: a repeat is sent with the earlier call's provider key, never held -------------


def _keyed(clock: Clock, window: float = 60.0) -> tuple[ResendGuard, InvocationLedger]:
    return (
        ResendGuard({"refund": ()}, window, clock=clock, keys={"refund": "idempotency_key"}),
        InvocationLedger(clock=clock),
    )


def test_a_first_keyed_call_gets_a_minted_key_or_keeps_the_clients(clock: Clock) -> None:
    guard, ledger = _keyed(clock)
    assert guard.keyed("refund") and not guard.keyed("lookup")
    sent, repeat = guard.claim_keyed("refund", REFUND, ledger.received(1, "tools/call"))
    assert repeat is None and uuid.UUID(sent["idempotency_key"]).version == 4
    assert {k: v for k, v in sent.items() if k != "idempotency_key"} == REFUND
    own = {**REFUND, "payment": "p2", "idempotency_key": "client-k"}
    sent, _ = guard.claim_keyed("refund", own, ledger.received(2, "tools/call"))
    assert sent == own  # the client's own key is kept


def test_a_keyed_repeat_carries_the_earlier_key_whatever_key_it_brought(clock: Clock) -> None:
    guard, ledger = _keyed(clock)
    first, _ = guard.claim_keyed("refund", REFUND, ledger.received(1, "tools/call"))
    ledger.sent(1)
    ledger.unknown(1, "transport_lost")
    again, repeat = guard.claim_keyed(
        "refund", {**REFUND, "idempotency_key": "a-new-one"}, ledger.received(2, "tools/call")
    )
    assert again["idempotency_key"] == first["idempotency_key"]
    assert repeat is not None and repeat.earlier_id == 1 and repeat.earlier == "unknown"
    used = first["idempotency_key"]
    assert repeat.replaced == ("idempotency_key", "a-new-one", used)
    assert repeat.to_dict()["replaced"] == "idempotency_key"  # the names, not the values
    answer = {"id": 2, "result": {"content": [{"type": "text", "text": "done"}], "isError": False}}
    noted = with_note(answer, repeat)["result"]["content"]
    assert noted[0]["text"] == "done" and used in noted[1]["text"] and len(noted) == 2
    refused: dict[str, Any] = {"id": 2, "error": {"code": -32602, "message": "no"}}
    assert with_note(refused, repeat) == refused
    _, repeat = guard.claim_keyed("refund", REFUND, ledger.received(4, "tools/call"))
    assert repeat is not None and repeat.replaced is None  # it gave none: nothing to tell
    assert with_note(answer, repeat) == answer
    other, repeat = guard.claim_keyed(
        "refund", {**REFUND, "amount": 1}, ledger.received(3, "tools/call")
    )
    assert repeat is None and other["idempotency_key"] != first["idempotency_key"]


def test_a_keyed_call_after_the_window_gets_a_new_key(clock: Clock) -> None:
    guard, ledger = _keyed(clock, window=30.0)
    first, _ = guard.claim_keyed("refund", REFUND, ledger.received(1, "tools/call"))
    ledger.sent(1)
    ledger.response(1, is_error=False)
    clock.now += 31
    later, repeat = guard.claim_keyed("refund", REFUND, ledger.received(2, "tools/call"))
    assert repeat is None and later["idempotency_key"] != first["idempotency_key"]


def _once(clock: Clock, tools: dict[str, Any] | None = None, **more: Any) -> ResendGuard:
    guard = ResendGuard(tools or {}, 60.0, clock=clock, hinted=lambda _: True, **more)
    guard.promised = lambda _, arguments: ["id"] if "id" in arguments else []
    return guard


def test_a_repeat_with_an_id_that_is_done_once_goes_through(clock: Clock) -> None:
    guard, ledger = _once(clock), InvocationLedger(clock=clock)
    first = ledger.received(1, "tools/call", "refund")
    assert guard.claim("refund", {**REFUND, "id": "a"}, first) is None
    assert first.same_id == "id"  # so that a lost answer can say what to do
    ledger.sent(1)
    for n in (2, 3):
        again = guard.claim(
            "refund", {**REFUND, "id": "a"}, ledger.received(n, "tools/call", "refund")
        )
        assert again is not None and again.same_id == "id"
        ledger.sent(n)
    other = guard.claim("refund", REFUND, ledger.received(4, "tools/call", "refund"))
    assert other is None  # without the id it is not the same call


def test_an_operators_declaration_is_stronger_than_the_tools_promise(clock: Clock) -> None:
    guard, ledger = _once(clock, {"refund": ()}), InvocationLedger(clock=clock)
    for n, goes in ((1, True), (2, False)):
        call = ledger.received(n, "tools/call", "refund")
        held = guard.claim("refund", {**REFUND, "id": "a"}, call)
        assert (held is None) is goes
        assert held is None or held.same_id is None
        ledger.sent(n)


@pytest.mark.parametrize(("aside", "goes"), [({"why": "1"}, True), ({"id": "b"}, False)])
def test_in_other_words_the_id_has_to_be_the_same(
    clock: Clock, aside: dict[str, str], goes: bool
) -> None:
    guard, ledger = _once(clock), InvocationLedger(clock=clock)
    guard.near = lambda _, arguments: (
        str(arguments["payment"]),
        {k: str(v) for k, v in arguments.items() if k in ("id", "why")},
    )
    first = {**REFUND, "id": "a", "why": "0"}
    guard.claim("refund", first, ledger.received(1, "tools/call", "refund"))
    ledger.sent(1)
    held = guard.claim("refund", {**first, **aside}, ledger.received(2, "tools/call", "refund"))
    assert held is not None
    assert (held.same_id == "id") is goes


def test_resend_keys_are_read_from_the_effects_file(tmp_path: Path) -> None:
    path = tmp_path / "effects.json"
    path.write_text(json.dumps({"tools": [
        {"name": "issue_refund", "effect": "non_idempotent", "resend_key": "idempotency_key"},
        {"name": "other", "effect": "non_idempotent"}]}))  # fmt: skip
    assert resend_keys(path) == {"issue_refund": "idempotency_key"}
    path.write_text(json.dumps({"tools": [{"name": "x", "resend_key": ""}]}))
    with pytest.raises(ValueError, match="resend_key"):
        resend_keys(path)


HELD = Held("refund", 7, "unknown", 2.0, 60.0)
META_VERSION = "io.modelcontextprotocol/protocolVersion"


def _answer(params: Any, held_as: str = "tool-error") -> dict[str, Any]:
    message = {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": params}
    return held_response(message, HELD, code=-32000, state_key="state", held_as=held_as)


def test_a_held_call_is_a_protocol_error_by_default() -> None:
    message = {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "refund"}}
    assert held_response(message, HELD, code=-32000, state_key="state") == {
        "jsonrpc": "2.0",
        "id": 8,
        "error": {
            "code": -32000,
            "message": HELD.message(),
            "data": {"state": "not_sent", "io.stateguard/heldFor": 7},
        },
    }


@pytest.mark.parametrize(
    ("version", "result_type"),
    [(None, None), ("2025-11-25", None), ("2026-07-28", "complete"), (3, None)],
)
def test_a_held_tool_error_fits_the_revision_the_call_declares(
    version: Any, result_type: str | None
) -> None:
    result = _answer({"name": "refund", "_meta": {META_VERSION: version}})["result"]
    assert result["isError"] is True and result["content"][0]["text"] == HELD.message()
    assert result["_meta"] == {"state": "not_sent", "io.stateguard/heldFor": 7}
    assert result.get("resultType") == result_type


@pytest.mark.parametrize("params", [None, [], {"name": "refund", "_meta": "x"}])
def test_a_held_tool_error_survives_odd_params(params: Any) -> None:
    assert _answer(params)["result"]["isError"] is True


def test_a_call_that_asked_the_user_is_continued_and_then_counts(clock: Clock) -> None:
    guard, ledger = _setup(clock)
    assert guard.claim("refund", REFUND, ledger.received(1, "tools/call", "refund")) is None
    ledger.sent(1)
    ledger.response(1, is_error=False, asked=True)
    assert guard.claim("refund", REFUND, ledger.received(2, "tools/call", "refund")) is None
    ledger.sent(2)
    held = guard.claim("refund", REFUND, ledger.received(3, "tools/call", "refund"))
    assert held is not None and held.earlier_id == 2 and held.earlier == "running"
    ledger.response(2, is_error=False)
    held = guard.claim("refund", REFUND, ledger.received(4, "tools/call", "refund"))
    assert held is not None and held.earlier_id == 2 and held.earlier == "answered"


def test_a_keyed_call_that_asked_the_user_goes_on_with_its_key(clock: Clock) -> None:
    guard = ResendGuard({"refund": ()}, 60.0, clock=clock, keys={"refund": "key"})
    ledger = InvocationLedger(clock=clock)
    first, repeat = guard.claim_keyed("refund", REFUND, ledger.received(1, "tools/call", "refund"))
    ledger.sent(1)
    ledger.response(1, is_error=False, asked=True)
    assert repeat is None
    second = guard.claim_keyed("refund", REFUND, ledger.received(2, "tools/call", "refund"))
    assert second == (first, None)  # the same call, not a repeat of it
    third, repeat = guard.claim_keyed("refund", REFUND, ledger.received(3, "tools/call", "refund"))
    assert third == first and repeat is not None and repeat.earlier_id == 2


def test_a_recorded_call_that_asked_the_user_is_not_kept(clock: Clock, tmp_path: Path) -> None:
    guard = ResendGuard({"refund": ()}, 60.0, record=HoldRecord(tmp_path / "calls.db", 60.0))
    other = ResendGuard({"refund": ()}, 60.0, record=HoldRecord(tmp_path / "calls.db", 60.0))
    ledger = InvocationLedger()
    assert guard.claim("refund", REFUND, ledger.received(1, "tools/call", "refund")) is None
    ledger.sent(1)
    ledger.response(1, is_error=False, asked=True)
    assert other.claim("refund", REFUND, ledger.received(2, "tools/call", "refund")) is None
    assert guard.claim("refund", REFUND, ledger.received(3, "tools/call", "refund")) is not None


def _many(guard: ResendGuard, ledger: InvocationLedger, first: int, count: int) -> None:
    for number in range(first, first + count):
        guard.claim("refund", {"n": number}, ledger.received(number, "tools/call", "refund"))
        ledger.sent(number)
        ledger.response(number, is_error=False)


def test_calls_that_are_never_repeated_are_forgotten_once_they_no_longer_count(
    clock: Clock,
) -> None:
    guard, ledger = _setup(clock, window=30.0)
    _many(guard, ledger, 1, 1000)
    assert len(guard._seen) == 1000  # all of them still hold a repeat
    clock.now += 31
    _many(guard, ledger, 1001, 1500)
    assert len(guard._seen) <= 1500


def test_what_may_have_run_outlives_the_sweep(clock: Clock) -> None:
    guard, ledger = _setup(clock, window=30.0)
    running = {"payment": "running"}
    guard.claim("refund", running, ledger.received("r", "tools/call", "refund"))
    ledger.sent("r")
    clock.now += 31
    guard.claim("refund", REFUND, ledger.received("u", "tools/call", "refund"))
    ledger.sent("u")
    ledger.unknown("u", "deadline")
    _many(guard, ledger, 1, 1000)
    for arguments, how in ((running, "running"), (REFUND, "unknown")):
        again = ledger.received(f"again {how}", "tools/call", "refund")
        held = guard.claim("refund", arguments, again)
        assert held is not None and held.earlier == how


def test_a_forgotten_call_takes_its_key_along_and_one_that_asks_the_user_keeps_it(
    clock: Clock,
) -> None:
    guard = ResendGuard({"refund": ()}, 30.0, clock=clock, keys={"refund": "key"})
    ledger = InvocationLedger(clock=clock)
    asking = ledger.received("asking", "tools/call", "refund")
    sent, _ = guard.claim_keyed("refund", REFUND, asking)
    ledger.sent("asking")
    ledger.response("asking", is_error=False, asked=True)
    for number in range(1000):
        clock.now += 1
        call = ledger.received(number, "tools/call", "refund")
        guard.claim_keyed("refund", {"n": number}, call)
        ledger.sent(number)
        ledger.response(number, is_error=False)
    assert len(guard._keys) == sum(len(calls) for _, calls in guard._seen.values()) < 300
    # The user has answered, and the client goes on with the first call: the same key.
    going_on, _ = guard.claim_keyed("refund", REFUND, ledger.received(-1, "tools/call", "refund"))
    assert going_on["key"] == sent["key"]
