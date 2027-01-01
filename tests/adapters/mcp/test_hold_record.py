"""``HoldRecord``: what one relay process let through, as the next one, or another, sees it."""

from __future__ import annotations

import contextlib
import sqlite3
import stat
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from stateguard.adapters.mcp.hold_record import HoldRecord, HoldRecordError
from stateguard.adapters.mcp.ledger import InvocationLedger
from stateguard.adapters.mcp.resend_guard import Held, ResendGuard
from stateguard.adapters.mcp.shared_record import SharedRecord
from tests.adapters.mcp.redis_for_tests import REAL, real_redis, small_redis

REFUND = {"payment": "p-secret-1", "amount": 2000}
WINDOW = 60.0


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


class Process:
    """One relay process: its guard and ledger, on a shared file. ``beat`` never comes on its own."""

    def __init__(self, path: Path | str, clock: Clock, **options: Any) -> None:
        self.record: HoldRecord | SharedRecord
        if isinstance(path, str):
            self.record = SharedRecord(path, WINDOW, server="shop", clock=clock, beat=5.0)
        else:
            self.record = HoldRecord(path, WINDOW, clock=clock, beat=5.0)
        self.guard = ResendGuard(
            {"refund": ("note",), "charge": ()}, WINDOW, clock=clock, record=self.record, **options
        )
        self.errors: list[Exception] = []
        self.guard.on_record_error = self.errors.append
        self.ledger = InvocationLedger(clock=clock)

    def call(self, ident: Any, arguments: Any = REFUND, tool: str = "refund") -> Held | None:
        held = self.guard.claim(tool, arguments, self.ledger.received(ident, "tools/call", tool))
        if held is None:
            self.ledger.sent(ident)
        else:
            self.ledger.answered_locally(ident)
        return held


Start = Callable[..., Process]


@pytest.fixture
def clock() -> Clock:
    return Clock()


KINDS = ["file", "small", pytest.param("real", marks=pytest.mark.skipif(not REAL, reason="none"))]


@pytest.fixture(params=KINDS)
def place(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Path | str]:
    """Where the record is: a file, or a Redis."""
    if request.param == "file":
        yield tmp_path / "hold.db"
    elif request.param == "small":
        with small_redis() as url:
            yield url
    else:
        with real_redis(tmp_path) as url:
            yield url


@contextlib.contextmanager
def _starting(place: Path | str, clock: Clock) -> Iterator[Start]:
    made: list[Process] = []

    def _start(**options: Any) -> Process:
        made.append(Process(place, clock, **options))
        return made[-1]

    yield _start
    for process in made:
        process.record.close()


@pytest.fixture
def start(place: Path | str, clock: Clock) -> Iterator[Start]:
    with _starting(place, clock) as _start:
        yield _start


@pytest.fixture
def start_file(tmp_path: Path, clock: Clock) -> Iterator[Start]:
    """For what is true of a file only."""
    with _starting(tmp_path / "hold.db", clock) as _start:
        yield _start


def _kept(process: Process) -> int:
    """How many calls the record has."""
    record = process.record
    if isinstance(record, SharedRecord):
        ((_, keys),) = record._redis(("SCAN", 0, "MATCH", "*:call:*", "COUNT", 9999))
        return len(keys)
    return int(record._db.execute("SELECT count(*) FROM calls").fetchone()[0])


def _rows(tmp_path: Path) -> list[tuple[Any, ...]]:
    db = sqlite3.connect(tmp_path / "hold.db")
    try:
        return db.execute("SELECT state, tool, provider_key FROM calls ORDER BY id").fetchall()
    finally:
        db.close()


def test_a_call_cut_off_by_a_crash_is_held_by_the_next_relay(start: Start, clock: Clock) -> None:
    assert start().call(3) is None  # and this process is never heard from again
    clock.now += 20
    held = start().call(3)
    assert held is not None and held.earlier == "interrupted" and held.other_relay
    assert held.ended_ago == pytest.approx(20)
    assert "before a restart" in held.message() and "did not execute" in held.message()
    clock.now += 41  # a window after it was last known to run
    assert start().call(4) is None


@pytest.mark.parametrize("end", ["answered", "unknown", "cancelled"])
def test_an_ended_call_is_held_for_the_rest_of_the_window(
    start: Start, clock: Clock, end: str
) -> None:
    first = start()
    first.call(1)
    clock.now += 30
    if end == "answered":
        first.ledger.response(1, is_error=True)
    elif end == "unknown":
        first.ledger.transport_closed()
    else:
        assert first.guard.client_cancelled(first.ledger.get(1))
    clock.now += 50  # past the window from the start, inside it from the end
    held = start().call(1)
    assert (
        held is not None and held.earlier == end and held.ended_ago == pytest.approx(50, abs=0.05)
    )
    clock.now += 11
    assert start().call(1) is None


def test_a_call_answered_after_the_client_gave_up_is_held_after_a_restart(
    start: Start, clock: Clock
) -> None:
    options = {"hinted": lambda tool: True}
    before = start(**options)
    for ident, given in ((1, False), (2, True)):
        arguments = {"order": ident}
        assert before.call(ident, arguments, "ship") is None
        invocation = before.ledger.get(ident)
        assert before.guard.client_cancelled(invocation)
        before.guard.answered_late(invocation, {"id": ident, "result": {"content": []}})
        before.ledger.response(ident, is_error=False)
        if given:  # this one got its answer with a repeat
            assert before.call("again", arguments, "ship") is not None
    clock.now += 1
    after = start(**options)
    held = after.call(3, {"order": 1}, "ship")
    assert held is not None and held.earlier == "cancelled" and held.other_relay
    assert after.call(4, {"order": 2}, "ship") is None
    assert before.errors == after.errors == []


def test_a_call_the_relay_never_sent_holds_nothing(start: Start) -> None:
    first = start()
    first.guard.claim("refund", REFUND, first.ledger.received(1, "tools/call", "refund"))
    assert _kept(first) == 1  # recorded before anything is sent
    first.ledger.answered_locally(1)
    assert _kept(first) == 0
    assert start().call(1) is None


def test_a_running_call_of_a_live_relay_is_held_however_long_it_takes(
    start: Start, clock: Clock
) -> None:
    first, second = start(), start()
    first.call(1)
    for _ in range(40):  # 200 s, more than three windows
        clock.now += 5
        first.record.refresh()
    held = second.call(1)
    assert held is not None and held.earlier == "running" and held.ended_ago is None
    assert "last reported" in held.message()


def test_a_held_call_is_not_recorded_so_it_never_extends_the_hold(
    start: Start, clock: Clock
) -> None:
    first = start()
    first.call(1)
    first.ledger.response(1, is_error=False)
    clock.now += 40
    assert start().call(2) is not None
    assert _kept(first) == 1
    clock.now += 21
    assert start().call(3) is None


def test_other_arguments_and_tools_go_through_and_ignored_paths_do_not_matter(
    start: Start,
) -> None:
    start().call(1, {**REFUND, "note": "try 1"})
    second = start()
    assert second.call(1, {**REFUND, "amount": 1}) is None
    assert second.call(2, REFUND, tool="charge") is None
    assert second.call(3, {**REFUND, "note": "try 2"}) is not None


def test_a_keyed_repeat_carries_the_key_from_before_the_restart(start: Start, clock: Clock) -> None:
    keys = {"charge": "key"}

    def claim(process: Process, ident: int, arguments: dict[str, Any]) -> tuple[Any, Any]:
        return process.guard.claim_keyed(
            "charge", arguments, process.ledger.received(ident, "tools/call", "charge")
        )

    sent, repeat = claim(start(keys=keys), 1, {"amount": 5})
    assert repeat is None and uuid.UUID(sent["key"]).version == 4
    clock.now += 30
    again, repeat = claim(start(keys=keys), 1, {"amount": 5, "key": "the client's new one"})
    assert again == sent and repeat.other_relay and repeat.earlier == "interrupted"
    clock.now += 40  # the second try counts too: past the first one's window, inside its own
    third, repeat = claim(start(keys=keys), 1, {"amount": 5})
    assert third == sent and repeat is not None
    clock.now += 61
    fresh, repeat = claim(start(keys=keys), 1, {"amount": 5})
    assert repeat is None and fresh["key"] != sent["key"]


def test_two_relays_at_once_let_an_identical_call_through_once(start: Start) -> None:
    for round_ in range(20):
        relays = [start() for _ in range(4)]
        gate = threading.Barrier(len(relays))
        held: list[Held | None] = []

        def go(
            relay: Process, gate: threading.Barrier = gate, held: list[Any] = held, n: int = round_
        ) -> None:
            gate.wait()
            held.append(relay.call(1, {"round": n}))

        threads = [threading.Thread(target=go, args=(relay,)) for relay in relays]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sum(one is None for one in held) == 1
        assert not any(relay.errors for relay in relays)


def test_the_background_refresh_keeps_a_running_call_alive(tmp_path: Path) -> None:
    # A row counts as interrupted after three beats without a refresh: longer than a disk may take.
    first = HoldRecord(tmp_path / "hold.db", 2.0, beat=0.6)
    second = HoldRecord(tmp_path / "hold.db", 2.0, beat=0.6)
    with first.transaction():
        row = first.add("f", "refund", 1)
    first.watch(row)
    time.sleep(2.4)
    with second.transaction():
        running = second.earlier("f")
    first.close()
    time.sleep(2.2)
    with second.transaction():
        gone = second.earlier("f")
    second.close()
    assert running is not None and running.state == "running"
    assert gone is None


def test_the_file_holds_no_arguments_and_only_its_owner_can_read_it(
    start_file: Start, tmp_path: Path
) -> None:
    start_file().call("request-1")
    for path in tmp_path.iterdir():
        assert b"p-secret-1" not in path.read_bytes()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_old_rows_are_deleted(start_file: Start, clock: Clock) -> None:
    start_file().call(1)
    clock.now += 25 * 3600
    last = start_file()
    last.call(2, {"other": True})
    assert _kept(last) == 1


def test_a_clock_set_back_does_not_lengthen_the_hold_past_a_window(
    start: Start, clock: Clock
) -> None:
    start().call(1)
    clock.now -= 3600
    held = start().call(1)
    assert held is not None and held.ended_ago in (None, 0.0)
    clock.now += 61
    assert start().call(1) is None


def test_a_file_that_fails_while_running_leaves_the_guard_working_in_memory(
    start_file: Start,
) -> None:
    relay = start_file()
    relay.record._db.execute("DROP TABLE calls")
    assert relay.call(1) is None
    assert relay.call(2) is not None  # from memory
    assert relay.errors and all(isinstance(e, sqlite3.Error) for e in relay.errors)


def test_a_file_that_is_something_else_is_refused_and_left_alone(tmp_path: Path) -> None:
    other = tmp_path / "app.db"
    db = sqlite3.connect(other)
    db.execute("CREATE TABLE orders (id)")
    db.commit()
    db.close()
    text = tmp_path / "notes.txt"
    text.write_text("not a database, and long enough to be read as a header " * 4)
    for path in (other, text):
        before = path.read_bytes()
        with pytest.raises(HoldRecordError):
            HoldRecord(path, WINDOW)
        assert path.read_bytes() == before
    with pytest.raises(HoldRecordError):
        HoldRecord(tmp_path / "no such directory" / "hold.db", WINDOW)
    HoldRecord(tmp_path / "hold.db", WINDOW).close()
    db = sqlite3.connect(tmp_path / "hold.db")
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(HoldRecordError, match="version 99"):
        HoldRecord(tmp_path / "hold.db", WINDOW)


# -- tools the operator declared nothing for ------------------------------------------------------


def _undeclared(process: Process, *, look_settles: bool, looked: bool = False) -> None:
    process.guard.hinted = lambda tool: tool == "pay"
    process.guard.look_settles = lambda _: look_settles
    process.guard.looked = lambda _: looked


@pytest.mark.parametrize(
    ("look_settles", "after", "held"),
    [(True, 3000.0, True), (True, 3700.0, False), (False, 50.0, True), (False, 70.0, False)],
)
def test_an_unknown_outcome_counts_longer_where_looking_settles_it(
    start: Start, clock: Clock, look_settles: bool, after: float, held: bool
) -> None:
    first, second = start(), start()
    for process in (first, second):
        _undeclared(process, look_settles=look_settles)
    assert first.call(1, tool="pay") is None
    first.ledger.transport_closed()
    clock.now += after
    assert (second.call(1, tool="pay") is not None) is held


def test_what_was_looked_at_holds_nothing_back_for_the_session_after_that(
    start: Start, clock: Clock
) -> None:
    first, second, third = start(), start(), start()
    assert first.call(1, tool="pay") is None  # nobody guards it yet
    for process in (first, second, third):
        _undeclared(process, look_settles=True)
    assert first.call(2, tool="pay") is None
    first.ledger.transport_closed()
    clock.now += 5
    assert second.call(1, tool="pay") is not None
    second.guard.looked = lambda _: True
    assert second.call(2, tool="pay") is None
    second.ledger.response(2, is_error=False)
    assert third.call(1, tool="pay") is None


def test_an_answer_under_a_key_settles_every_call_with_that_key(start: Start, clock: Clock) -> None:
    first, second, third = (start(keys={"charge": "key"}) for _ in range(3))
    for process in (first, second, third):
        process.guard.hinted = lambda tool: tool == "pay"
        process.guard.hinted_key = lambda _: "key"

    def pay(process: Process, ident: int) -> str:
        invocation = process.ledger.received(ident, "tools/call", "pay")
        sent, _ = process.guard.claim_keyed("pay", {"amount": 1}, invocation)
        process.ledger.sent(ident)
        return str(sent["key"])

    one = pay(first, 1)
    first.ledger.transport_closed()
    clock.now += 600
    assert pay(second, 1) == one
    second.ledger.response(1, is_error=False)
    clock.now += 600
    assert pay(third, 1) != one  # another payment, on purpose


def test_a_file_from_before_the_index_on_keys_gets_it_and_keeps_its_rows(tmp_path: Path) -> None:
    path = tmp_path / "calls.db"
    before = HoldRecord(path, WINDOW)
    with before.transaction():
        before.add("same", "refund", 1, "key-1")
    before.close()
    db = sqlite3.connect(path)
    db.execute("DROP INDEX calls_key")
    db.close()
    record = HoldRecord(path, WINDOW)
    db = sqlite3.connect(path)
    plan = "EXPLAIN QUERY PLAN UPDATE calls SET state = 'answered' WHERE provider_key = 'key-1'"
    assert "calls_key" in str(db.execute(plan).fetchall())
    with record.transaction():
        found = record.earlier("same", keyed=True)
    assert found is not None and found.provider_key == "key-1"
    record.close()
    db.close()
