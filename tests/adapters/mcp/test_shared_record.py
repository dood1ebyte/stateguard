"""``SharedRecord``: what a network and a Redis of somebody else's can do to the record."""

from __future__ import annotations

import io
import json
import os
import socket
import stat
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from stateguard import memory
from stateguard.adapters.mcp.hold_record import HoldRecord, HoldRecordError, TurnLostError
from stateguard.adapters.mcp.ledger import Invocation
from stateguard.adapters.mcp.resend_guard import ResendGuard
from stateguard.adapters.mcp.shared_record import (
    SharedRecord,
    SharedRecordError,
    look_around,
)
from tests.adapters.mcp.redis_for_tests import SmallRedis

WINDOW = 60.0


@pytest.fixture
def redis() -> Iterator[SmallRedis]:
    server = SmallRedis()
    yield server
    server.stop()


def _record(redis: SmallRedis, server: str = "shop", end: str = "") -> SharedRecord:
    return SharedRecord(redis.url + end, WINDOW, server=server, timeout=0.5, turn=0.4)


def _add(record: SharedRecord, what: str = "refund 1017", key: str | None = None) -> int:
    with record.transaction(what):
        row = record.add(what, "refund", 1, key)
    record.watch(row)
    return row


def _state(record: SharedRecord, what: str = "refund 1017", window: float = 3600) -> str | None:
    with record.transaction(what):
        found = record.earlier(what, window=window)
    return None if found is None else found.state


def test_servers_and_projects_do_not_see_each_other(redis: SmallRedis) -> None:
    first = _record(redis, end="/0?project=web")
    _add(first)
    assert _state(_record(redis, end="/0?project=web")) == "running"
    assert _state(_record(redis, end="/0?project=web", server="mail")) is None
    assert _state(_record(redis)) is None


def test_no_argument_is_stored_and_everything_goes_by_itself(redis: SmallRedis) -> None:
    _add(_record(redis), key="key-1")
    assert redis.data and "1017" not in json.dumps(redis.data)
    assert set(redis.data) == set(redis.ends)
    assert all(0 < end - time.time() <= 24 * 3600 for end in redis.ends.values())


def test_an_idle_connection_that_was_closed_is_made_again(redis: SmallRedis) -> None:
    record = _record(redis)
    redis.cut()
    row = _add(record)
    redis.cut()
    record.ended(row, "answered")
    assert _state(_record(redis)) == "answered"


def test_an_end_that_could_not_be_written_is_written_later(redis: SmallRedis) -> None:
    record, port = _record(redis), redis.server_address[1]
    row = _add(record)
    redis.stop()
    with pytest.raises(SharedRecordError):
        record.ended(row, "answered")
    again = SmallRedis(port)
    again.data, again.ends = redis.data, redis.ends
    try:
        deadline = time.monotonic() + 10
        while _state(_record(again)) != "answered" and time.monotonic() < deadline:
            record._redis._rest_until = 0.0
            time.sleep(0.05)
            record.refresh()
        assert _state(_record(again)) == "answered"
    finally:
        record.close()
        again.stop()


def test_a_redis_that_starts_empty_learns_the_running_calls_again(redis: SmallRedis) -> None:
    record = _record(redis)
    row = _add(record)
    redis.data.clear()
    redis.ends.clear()
    assert _state(_record(redis)) is None
    record.refresh()
    assert _state(_record(redis)) == "running"
    record.never_ran(row)
    assert _state(_record(redis)) is None


def test_one_that_does_not_even_refuse_is_waited_for_once() -> None:
    with socket.socket() as silent:  # takes connections, says nothing
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        url = f"redis://127.0.0.1:{silent.getsockname()[1]}"
        with pytest.raises(SharedRecordError, match="timed out"):
            SharedRecord(url, WINDOW, server="shop", timeout=0.2)


def test_after_a_wait_the_next_calls_do_not_wait(redis: SmallRedis) -> None:
    record = _record(redis)
    with redis.lock:  # it hangs
        with pytest.raises(SharedRecordError, match="timed out"):
            _add(record)
        began = time.monotonic()
        for _ in range(20):
            with pytest.raises(SharedRecordError, match="a moment ago"):
                _add(record)
        assert time.monotonic() - began < 0.5
    record._redis._rest_until = 0.0
    assert _state(_record(redis)) is None  # a call that could not be written is not half there
    _add(record)


def test_a_turn_that_took_too_long_writes_nothing(redis: SmallRedis) -> None:
    slow, other = _record(redis), _record(redis)
    with pytest.raises(SharedRecordError, match="too long"), slow.transaction("refund"):
        slow.add("refund", "refund", 1)
        for key in [k for k in redis.data if ":lock:" in k]:
            del redis.data[key]  # its time is over, and the next one has its turn
        with other.transaction("refund"):
            assert other.earlier("refund") is None
            row = other.add("refund", "refund", 2)
    other.ended(row, "answered")
    with slow.transaction("refund"):
        found = slow.earlier("refund")
    assert found is not None and found.request_id == 2
    assert not slow._mine


def _when_it_writes(record: SharedRecord, happens: Callable[[], None], *, before: bool) -> None:
    """The next time *record* writes what it noted, the connection breaks, and this *happens*."""
    redis = record._redis
    real = redis._exchange

    def exchange(commands: list[tuple[Any, ...]]) -> list[Any]:
        if not commands or commands[0] != ("MULTI",):
            return real(commands)
        redis._exchange = real  # type: ignore[method-assign]
        if not before:
            real(commands)
        happens()
        raise ConnectionResetError("cut")

    redis._exchange = exchange  # type: ignore[method-assign]


def test_a_connection_that_breaks_while_writing(redis: SmallRedis) -> None:
    """Whether the cut came before the Redis had it or after: the call is noted, and once."""
    for before in (True, False):
        what, record = f"refund {before}", _record(redis)
        _when_it_writes(record, lambda: None, before=before)
        _add(record, what)
        assert _state(_record(redis), what) == "running"
        assert sum(":call:" in key for key in redis.data) == 1 + (not before)


def test_a_connection_that_hangs_while_writing_until_another_had_its_turn(
    redis: SmallRedis,
) -> None:
    """What was decided before is not written over the other's call: the guard looks again."""
    slow, other = _record(redis), _record(redis)

    def turn_is_over() -> None:
        for key in [k for k in redis.data if ":lock:" in k]:
            del redis.data[key]
        _add(other)

    _when_it_writes(slow, turn_is_over, before=True)
    with pytest.raises(TurnLostError, match="too long"):
        _add(slow)
    assert not slow._mine
    assert sum(":call:" in key for key in redis.data) == 1
    assert _state(slow) == "running"


def test_the_guard_looks_again_when_its_turn_was_over(redis: SmallRedis) -> None:
    def guard() -> tuple[ResendGuard, SharedRecord]:
        record = _record(redis)
        return ResendGuard({"refund": ()}, WINDOW, record=record), record

    (slow, its_record), (other, _) = guard(), guard()
    failed: list[Exception] = []
    slow.on_record_error = failed.append

    def claim(one: ResendGuard, request: int) -> Any:
        call = Invocation(request_id=request, method="tools/call", tool="refund")
        return one._claim_recorded("refund 1017", "refund", call)

    def turn_is_over() -> None:
        for key in [k for k in redis.data if ":lock:" in k]:
            del redis.data[key]
        assert claim(other, 1) is None  # goes out

    _when_it_writes(its_record, turn_is_over, before=True)
    held = claim(slow, 2)
    assert held is not None and held[1].request_id == 1 and not failed


def test_a_relay_killed_in_its_turn_does_not_cost_the_next_one_the_record(
    redis: SmallRedis,
) -> None:
    _add(_record(redis))
    killed = _record(redis).transaction("refund 1017")
    killed.__enter__()
    began = time.monotonic()
    assert _state(_record(redis)) == "running"
    assert 0.1 < time.monotonic() - began < 0.9


def test_one_call_does_not_wait_for_a_different_one(redis: SmallRedis) -> None:
    first, second = (
        _record(redis),
        SharedRecord(redis.url, WINDOW, server="shop", timeout=0.1, turn=0.1),
    )
    with first.transaction("refund"):
        began = time.monotonic()
        with second.transaction("another"):
            pass
        assert time.monotonic() - began < 0.3
        for key in [k for k in redis.ends if ":lock:" in k]:
            redis.ends[key] += 60
        with (
            pytest.raises(SharedRecordError, match="another relay holds the lock"),
            second.transaction("refund"),
        ):
            pass


def test_the_background_refresh_says_a_failure_once(redis: SmallRedis) -> None:
    record = SharedRecord(redis.url, WINDOW, server="shop", timeout=0.2, beat=0.02)
    errors: list[Exception] = []
    told = threading.Event()
    record.on_error = lambda exc: (errors.append(exc), told.set())[0]
    _add(record)
    redis.stop()
    assert told.wait(5)
    time.sleep(0.3)
    record.close()
    assert len(errors) == 1


@pytest.mark.parametrize(
    "address",
    ["redis://", "redis://me:pa/ss#1@host:6379", "redis://me:pass#1@host", "redis://host/name"],
)
def test_an_address_that_is_wrong_is_not_repeated(address: str) -> None:
    with pytest.raises(HoldRecordError, match="address of the Redis is not valid") as error:
        SharedRecord(address, WINDOW, server="shop")
    assert "ss" not in str(error.value).replace("address", "").replace("password", "")


def test_a_password(redis: SmallRedis) -> None:
    redis.password = "a/b#c"
    at = redis.url.removeprefix("redis://")
    SharedRecord(f"redis://me:a%2Fb%23c@{at}", WINDOW, server="shop").close()
    SharedRecord(f"redis://:a%2Fb%23c@{at}/2", WINDOW, server="shop").close()
    for wrong in (redis.url, f"redis://:guess@{at}"):
        with pytest.raises(SharedRecordError, match="NOAUTH|WRONGPASS") as error:
            SharedRecord(wrong, WINDOW, server="shop")
        assert "guess" not in str(error.value)


def test_something_else_that_listens_there() -> None:
    with socket.create_server(("127.0.0.1", 0)) as other:

        def answer() -> None:
            for _ in range(2):
                taken, _ = other.accept()
                taken.recv(100)
                taken.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                taken.close()

        threading.Thread(target=answer, daemon=True).start()
        with pytest.raises(SharedRecordError, match="not an answer of a Redis"):
            SharedRecord(f"redis://127.0.0.1:{other.getsockname()[1]}", WINDOW, server="shop")


# -- stateguard.memory ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("here", "there"),
    [
        (["npx", "-y", "shop@1.2.3"], ["npx.cmd", "-y", "shop@1.3.0"]),
        (["/home/me/.venv/bin/python3.12", "/home/me/shop.py"], ["python", "/app/shop.py"]),
        (
            ["C:\\py\\python.exe", "C:\\work\\shop.py", "--fast"],
            ["python3", "/app/shop.py", "--fast"],
        ),
        (["https://shop.example/mcp"], ["https://shop.example/mcp"]),
    ],
)
def test_the_same_server_on_two_computers(here: list[str], there: list[str]) -> None:
    assert memory.same_server(here) == memory.same_server(there)


def test_different_servers_are_different() -> None:
    commands = (["npx", "shop"], ["npx", "mail"], ["npx", "shop", "--fast"], ["https://a.example"])
    assert len({memory.same_server(one) for one in commands}) == 4


def test_a_name_for_people_has_no_secret_in_it() -> None:
    name = memory.in_words(["npx", "-y", "--token=abc", "KEY=abc", "@shop/mcp@2.0.0", "abc"])
    assert name == "npx @shop/mcp"
    assert memory.in_words(["https://me:abc@shop.example/mcp?key=abc"]) == "shop.example"
    assert memory.in_words(["/usr/bin/python3", "/app/shop.py"]) == "python3 shop.py"


def test_a_place_is_a_file_or_a_redis(redis: SmallRedis, tmp_path: Path) -> None:
    file = memory.open_record(str(tmp_path / "calls.db"), WINDOW, ["shop"])
    assert isinstance(file, HoldRecord)
    file.close()
    shared = memory.open_record(redis.url, WINDOW, ["shop"])
    assert isinstance(shared, SharedRecord)
    shared.close()
    with pytest.raises(HoldRecordError, match="a file or a redis"):
        memory.open_record("postgres://me:secret@host/db", WINDOW, ["shop"])


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv(memory.VARIABLE, raising=False)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    return tmp_path


def test_the_address_is_kept_for_this_computer(
    redis: SmallRedis,
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert memory.address() is None
    with pytest.raises(HoldRecordError, match="none is set"):
        memory.open_record("shared", WINDOW, ["shop"])
    redis.password = "secret"
    url = redis.url.replace("//", "//:secret@")
    for given, code in ((url.replace("secret", "guess"), 1), ("nonsense", 1), (url, 0)):
        monkeypatch.setattr("sys.stdin", io.StringIO(given + "\n"))
        assert memory.main(["set"]) == code
        assert memory.address() == (None if code else url)
    told = capsys.readouterr()
    assert "secret" not in told.out + told.err and "guess" not in told.out + told.err
    kept = home / ".stateguard" / "memory"
    if os.name != "nt":
        assert stat.S_IMODE(kept.stat().st_mode) == 0o600
    memory.open_record("shared", WINDOW, ["npx", "shop"]).close()
    assert memory.main([]) == 0
    assert "npx shop" in capsys.readouterr().out
    monkeypatch.setenv(memory.VARIABLE, "off")
    assert memory.address() is None
    monkeypatch.setenv(memory.VARIABLE, "redis://another")
    assert memory.address() == "redis://another"
    monkeypatch.delenv(memory.VARIABLE)
    assert memory.main(["forget"]) == memory.main(["forget"]) == 0
    assert memory.address() is None and not kept.exists()


@pytest.mark.parametrize("command", ["SET", "HSET", "ZADD", "EXPIRE", "SCAN"])
def test_a_user_that_may_not_do_all_of_it_is_told_at_once(
    redis: SmallRedis,
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    redis.forbidden = {command}
    monkeypatch.setattr("sys.stdin", io.StringIO(redis.url))
    assert memory.main(["set"]) == 1
    assert f"NOPERM no permissions to run the '{command}'" in capsys.readouterr().err
    assert memory.address() is None


def test_a_redis_that_starts_at_the_same_time_is_waited_for(
    redis: SmallRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    port = redis.server_address[1]
    redis.stop()
    later: list[SmallRedis] = []
    timer = threading.Timer(0.6, lambda: later.append(SmallRedis(port)))
    timer.start()
    memory.open_record(redis.url, WINDOW, ["shop"]).close()
    timer.join()
    later[0].stop()
    monkeypatch.setattr(memory, "PATIENCE", 0.3)
    with pytest.raises(SharedRecordError, match="the Redis at 127.0.0.1"):
        memory.open_record(redis.url, WINDOW, ["shop"])


def test_memory_says_who_shares_it(
    redis: SmallRedis, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(memory.VARIABLE, raising=False)
    assert memory.main([]) == 2
    assert "on this computer only" in capsys.readouterr().out
    monkeypatch.setenv(memory.VARIABLE, redis.url + "?project=web")
    assert memory.main([]) == 0
    assert "No server has used it" in capsys.readouterr().out
    for name in ("web-1", "web-2"):
        monkeypatch.setattr(socket, "gethostname", lambda name=name: name)
        memory.open_record(redis.url + "?project=web", WINDOW, ["npx", "shop"]).close()
    assert memory.main([]) == 0
    out = capsys.readouterr().out
    assert "npx shop (web)" in out and "started on web-1 just now" in out and "web-2" in out
    memory.open_record(redis.url, WINDOW, ["npx", "mail"]).close()
    assert [one["name"] for one in look_around(redis.url)[1]] == ["npx mail", "npx shop"]
    assert memory.main(["--json"]) == 0
    assert json.loads(capsys.readouterr().out)["works"] is True
    redis.stop()
    assert memory.main([]) == 1
    assert "does not work" in capsys.readouterr().err
