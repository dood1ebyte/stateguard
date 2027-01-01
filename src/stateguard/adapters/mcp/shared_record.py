"""
The record of guarded calls in a Redis that several computers reach: ``--hold-record redis://...``.

``HoldRecord`` is a file on one computer. A job that is stopped there and started again on another
finds nothing, and can do everything a second time. ``SharedRecord`` keeps the same rows, under the
same rules, where both can see them. It works with Redis 5 and later, Valkey, and hosted services
that speak their protocol, and speaks it itself: nothing has to be installed for it.

    redis://[user:password@]host[:6379][/database][?project=NAME]      rediss:// for TLS

What is stored is what the file holds: a tool's name, hashes of the arguments, states and times.
Every key begins with ``stateguard:1:`` and removes itself after a day.

How it stays right
------------------
* **Two computers, one call.** To look and to record is one step. Whoever does it holds a lock for
  that one call, and what it writes counts only if the lock is still its own (``WATCH``).
* **A relay that is killed in its turn** leaves the lock, for three seconds. The next one waits for
  longer than that, so it gets its turn and does not have to go on without the record.
* **Clocks.** Times are those of the Redis, so the computers' clocks do not matter.
* **A connection that breaks or hangs** is made again. Before a turn is written a second time, the
  lock is looked at again: if another relay had its turn meanwhile, nothing is written and the guard
  looks once more.
* **An end that could not be written** is kept, and written when the Redis is back. Until then the
  others see a call nobody knows the outcome of, and hold.
* **A Redis that starts empty** gets the running calls again with their next refresh.
* **A Redis that is gone** raises, and the guard goes on with what it has in memory. One that does
  not even refuse is left alone for a while, so that not every call waits for it.

Limits
------
Redis may forget: when it is restarted without persistence, when it is full and set to evict, or
when it fails over to a copy that is behind. A relay that cannot reach the Redis for three seconds
while its call runs looks to the others like one that was killed. A Redis Cluster is not supported.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import secrets
import socket
import ssl
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from stateguard.adapters.mcp.hold_record import (
    _KNOWN,
    KEEP_SECONDS,
    HoldRecordError,
    RecordedCall,
    TurnLostError,
)

__all__ = ["SharedRecord", "SharedRecordError", "look_around"]

PREFIX = "stateguard:1"
#: A turn to look and record is a few round trips. One that takes longer than this is over.
TURN_SECONDS = 3.0


class SharedRecordError(HoldRecordError, OSError):
    """The Redis could not be reached, or refused."""


class _TurnLostError(SharedRecordError, TurnLostError):
    """The lock is somebody else's by now."""


class _BrokenError(SharedRecordError):
    """The connection broke. What was sent may have been done."""


class _RefusedError(Exception):
    """An error that the Redis itself answered with."""


class _Redis:
    """One connection that speaks RESP2, made when needed and made again when it breaks."""

    def __init__(self, url: str, timeout: float) -> None:
        try:
            parts = urlsplit(url)
            self.host, self.port = parts.hostname or "", parts.port or 6379
            self._database = int(parts.path.strip("/") or 0)
        except ValueError:
            self.host = ""
        if not self.host:
            # Nothing of the address: what went wrong may be a part of the password.
            raise HoldRecordError(
                "the address of the Redis is not valid. It is redis://host:6379 or "
                "redis://user:password@host:6379; in a password, write / ? # @ : % as %2F %3F "
                "%23 %40 %3A %25"
            )
        user, password = unquote(parts.username or ""), unquote(parts.password or "")
        self._sign_in = [*([user] if user else []), password] if password else []
        self._tls = parts.scheme == "rediss"
        self.project = parse_qs(parts.query).get("project", [""])[0]
        self._timeout = timeout
        self._socket: socket.socket | None = None
        self._read: Any = None
        #: Not tried again before this time (``time.monotonic``).
        self._rest_until = 0.0

    def __str__(self) -> str:
        return f"the Redis at {self.host}:{self.port}"

    def _connect(self) -> None:
        made = socket.create_connection((self.host, self.port), self._timeout)
        try:
            made.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if self._tls:
                made = ssl.create_default_context().wrap_socket(made, server_hostname=self.host)
            self._socket, self._read = made, made.makefile("rb")
            first: list[tuple[Any, ...]] = []
            if self._sign_in:
                first.append(("AUTH", *self._sign_in))
            if self._database:
                first.append(("SELECT", self._database))
            self._exchange(first)
        except BaseException:
            made.close()
            self.close()
            raise

    def close(self) -> None:
        if self._socket is not None:
            with contextlib.suppress(OSError):
                self._read.close()
                self._socket.close()
        self._socket = self._read = None

    def _exchange(self, commands: list[tuple[Any, ...]]) -> list[Any]:
        assert self._socket is not None
        out = bytearray()
        for command in commands:
            out += b"*%d\r\n" % len(command)
            for part in command:
                raw = part if isinstance(part, bytes) else str(part).encode()
                out += b"$%d\r\n%s\r\n" % (len(raw), raw)
        self._socket.sendall(out)
        answers = [self._answer() for _ in commands]
        for answer in answers:
            for one in [answer, *(answer if isinstance(answer, list) else [])]:  # EXEC's are inside
                if isinstance(one, _RefusedError):
                    raise one
        return answers

    def _line(self) -> bytes:
        line: bytes = self._read.readline()
        if not line.endswith(b"\r\n"):
            raise ConnectionError("the connection was closed")
        return line[:-2]

    def _answer(self) -> Any:
        line = self._line()
        kind, rest = line[:1], line[1:]
        if kind == b"+":
            return rest.decode()
        if kind == b"-":
            return _RefusedError(rest.decode("utf-8", "replace"))
        if kind == b":":
            return int(rest)
        if kind == b"$":
            size = int(rest)
            if size < 0:
                return None
            body: bytes = self._read.read(size + 2)
            if len(body) != size + 2:
                raise ConnectionError("the connection was closed")
            return body[:-2].decode("utf-8", "replace")
        if kind == b"*":
            return None if int(rest) < 0 else [self._answer() for _ in range(int(rest))]
        raise ConnectionError(f"not an answer of a Redis: {line[:40]!r}")

    def once(self, *commands: tuple[Any, ...]) -> list[Any]:
        """The answers to *commands*, which are not sent a second time."""
        try:
            if self._socket is None:
                self._connect()
            return self._exchange(list(commands))
        except _RefusedError as exc:
            self.close()
            raise SharedRecordError(f"{self} refused: {exc}") from None
        except (OSError, ValueError) as exc:
            self.close()
            raise _BrokenError(f"{self}: {exc}") from None

    def __call__(self, *commands: tuple[Any, ...]) -> list[Any]:
        """
        The answers to *commands*, which must do no harm when sent twice: a connection may have
        been closed while it was idle, so the first failure is followed by a second attempt.
        """
        began = time.monotonic()
        if began < self._rest_until:
            raise SharedRecordError(f"{self} did not answer a moment ago")
        with contextlib.suppress(_BrokenError):
            return self.once(*commands)
        try:
            return self.once(*commands)
        except _BrokenError:
            # Long after a wait, and next to nothing after a refusal.
            now = time.monotonic()
            self._rest_until = now + min(30.0, 10 * (now - began))
            raise


class SharedRecord:
    """``HoldRecord`` on a Redis. Thread-safe. Raises ``SharedRecordError`` on failure."""

    def __init__(
        self,
        url: str,
        window: float,
        *,
        server: str,
        name: str = "",
        clock: Callable[[], float] | None = None,
        timeout: float = 2.0,
        beat: float | None = None,
        turn: float = TURN_SECONDS,
    ) -> None:
        self.window = window
        self._turn = turn
        #: How often a running call is refreshed. After three of them without, it counts as cut off.
        self.beat = min(1.0, window / 4) if beat is None else beat
        self.owner = uuid.uuid4().hex
        self.on_error: Callable[[Exception], None] = lambda _: None
        self._clock, self._timeout = clock, timeout
        self._redis = _Redis(url, timeout)
        scope = self._digest(json.dumps([self._redis.project, server]))[:24]
        #: {...}: where a service spreads keys over several machines, these stay together.
        self._at = f"{PREFIX}:{{{scope}}}"
        self._keep = int(max(KEEP_SECONDS, 10 * window))
        self._lock = threading.RLock()
        #: Of the turn at hand: its time, how far back it looked, what it will write.
        self._now = self._since = 0.0
        self._writes: list[tuple[Any, ...]] = []
        #: This process's calls that have not ended, those of them that are sent, and the ends that
        #: are not written yet: what ended how, when, and the call itself.
        self._mine: dict[int, dict[str, str]] = {}
        self._watched: set[int] = set()
        self._ends: dict[int, tuple[str, float, dict[str, str] | None]] = {}
        self._stop = threading.Event()
        self._beater: threading.Thread | None = None
        with self.transaction("start"):  # all that is needed later is allowed here
            about, computers = f"{self._at}:about", f"{self._at}:computers"
            self._writes += [
                ("HSET", about, "name", name, "project", self._redis.project),
                ("HSET", computers, socket.gethostname(), int(self._now)),
                *self._expire(about, computers),
            ]

    @staticmethod
    def _digest(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()

    def _time(self, answer: list[str]) -> float:
        return int(answer[0]) + int(answer[1]) / 1e6 if self._clock is None else self._clock()

    def _call(self, row: int | str) -> str:
        return f"{self._at}:call:{row}"

    @contextlib.contextmanager
    def transaction(self, fingerprint: str = "") -> Iterator[None]:
        """Look and record in one step: no other relay can claim *fingerprint* in between."""
        with self._lock:
            lock, token = f"{self._at}:lock:{self._digest(fingerprint)}", secrets.token_hex(16)
            give_up = time.monotonic() + self._turn + self._timeout
            while True:
                # GET: a SET whose answer was lost may have worked, and the lock is ours then.
                _, holder, now = self._redis(
                    ("SET", lock, token, "NX", "PX", int(1000 * self._turn)),
                    ("GET", lock),
                    ("TIME",),
                )
                if holder == token:
                    break
                if time.monotonic() > give_up:
                    raise SharedRecordError(f"{self._redis}: another relay holds the lock")
                time.sleep(0.002 + secrets.randbelow(10) / 1000)
            self._now, self._writes, before = self._time(now), [], set(self._mine)
            self._since = self._now - self.window
            try:
                yield
                self._commit(lock, token, self._mine.keys() - before)
            except BaseException:
                for row in self._mine.keys() - before:
                    del self._mine[row]
                with contextlib.suppress(SharedRecordError):
                    self._free(lock, token)
                raise

    def _commit(self, lock: str, token: str, added: set[int]) -> None:
        """Write, if the lock is still ours. What *added* rows say must not be lost silently."""
        for again in (True, True, False):
            _, holder = self._redis(("WATCH", lock), ("GET", lock))
            if holder != token:
                break
            try:
                # Never sent again as it is: a new connection knows nothing of WATCH, and the lock
                # may be somebody else's by now. So it is looked at first.
                *_, done = self._redis.once(("MULTI",), *self._writes, ("DEL", lock), ("EXEC",))
            except _BrokenError:
                if not again:
                    raise
                continue
            if done is not None:
                return
        # The lock also goes with what it protects: it may have been written, and only the answer
        # got lost.
        if added and all(self._redis(*(("HGETALL", self._call(row)) for row in added))):
            return
        raise _TurnLostError(f"{self._redis}: this took too long, and the lock is gone")

    def _free(self, lock: str, token: str) -> None:
        _, holder = self._redis(("WATCH", lock), ("GET", lock))
        self._redis.once(("MULTI",), *([("DEL", lock)] if holder == token else []), ("EXEC",))

    def _expire(self, *keys: str) -> list[tuple[Any, ...]]:
        return [("EXPIRE", key, self._keep) for key in keys]

    def _groups(self, call: dict[str, str]) -> list[str]:
        """Where a call is found: by what it is, by what it does, by its provider key."""
        found = [f"{self._at}:{kind}:{call[kind]}" for kind in ("same", "near") if kind in call]
        if "key" in call:
            found.append(f"{self._at}:key:{self._digest(call['key'])}")
        return found

    def _row(self, row: int | str, call: dict[str, str]) -> list[tuple[Any, ...]]:
        """What writes *call* as it is now, and keeps it for another day."""
        fields = [part for pair in call.items() for part in pair]
        out: list[tuple[Any, ...]] = [("HSET", self._call(row), *fields)]
        for group in self._groups(call):
            out.append(("ZADD", group, call["at"], row))
        return [*out, *self._expire(self._call(row), *self._groups(call))]

    def _rows(self, group: str, since: float) -> list[tuple[str, dict[str, str]]]:
        """The calls of a group that changed after *since*, the latest first."""
        (ids,) = self._redis(("ZREVRANGEBYSCORE", f"{self._at}:{group}", "+inf", f"({since!r}"))
        if not ids:
            return []
        found = self._redis(*(("HGETALL", self._call(one)) for one in ids))
        calls = [
            (one, dict(zip(flat[::2], flat[1::2], strict=True)))
            for one, flat in zip(ids, found, strict=True)
        ]
        return [(one, call) for one, call in calls if {"at", "owner", "same"} <= call.keys()]

    def earlier(
        self,
        fingerprint: str,
        *,
        keyed: bool = False,
        window: float | None = None,
        ignore: tuple[str, ...] = (),
        near: str | None = None,
    ) -> RecordedCall | None:
        """As ``HoldRecord.earlier``. Inside ``transaction``."""
        now, identical = self._now, self._digest(fingerprint)
        self._since = now - max(self.window, window or 0.0)
        group = f"same:{identical}" if near is None else f"near:{self._digest(near)}"
        found = None
        for one, call in self._rows(group, self._since):
            at, state = float(call["at"]), call["state"]
            if at > now:  # the Redis's clock was set back
                at, call["at"] = now, repr(now)
                self._writes += self._row(one, call)
            if call["owner"] == self.owner or (keyed and "key" not in call):
                continue
            ago = now - at
            if near is not None and call["same"] == identical:
                continue
            if state in ignore or (state in _KNOWN and ago >= self.window):
                continue
            if state == "running" and ago > 3 * self.beat:
                state = "interrupted"
            if found is None or state == "running":
                found = RecordedCall(json.loads(call["request"]), state, ago, call.get("key"))
            if state == "running":
                break  # the one the client can wait for
        return found

    def settle(self, fingerprint: str, near: str | None = None) -> None:
        """As ``HoldRecord.settle``, for what ``earlier`` looked through. Inside ``transaction``."""
        kind = "same" if near is None else "near"
        for one, call in self._rows(f"{kind}:{self._digest(near or fingerprint)}", self._since):
            if call["owner"] != self.owner:
                self._writes += self._row(one, {**call, "state": "settled"})

    def add(
        self,
        fingerprint: str,
        tool: str,
        request_id: Any,
        provider_key: str | None = None,
        near: str | None = None,
    ) -> int:
        """Record a call about to be sent, and return its row. Inside ``transaction``."""
        row = secrets.randbits(62)
        call = self._mine[row] = {
            "same": self._digest(fingerprint),
            "tool": tool,
            "request": json.dumps(request_id, default=repr),
            "owner": self.owner,
            "state": "running",
            "at": repr(self._now),
            **({} if near is None else {"near": self._digest(near)}),
            **({} if provider_key is None else {"key": provider_key}),
        }
        old = repr(self._now - self._keep)
        self._writes += self._row(row, call)
        self._writes += [("ZREMRANGEBYSCORE", one, "-inf", old) for one in self._groups(call)]
        return row

    def watch(self, row: int) -> None:
        """Keep *row*, now written, refreshed until ``ended`` or ``never_ran``."""
        with self._lock:
            if row in self._mine:
                self._watched.add(row)
            if self._beater is None and not self._stop.is_set():
                self._beater = threading.Thread(target=self._refresh, daemon=True)
                self._beater.start()

    def ended(self, row: int, state: str) -> None:
        with self._lock:
            self._watched.discard(row)
            # A call can end twice: cancelled, and answered after all.
            call = self._mine.pop(row, None) or self._ends.get(row, (None, None, None))[2]
            self._ends[row] = (state, time.monotonic(), call)
            self._write_ends()

    def never_ran(self, row: int) -> None:
        self.ended(row, "")

    def _write_ends(self) -> None:
        for row, (state, when, call) in list(self._ends.items()):
            if call is None:
                (flat,) = self._redis(("HGETALL", self._call(row)))
                call = dict(zip(flat[::2], flat[1::2], strict=True))
            if state and call:
                (answer,) = self._redis(("TIME",))
                at = self._time(answer) - (time.monotonic() - when)
                self._redis(*self._row(row, {**call, "state": state, "at": repr(at)}))
                if state == "answered" and "key" in call:
                    # The provider's answer for a key is that of every call with it.
                    for one, same in self._rows(f"key:{self._digest(call['key'])}", 0.0):
                        self._redis(*self._row(one, {**same, "state": "answered"}))
            elif not state:
                gone = (("ZREM", group, row) for group in self._groups(call))
                self._redis(("DEL", self._call(row)), *gone)
            del self._ends[row]

    def refresh(self) -> None:
        """Say that this relay is alive and its running calls still are."""
        with self._lock:
            self._write_ends()
            if self._watched:
                (answer,) = self._redis(("TIME",))
                at = repr(self._time(answer))
                for row in self._watched:
                    self._mine[row]["at"] = at
                    self._redis(*self._row(row, self._mine[row]))

    def _refresh(self) -> None:
        told = False
        while not self._stop.wait(self.beat):
            try:
                self.refresh()
                told = False
            except SharedRecordError as exc:
                if not told:  # once, not every second
                    self.on_error(exc)
                told = True

    def close(self) -> None:
        self._stop.set()
        if self._beater is not None:
            self._beater.join(timeout=5)
        with self._lock:
            with contextlib.suppress(SharedRecordError):
                self._write_ends()
            self._redis.close()


def look_around(url: str) -> tuple[str, list[dict[str, Any]]]:
    """Where the Redis is, and the servers that used it in the last day, from which computers."""
    redis = _Redis(url, 2.0)
    try:
        # Everything a record does, once: a user may be allowed to look and not to write.
        rows, call = (f"{PREFIX}:check:{kind}:{secrets.token_hex(8)}" for kind in ("rows", "call"))
        redis(
            ("SET", call, 1, "NX", "PX", 1000),
            ("WATCH", call),
            ("MULTI",),
            ("DEL", call),
            ("HSET", call, "at", 1),
            ("ZADD", rows, 1, call),
            ("EXPIRE", rows, 1),
            ("EXPIRE", call, 1),
            ("ZREVRANGEBYSCORE", rows, "+inf", "(0"),
            ("ZREMRANGEBYSCORE", rows, "-inf", 0),
            ("ZREM", rows, call),
            ("DEL", call),
            ("EXEC",),
        )
        cursor, keys = "0", []
        while True:
            ((cursor, some),) = redis(("SCAN", cursor, "MATCH", f"{PREFIX}:*:about", "COUNT", 1000))
            keys += some
            if cursor == "0":
                break
        servers = []
        for key in sorted(set(keys)):
            computers = f"{key.removesuffix('about')}computers"
            about, seen = redis(("HGETALL", key), ("HGETALL", computers))
            facts = dict(zip(about[::2], about[1::2], strict=True))
            latest = sorted(zip(seen[::2], map(int, seen[1::2]), strict=True), key=lambda c: -c[1])
            servers.append(
                {
                    "name": facts.get("name", ""),
                    "project": facts.get("project", ""),
                    "computers": dict(latest),
                }
            )
        return str(redis), sorted(servers, key=lambda one: (one["project"], one["name"]))
    finally:
        redis.close()
